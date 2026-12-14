#!/usr/bin/python
# SPDX-License-Identifier: MIT

DOCUMENTATION = r'''
---
module: resource_connection_info
short_description: Query LINSTOR resource connections
version_added: "0.9.12"
description:
  - Returns the connections of a LINSTOR resource with their properties and paths.
  - Read-only; C(changed) is always C(false).
  - Omit O(nodes) to return every connection of O(resource), or set it to return the
    connection between two nodes.
options:
  resource:
    description: Name of the resource definition.
    type: str
    required: true
  nodes:
    description:
      - The two nodes of the connection to return, in any order.
      - If omitted, all connections of O(resource) are returned.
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
  - module: linbit.linstor.resource_connection
author:
  - Ryan Ronnander (@rronnander)
'''

EXAMPLES = r'''
- name: Query all connections of a resource
  linbit.linstor.resource_connection_info:
    resource: res-data
  register: res_data_conns
  delegate_to: localhost
  run_once: true  # noqa: run-once[task]

- name: Query one connection of a resource
  linbit.linstor.resource_connection_info:
    resource: res-data
    nodes: [node-1, node-2]
  register: res_data_conn
  run_once: true  # noqa: run-once[task]
'''

RETURN = r'''
resource:
  description: Name of the resource definition.
  type: str
  returned: always
resource_connections:
  description: List of resource connections, filtered by O(nodes) when supplied.
  type: list
  elements: dict
  returned: always
  contains:
    nodes:
      description: The two nodes of the connection, as LINSTOR reports them.
      type: list
      elements: str
    properties:
      description: Resource connection properties, paths included.
      type: dict
    paths:
      description: Connection paths, as a path name mapped to the interface of each node.
      type: dict
    flags:
      description: Resource connection flags, such as C(LOCAL_DRBD_PROXY).
      type: list
      elements: str
'''

import traceback

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.linbit.linstor.plugins.module_utils.linstor_connection import (
    linstor_argument_spec,
    get_linstor_connection,
    connection_paths,
    same_node_pair,
)


def resource_connection_to_dict(conn):
    props = dict(conn.properties)
    return dict(
        nodes=[conn.node_a, conn.node_b],
        properties=props,
        paths=connection_paths(props),
        flags=list(conn.flags),
    )


def main():
    argument_spec = linstor_argument_spec()
    argument_spec.update(dict(
        resource=dict(type='str', required=True),
        nodes=dict(type='list', elements='str'),
    ))

    module = AnsibleModule(
        argument_spec=argument_spec,
        supports_check_mode=True,
    )

    resource = module.params['resource']
    nodes = module.params['nodes']
    if nodes is not None and len(nodes) != 2:
        module.fail_json(msg="nodes must name two nodes, got %s" % nodes)

    lin = get_linstor_connection(module)

    try:
        connections = []
        for conn in lin.resource_conn_list_raise(resource).resource_connections:
            if 'DELETED' in conn.flags:
                continue
            if nodes and not same_node_pair(nodes, conn.node_a, conn.node_b):
                continue
            connections.append(resource_connection_to_dict(conn))
        module.exit_json(changed=False, resource=resource, resource_connections=connections)
    except Exception as e:
        module.fail_json(
            msg="Unexpected error querying connections of resource '%s': %s" % (
                resource, str(e)),
            exception=traceback.format_exc())
    finally:
        lin.disconnect()


if __name__ == '__main__':
    main()
