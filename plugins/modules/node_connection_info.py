#!/usr/bin/python
# SPDX-License-Identifier: MIT

DOCUMENTATION = r'''
---
module: node_connection_info
short_description: Query LINSTOR node connections
version_added: "0.9.12"
description:
  - Returns the LINSTOR node connections with their properties and paths.
  - Read-only; C(changed) is always C(false).
  - Omit O(nodes) to return every node connection, or set it to return the connection
    between two nodes. A node connection exists only while it has a property.
options:
  nodes:
    description:
      - The two nodes of the connection to return, in any order.
      - If omitted, all node connections are returned.
    type: list
    elements: str
extends_documentation_fragment:
  - linbit.linstor.connection
requirements:
  - python-linstor
notes:
  - "Recommended play structure: dedicate a play with a single host such
    as C(hosts: linstor_controllers[0]) and C(connection: local) for
    directly accessing the LINSTOR controller, or set C(delegate_to: localhost)
    on the task (or a wrapping C(block:)) when mixing into a multi-host play."
  - "The collection's action plugins force C(become: false) on the task
    automatically, so a parent play's C(become: true) does not bleed into
    the delegated call."
  - This module issues API calls via C(python-linstor) to the LINSTOR controller.
  - "For cluster-wide tasks use C(run_once=true) or a single-host play such as
    C(hosts: linstor_controllers[0])."
seealso:
  - module: linbit.linstor.node_connection
author:
  - Ryan Ronnander (@rronnander)
'''

EXAMPLES = r'''
- name: Query all node connections
  linbit.linstor.node_connection_info:
  register: node_conns
  delegate_to: localhost
  run_once: true  # noqa: run-once[task]

- name: Query the connection between two nodes
  linbit.linstor.node_connection_info:
    nodes: [node-1, node-2]
  register: node1_node2
  run_once: true  # noqa: run-once[task]

- name: Show the paths between the two nodes
  ansible.builtin.debug:
    msg: "{{ node1_node2.node_connections[0].paths | default({}) }}"
  run_once: true  # noqa: run-once[task]
'''

RETURN = r'''
node_connections:
  description: List of node connections, filtered by O(nodes) when supplied.
  type: list
  elements: dict
  returned: always
  contains:
    nodes:
      description: The two nodes of the connection, as LINSTOR reports them.
      type: list
      elements: str
    properties:
      description: Node connection properties, paths included.
      type: dict
    paths:
      description: Connection paths, as a path name mapped to the interface of each node.
      type: dict
'''

import traceback

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.linbit.linstor.plugins.module_utils.linstor_connection import (
    linstor_argument_spec,
    get_linstor_connection,
    connection_paths,
    same_node_pair,
)


def node_connection_to_dict(conn):
    props = dict(conn.properties)
    return dict(
        nodes=[conn.node_a, conn.node_b],
        properties=props,
        paths=connection_paths(props),
    )


def main():
    argument_spec = linstor_argument_spec()
    argument_spec.update(dict(
        nodes=dict(type='list', elements='str'),
    ))

    module = AnsibleModule(
        argument_spec=argument_spec,
        supports_check_mode=True,
    )

    nodes = module.params['nodes']
    if nodes is not None and len(nodes) != 2:
        module.fail_json(msg="nodes must name two nodes, got %s" % nodes)

    lin = get_linstor_connection(module)

    try:
        connections = []
        for conn in lin.node_conn_list_raise().node_connections:
            if nodes and not same_node_pair(nodes, conn.node_a, conn.node_b):
                continue
            connections.append(node_connection_to_dict(conn))
        module.exit_json(changed=False, node_connections=connections)
    except Exception as e:
        module.fail_json(
            msg="Unexpected error querying node connections: %s" % str(e),
            exception=traceback.format_exc())
    finally:
        lin.disconnect()


if __name__ == '__main__':
    main()
