# AGENTS.md

`linbit.linstor` installs and configures the LINSTOR stack (controller, satellite, client, LINSTOR Gateway) and manages LINSTOR objects through python-linstor modules.

To deploy a cluster with this collection, start from the [Quick start](playbooks/examples/README.md) and its example clusters in `playbooks/examples/`.

The [Control node](docs/control-node.md) page covers every Ansible control node setup: SSH-only access through a bastion host or a VPN, `linstor_api_delegate`, several clusters from one control node, and running Ansible from a cluster node.
Delegating the LINSTOR API calls with `linstor_api_delegate` only decides where the module calls run: the roles write the control node file either way.

For SSL, mTLS, or turning token authentication off, follow the supported combinations in [Authentication and encryption](docs/authentication-and-encryption.md).

## Design rules

- For network checks, use the `linbit.common.in_network` and `linbit.linstor.linstor_addr` filters, not `ansible.utils`, which needs `netaddr` on the control node.

## Inventory groups

For `cluster_init` and the roles it runs to work, the inventory must contain `linstor_controllers` and `linstor_satellites`.
Use these exact names. A node can be in both groups.
The README's [Required inventory groups](README.md#required-inventory-groups) section lists every group, including the optional ones.

`cluster_init` makes the LINSTOR database highly available by default.
That needs 2 or 3 combined nodes, hosts in both groups that a storage pool targets, and at least 3 satellites in total.
With fewer, `ha_database` skips without an error and the database stays on one controller.
The [`ha_database` README](roles/ha_database/README.md) covers the topologies.

## Roles

### Cross-role task files

Other roles include these task files with `tasks_from`, so renaming one breaks its callers:

- `client_install`: `configure-client` (`ssl_init`), `configure-control-node` (`ssl_init`, `auth_init`), `configure-controller-node` (`auth_init`).
- `ssl_init`: `install-ca-cert` (`gateway_install`).

`client_install_local_config` controls whether the role renders the control node configuration, including the configuration `ssl_init` and `auth_init` request.

### `controller_install`

`linstor.toml` is mode `0640`: the controller runs in the `linstor` group and its unit sets `root:linstor` on `/etc/linstor` at every start.
`ssl_init` writes the same mode.

### `satellite_install`

Skips package installation when `linstor-satellite` is already installed, `satellite_install_package_state` is `present` (the default), and `linstor_install_version` is unset.
The `linbit.common.zfs_install` and `linbit.common.vdo_install` includes sit in the install-only block, so on an already installed satellite call the `linbit.common` role directly.

### `gateway_install`

The `gateway_install_from_github` path is also the fallback when the package install fails.

### `ssl_init`

The role patches the TOMLs and restarts services, and its handlers switch nodes that are already registered to com_type `SSL`.
`cluster_membership` derives the default interface's com_type from the node's TOML, so a node registered after `ssl_init`, the order `cluster_init` uses, is registered with SSL.
On a rerun, the role keeps a node's certificate when it covers every SAN in `_ssl_init_san` (`vars/main.yml`, checked with the `san_missing` filter) and, on a controller, `linstor.toml` has a `keystore =` line.
Every other node gets a new certificate.
A controller's SAN list holds every controller address and `linstor_ha_vip`, so a controller added later or a new VIP reissues the certificates.
Signing always runs on the control node. `ssl_init_save_ca_control_node` and `ssl_init_save_ca_controllers` set where the CA key stays afterwards: `ssl_init_local_dir`, `/root/.config/linstor/ca` on every controller, or both.
The role never removes the last copy: it deletes one side only while the other holds the key.

### `cluster_init`

`cluster_init` and the roles it runs from inventory lists (`storage_pool`, `resource_group`) bootstrap a new cluster and only create objects.
Later changes and removal go through the modules or the `linstor` CLI.

The role calls the `secure-boot` entry point of `linbit.drbd.drbd_install` on the satellites preemptively, before `drbd_install` runs as part of installing the LINSTOR satellite service.
On a satellite with Secure Boot whose DRBD module signing key is not enrolled, the run queues the key and stops before any package is installed.
The enrollment then needs a reboot and a person who confirms it on the console of the node, so it cannot be fully automated.
See [`linbit.drbd.secure_boot`](https://github.com/LINBIT/ansible-drbd-collection/tree/main/roles/secure_boot).

### `storage_pool`

`vdo: true` on an `lvmthin` pool uses `lvcreate` and `lvconvert` command tasks, because `lvol` cannot convert a VDO volume and `--pooldatavdo` cannot set a logical size.
The physical size is `thinpool_size` (default `95%VG`).
LINSTOR's own `physical-storage create-device-pool` uses `98%FREE`.

### `ha_database`

Acts on the combined nodes: hosts in `linstor_controllers` that hold a diskful pool in a live `storage_pool_info` query.

### `ha_gateway`

Promoter configs are stored only as LINSTOR external files, which the controller distributes to every satellite holding a replica.
Satellites never get an Ansible template.

## Action plugins

`plugins/action/` holds one byte-identical stub per LINSTOR API module, each inheriting from `LinstorActionModule` in `plugins/action/_linstor_api.py`.
Ansible's action plugin loader matches by name, so every module that needs the wrapper needs a file of the same name in `plugins/action/`.

`_linstor_api.py` forces `become: false` only when the delegate runs over the `local` connection, and in that case also fills the module's `config_file` option from `linstor_client_config_file` when the task does not set it.
A remote `linstor_api_delegate` keeps the play's become so it can read the token from `/root/.config/linstor/linstor-client.conf`.

## Modules

- Every module supports check mode. Most are idempotent. The event modules (`backup` with `state=present`, `backup_ship`, `backup_abort`, `sos_report`) start a new operation on every run and report `changed=true`.
- LINSTOR object names in module examples use hyphens and a type prefix, such as `rg-0`, `res-data`, `sp-lvm-thin` and `node-1`, never a `my-` prefix or underscores.
- **Cluster-wide API calls**: most modules make cluster-wide API calls, so tasks must not run on several hosts at once.
  `controller`, `resource_group`, `volume_group` and `resource_definition` need `run_once: true  # noqa: run-once[task]` or a single-host play (for example `hosts: linstor_controllers[0]`).
  `resource` in `autoplace` or `spawn` mode needs the same.
  `resource` in `manual` mode, `node` and `storage_pool` support two patterns: centralized, with `run_once: true` and a loop over inventory hosts, or per host, where each play host calls the module with its own host variables.
- **Delegation (`linstor_api_delegate`)**: every LINSTOR API task in the roles uses:

  ```yaml
  delegate_to: "{{ linstor_api_delegate }}"
  environment:
    LS_CONTROLLERS: "{{ lookup('linbit.linstor.controller_env') }}"
  ```

  Role tasks do not set `become`: the action plugin handles it.
  Local utility tasks (openssl, keytool, copying the CA to the control node, writing the local `linstor-client.conf`) keep `delegate_to: localhost`. Only LINSTOR API module calls use the variable.
  The delegate needs python-linstor 1.29.1 or later.
  Install it on the control node when it is the delegate, the default.

### Module implementation gotchas

- **`*_create()` ignores `property_dict`**: `resource_group_create`, `storage_pool_create` and `volume_group_create` drop the `property_dict` parameter.
  Set properties with a separate `*_modify()` call after creation.
- **Volume number attribute**: volume groups and volume definitions use `.number`, not `.volume_number`.
  The `data_v0` and `data_v1` dicts use different keys, but the object accessor is always `.number`.
- **Ansible sub-option defaults**: when `type='list', elements='dict'` has `options` with optional keys, Ansible fills in `None` for unspecified keys rather than omitting them.
  Use explicit `if value is None` checks, not `dict.get('key', fallback)`.
- **Aux/ property prefix**: the `linstor` CLI prepends `Aux/` to user-defined properties in flags like `--replicas-on-same`, but python-linstor passes values to the REST API unchanged.
  The `node` module's `aux_properties` parameter adds the prefix.
  Filter parameters like `replicas_on_same` and `replicas_on_different` on `resource_group` need the full property path (for example `Aux/ControllerIsHA=True`, not `ControllerIsHA=True`).
- **`resource_delete()` TieBreaker conversion**: when `auto-quorum` is enabled (the default), `resource_delete(node, name)` on a diskful resource at the 3-to-2 diskful boundary converts the resource to a managed TieBreaker instead of deleting it.
  Deleting from 4 or more replicas down to 3 is a clean delete.
  The `resource` module detects the TieBreaker flag and calls `resource_delete()` a second time to remove it.
- **`snapshot_volume_definition_restore()`**: the target resource definition must exist first.
  Call `resource_dfn_create(target_name)` before it.
- **`net_interface_list()` return value**: a Python `list` of `ApiCallResponse` (`RESTMessageResponse`) objects, not a wrapper with `.nodes` or similar.
  Read fields through the public `.data_v1` accessor, a dict like `{'name': ..., 'address': ..., 'satellite_port': ..., 'satellite_encryption_type': ..., 'is_active': ...}`.
  `for x in r: x.name` does not work. Use `for x in r: x.data_v1['name']`.
- **`data_v0` is the legacy CLI output format**: read the object accessors or `data_v1`, never `data_v0`.
  `NodeConnection.data_v0` prints debug lines to stdout. On responses without their own accessors, such as the backup list, `data_v1` is the raw REST JSON, where the `linstor` field is a map keyed by backup ID.
- **Auth token API quirks** (they drive the `auth_token` and `auth_token_info` module design):
  Token descriptions are not unique, so manage existing tokens by numeric ID, not description.
  Creating a token is event-style: the raw token comes back once, in `replies[0].object_refs['token']`.
  `controller_modify_auth_token()` reports success even with no change, so compute idempotency by diffing against `controller_list_auth_tokens()`.
  `ip_filter` accepts a single IP only, not a CIDR range.
  Read the token list from `controller_list_auth_tokens()[0].data_v1` (a dict with a `list` key). Do not use the `AuthToken.created_at` property, which raises `ValueError` on the controller's nanosecond timestamps.
- **Connection API quirks** (they drive the `node_connection` and `resource_connection` module design):
  Connections have no create or delete call. `node_conn_modify()` and `resource_conn_modify()` create the connection with its first property, and LINSTOR deletes a node connection with its last property. A resource connection stays.
  A resource connection needs a replica on both nodes. `resource_conn_list_raise()` lists every replica pair, `node_conn_list_raise()` only the node connections that have properties.
  Path keys (`Paths/<path>/<node>`) must spell the node name the way LINSTOR stores it. The controller compares it case-sensitively, and a path with a third key makes the satellite fail to write the resource file.
  The controller refuses to delete its own connection properties, such as the DRBD Proxy `AutoEnable` property, and rolls back the whole call.
- **DRBD range options take a plain number in the option's unit**: for example `c-max-rate` in KiB. The `linstor` CLI converts values such as `400M` itself, python-linstor and the REST API do not.

## Conventions

- **File naming**: Ansible filenames use dashes (`vars/ubuntu-24.yml`). Underscores only for role names, variable names, and files Ansible requires by name (`tasks/main.yml`, `defaults/main.yml`, `vars/main.yml`, `handlers/main.yml`).
- **Documentation style**: no em dashes. Use `:` between label and description in lists, and `,` or `.` in prose. Write one sentence per line in README prose paragraphs.
- **Admonitions**: READMEs use GitHub alerts (`> [!NOTE]`, `> [!TIP]`, `> [!IMPORTANT]`, `> [!WARNING]`).
- **Option references**: role argument specs and plugin docs name an option of the same role or plugin as `O(name)`, never `C(name)`. The antsibull-docs CI job fails on `C()` for a role's own option.
- **README examples**: use `hosts: all` as the placeholder.
- **Handlers**: set `listen: snake_case_name` and notify that key. The handler `name:` is prose.
- **Tags**: a single tag stays inline (`tags: linstor`). Multiple tags use a YAML list.
- **Network retry**: package installs, including RPMs from a URL, use `register: <name>`, `until: <name> is succeeded` and `retries: 3`. Fetches (`get_url`, `uri`, `apt: deb: <URL>`, modules that call LINBIT, Galaxy or GitHub) use the same three keys and add `delay: 10`. `retries` and `delay` do nothing without `until`.
- **Firewall zones**: every role that opens ports takes a `<role>_firewalld_zone` (empty uses the default zone). UFW ignores it.
- **ZFS and VDO**: install logic lives only in `linbit.common.zfs_install` and `linbit.common.vdo_install`. Roles that need them include them behind their own toggle (`satellite_install_zfs`, `satellite_install_vdo` in `linbit.linstor.satellite_install`).
- **Changelog**: each user-visible change gets an [antsibull-changelog](https://github.com/ansible-community/antsibull-changelog) fragment in `changelogs/fragments/`. Commits are merged without squashing, so each commit stands alone and carries its own fragment.

## SPDX headers

The license depends only on the folder a file sits in:

| Path | Contents | License |
|---|---|---|
| `plugins/action/` | Action plugins | GPL-3.0-or-later |
| `plugins/doc_fragments/` | Shared module documentation | GPL-3.0-or-later |
| `plugins/filter/` | Jinja filter plugins | GPL-3.0-or-later |
| `plugins/lookup/` | Lookup plugins | GPL-3.0-or-later |
| `plugins/plugin_utils/` | Shared plugin code | GPL-3.0-or-later |
| `plugins/modules/` | Modules | MIT |
| `plugins/module_utils/` | Shared module code | MIT |
| Everything else | Roles, playbooks, templates | MIT |

> [!IMPORTANT]
> Action, filter and lookup plugins must be GPL-3.0-or-later for a collection to join the Ansible community package. The plugin utilities and doc fragments in `plugins/` follow them. Galaxy accepts either license, so no Galaxy check catches a wrong one. Never change one of these files to MIT.

The [Ansible collection requirements](https://docs.ansible.com/ansible/latest/community/collection_contributors/collection_requirements.html#collection-licensing-requirements) set this split.

Start every new file in a GPL-3.0-or-later folder with this block.
`ansible-test sanity` (`validate-modules:missing-gplv3-license`) matches the second line, so keep it:

```python
# SPDX-License-Identifier: GPL-3.0-or-later
# GNU General Public License v3.0+ (https://www.gnu.org/licenses/gpl-3.0.txt)
# Non-module plugins run in the Ansible controller process and must be
# GPL-3.0-or-later per the Ansible community package inclusion rules.
# The rest of the linbit.* collections remain MIT-licensed.
```

Every other file starts with `# SPDX-License-Identifier: MIT`, or `{# SPDX-License-Identifier: MIT #}` in a Jinja template.

Exceptions:

- `plugins/modules/__init__.py` and `plugins/module_utils/__init__.py` stay empty (sanity `empty-init`).
- `changelogs/changelog.yaml` is generated and has no header.

## Dependency floors

- `requires_ansible: '>=2.16.0'` is a hard floor.
- This collection requires community.general `'>=11.0.0'` in `galaxy.yml` for `community.general.zpool`. community.general 11 requires ansible-core 2.16, so do not lower `requires_ansible`.
- Upper bounds belong in a consumer's `requirements.yml`, never in `galaxy.yml`. community.general 12 requires ansible-core 2.17, which drops Python 3.6 managed nodes (RHEL 8 era).
- CI runs `ansible-test sanity` on ansible-core 2.16, 2.20 and 2.22.

## EL 8 managed nodes

If any host in the inventory runs EL 8, use ansible-core 2.16 on the control node.
You can install it in a Python virtual environment, for example:

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install 'ansible-core>=2.16,<2.17'
```

ansible-core 2.17 and later require Python 3.7 or later on managed nodes.
EL 8 runs Ansible modules with Python 3.6, the only Python version there with dnf bindings.
A newer Python interpreter on the node does not work around this requirement.

- Install the `ansible-core` package, not `ansible`. The Ansible 9 package bundles community.general 8, which is below this collection's minimum version.
- Keep community.general below version 12. Version 12 requires ansible-core 2.17.
- Install python-linstor 1.29.1 or later in the same Python environment as ansible-core. The LINSTOR modules run on the control node with that Python environment.

## SUSE

- Role `meta/main.yml` lists SUSE as `SLES` `"16"`, with a comment that it covers openSUSE Leap 16. ansible-lint `schema[meta]` rejects `opensuse` versions newer than `15.5`.

## Related LINBIT collections

| Collection | Source |
|---|---|
| `linbit.common` | [LINBIT/ansible-common-collection](https://github.com/LINBIT/ansible-common-collection) |
| `linbit.drbd` | [LINBIT/ansible-drbd-collection](https://github.com/LINBIT/ansible-drbd-collection) |
| `linbit.drbd_reactor` | [LINBIT/ansible-drbd_reactor-collection](https://github.com/LINBIT/ansible-drbd_reactor-collection) |
| `linbit.linstor` | [LINBIT/ansible-linstor-collection](https://github.com/LINBIT/ansible-linstor-collection) |

### LINBIT collection dependencies

- `linbit.common`
- `linbit.drbd`
- `linbit.drbd_reactor`
