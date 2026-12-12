#!/usr/bin/python
# SPDX-License-Identifier: MIT

DOCUMENTATION = r'''
---
module: file_info
short_description: Query LINSTOR external files
version_added: "0.9.10"
description:
  - Returns a LINSTOR external file's existence and content, or the paths of all external
    files when O(path) is omitted.
  - Read-only; C(changed) is always C(false).
options:
  path:
    description:
      - Path of the external file to query.
      - If omitted, the module returns the paths of all external files in RV(files), without
        their content.
    type: str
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
  - "For cluster-wide tasks use C(run_once=true) or a single-host play such as C(hosts: linstor_controllers[0])."
seealso:
  - module: linbit.linstor.file
author:
  - Ryan Ronnander (@rronnander)
'''

EXAMPLES = r'''
- name: Query a LINSTOR external file
  linbit.linstor.file_info:
    path: /etc/drbd-reactor.d/linstor-gateway-nfs-export1.toml
  register: gw_file
  delegate_to: localhost
  run_once: true  # noqa: run-once[task]

- name: Show the file content when it exists
  ansible.builtin.debug:
    var: gw_file.content
  when: gw_file.exists
  run_once: true  # noqa: run-once[task]

- name: List all LINSTOR external files
  linbit.linstor.file_info:
  register: all_files
  delegate_to: localhost
  run_once: true  # noqa: run-once[task]
'''

RETURN = r'''
path:
  description: The external file path.
  type: str
  returned: when O(path) is given
exists:
  description: Whether the external file exists.
  type: bool
  returned: when O(path) is given
content:
  description: The file content, decoded as UTF-8.
  type: str
  returned: when the file exists
files:
  description: The paths of all external files, sorted.
  type: list
  elements: str
  returned: when O(path) is omitted
'''

import base64
import traceback

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.linbit.linstor.plugins.module_utils.linstor_connection import (
    HAS_LINSTOR,
    linstor_argument_spec,
    get_linstor_connection,
)

if HAS_LINSTOR:
    import linstor
    from linstor import sharedconsts


def get_file(lin, path):
    """Return the ExternalFile object for the given path, or None if missing."""
    try:
        resp = lin.file_show(path)
    except linstor.LinstorApiCallError as e:
        if e.main_error.is_error(sharedconsts.FAIL_NOT_FOUND_EXT_FILE):
            return None
        raise
    if resp is None:
        return None
    files = resp.files if hasattr(resp, 'files') else resp
    if isinstance(files, list):
        return files[0] if files else None
    return files


def list_paths(lin):
    """Return the sorted paths of all external files."""
    paths = []
    for reply in lin.file_list() or []:
        if isinstance(reply, linstor.responses.ApiCallResponse):
            if reply.is_error():
                raise linstor.LinstorApiCallError(reply)
            continue
        files = reply.files
        for external_file in files if isinstance(files, list) else [files]:
            paths.append(external_file.path)
    return sorted(paths)


def decode_content(external_file):
    """Return the file's content as bytes, decoding base64 if needed."""
    content = external_file.content
    if content is None:
        return b''
    if isinstance(content, bytes):
        return content
    try:
        return base64.b64decode(content)
    except Exception:
        return content.encode('utf-8')


def main():
    argument_spec = linstor_argument_spec()
    argument_spec.update(dict(
        path=dict(type='str'),
    ))

    module = AnsibleModule(
        argument_spec=argument_spec,
        supports_check_mode=True,
    )

    path = module.params['path']

    lin = get_linstor_connection(module)

    try:
        if path is None:
            module.exit_json(changed=False, files=list_paths(lin))
        existing = get_file(lin, path)
        if existing is None:
            module.exit_json(changed=False, path=path, exists=False)
        current_bytes = decode_content(existing)
        module.exit_json(
            changed=False, path=path, exists=True,
            content=current_bytes.decode('utf-8', errors='replace'))
    except Exception as e:
        module.fail_json(
            msg="Unexpected error querying external file '%s': %s" % (path or '(all)', str(e)),
            exception=traceback.format_exc())
    finally:
        lin.disconnect()


if __name__ == '__main__':
    main()
