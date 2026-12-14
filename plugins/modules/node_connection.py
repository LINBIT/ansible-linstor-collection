#!/usr/bin/python
# SPDX-License-Identifier: MIT

DOCUMENTATION = r'''
---
module: node_connection
short_description: Manage LINSTOR node connections
version_added: "0.9.12"
description:
  - Sets or removes the properties, DRBD options, and paths of the connection between two
    LINSTOR nodes, the way C(linstor node-connection) does.
  - The settings apply to every resource that has replicas on both nodes.
  - LINSTOR creates the node connection with its first property and deletes it with its last.
  - Idempotent. Only properties that differ from the current values are sent.
options:
  nodes:
    description:
      - The two nodes of the connection, in any order.
    type: list
    elements: str
    required: true
  state:
    description:
      - With C(present), sets the given properties, DRBD options, and paths, and deletes the
        properties in O(delete_properties) and the paths in O(delete_paths).
      - With C(absent), deletes every DRBD option, C(Aux/) property, and path of the
        connection. Without other properties, LINSTOR then deletes the node connection.
    type: str
    default: present
    choices: [present, absent]
  drbd_options:
    description:
      - Nested dictionary of DRBD options organized by category.
      - Categories are C(net) and C(peer_device), the options of C(linstor node-connection
        drbd-peer-options).
      - Values are mapped to C(DrbdOptions/<Category>/<key>) properties.
      - Boolean values become C(yes) or C(no), the values DRBD on/off options take.
    type: dict
    default: {}
  properties:
    description:
      - Dictionary of LINSTOR properties to set on the node connection.
      - A boolean becomes C(yes) or C(no) under C(DrbdOptions/{Net,PeerDevice}/),
        C(True) or C(False) under C(Aux/), and C(true) or C(false) elsewhere. Strings stay as is.
        Outside C(Aux/), C(yes) matches C(true) and C(no) matches C(false) when comparing.
    type: dict
    default: {}
  delete_properties:
    description: List of property keys to remove from the node connection.
    type: list
    elements: str
    default: []
  paths:
    description:
      - Connection paths to set, as a dictionary that maps a path name to the network
        interface of each node, like C(linstor node-connection path create).
      - Each path names an interface for both nodes in O(nodes). Node names match regardless
        of case, and path names cannot contain C(/).
      - DRBD uses these paths for every resource between the two nodes that has no paths
        of its own on its resource connection.
    type: dict
    default: {}
  delete_paths:
    description: List of path names to remove from the node connection.
    type: list
    elements: str
    default: []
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
  - "For DRBD options on a connection, LINSTOR ranks the resource connection first, then
    the resource definition, the node connection, the resource group, and the controller.
    A DRBD option on a resource definition overrides the same option on a node connection."
seealso:
  - module: linbit.linstor.node_connection_info
  - module: linbit.linstor.resource_connection
  - module: linbit.linstor.node_interface
    description: Manage the network interfaces that paths refer to.
author:
  - Ryan Ronnander (@rronnander)
'''

EXAMPLES = r'''
- name: Set DRBD options on the connection between two nodes
  linbit.linstor.node_connection:
    nodes: [node-1, node-2]
    drbd_options:
      net:
        max-buffers: 8000
      peer_device:
        c-max-rate: 409600
  delegate_to: localhost
  run_once: true  # noqa: run-once[task]

- name: Route DRBD traffic between two nodes over their replication interfaces
  linbit.linstor.node_connection:
    nodes: [node-1, node-2]
    paths:
      path-repl:
        node-1: replication
        node-2: replication
  run_once: true  # noqa: run-once[task]

- name: Remove a path and a DRBD option from a node connection
  linbit.linstor.node_connection:
    nodes: [node-1, node-2]
    delete_paths: [path-repl]
    delete_properties: [DrbdOptions/Net/max-buffers]
  run_once: true  # noqa: run-once[task]

- name: Remove every setting of a node connection
  linbit.linstor.node_connection:
    nodes: [node-1, node-2]
    state: absent
  run_once: true  # noqa: run-once[task]
'''

RETURN = r'''
nodes:
  description: The two nodes of the connection, as given in O(nodes).
  type: list
  elements: str
  returned: always
properties:
  description: Node connection properties after the operation, paths included.
  type: dict
  returned: success
paths:
  description:
    - Connection paths after the operation, as a path name mapped to the interface of
      each node.
  type: dict
  returned: success
  sample: { path-repl: { node-1: replication, node-2: replication } }
'''

import traceback

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.linbit.linstor.plugins.module_utils.linstor_connection import (
    get_linstor_connection,
    check_api_response,
    check_node_pair,
    connection_argument_spec,
    connection_paths,
    connection_property_changes,
    same_node_pair,
    stored_node_names,
)


def get_node_connection(lin, nodes):
    """Return (stored node names, properties) of the node connection between nodes.

    A node connection that does not exist has no properties, and nodes keep their spelling.
    """
    for conn in lin.node_conn_list_raise().node_connections:
        if same_node_pair(nodes, conn.node_a, conn.node_b):
            return stored_node_names(nodes, conn.node_a, conn.node_b), dict(conn.properties)
    return list(nodes), {}


def main():
    module = AnsibleModule(
        argument_spec=connection_argument_spec(),
        supports_check_mode=True,
    )
    check_node_pair(module)

    nodes = module.params['nodes']
    lin = get_linstor_connection(module)

    try:
        stored_nodes, current_props = get_node_connection(lin, nodes)
        props_to_set, props_to_delete = connection_property_changes(
            module, stored_nodes, current_props)

        if not props_to_set and not props_to_delete:
            module.exit_json(
                changed=False, nodes=nodes,
                properties=current_props, paths=connection_paths(current_props))

        if module.check_mode:
            planned = dict(current_props, **props_to_set)
            for key in props_to_delete:
                planned.pop(key, None)
            module.exit_json(
                changed=True, nodes=nodes,
                properties=planned, paths=connection_paths(planned))

        replies = lin.node_conn_modify(
            stored_nodes[0], stored_nodes[1], props_to_set, props_to_delete)
        check_api_response(
            module, replies, 'modify node connection %s' % ' - '.join(nodes))

        final_props = get_node_connection(lin, nodes)[1]
        module.exit_json(
            changed=True, nodes=nodes,
            properties=final_props, paths=connection_paths(final_props))

    except Exception as e:
        module.fail_json(
            msg="Unexpected error managing node connection %s: %s" % (
                ' - '.join(nodes), str(e)),
            exception=traceback.format_exc())
    finally:
        lin.disconnect()


if __name__ == '__main__':
    main()
