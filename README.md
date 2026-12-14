# LINBIT LINSTOR Collection

The `linbit.linstor` Ansible collection for installing and configuring [LINSTOR®](https://linbit.com/linstor/).

## Requirements

- ansible-core 2.16 or newer
- [`python-linstor`](https://pypi.org/project/python-linstor/) 1.29.1 or newer, on the host that runs the LINSTOR modules: the control node by default, or the controller set in `linstor_api_delegate`

## Installation

Install directly from GitHub using `requirements.yml` until LINBIT publishes to Ansible Galaxy:

```yaml
# requirements.yml
collections:
  - name: linbit.common
    source: https://github.com/LINBIT/ansible-common-collection.git
    type: git
  - name: linbit.drbd
    source: https://github.com/LINBIT/ansible-drbd-collection.git
    type: git
  - name: linbit.drbd_reactor
    source: https://github.com/LINBIT/ansible-drbd_reactor-collection.git
    type: git
  - name: linbit.linstor
    source: https://github.com/LINBIT/ansible-linstor-collection.git
    type: git
```

```bash
ansible-galaxy collection install -r requirements.yml
```

To upgrade to the latest commits on the default branch:

```bash
ansible-galaxy collection install -r requirements.yml --upgrade
```

For new deployments, start with the [Quick start](playbooks/examples/README.md), which deploys one of the example clusters with the [`cluster_init`](roles/cluster_init/README.md) role.

See [using Ansible collections](https://docs.ansible.com/ansible/latest/collections_guide/) for more details.

## Roles

| Role | Description |
|---|---|
| [`cluster_init`](roles/cluster_init/README.md) | Convenience role: install satellite, controller, and register cluster membership based on inventory group membership |
| [`cluster_membership`](roles/cluster_membership/README.md) | Register LINSTOR nodes into the cluster (controller, combined, and satellite node types) |
| [`satellite_install`](roles/satellite_install/README.md) | Install the LINSTOR satellite and DRBD |
| [`controller_install`](roles/controller_install/README.md) | Install the LINSTOR controller and GUI |
| [`client_install`](roles/client_install/README.md) | Install the LINSTOR CLI client |
| [`ssl_init`](roles/ssl_init/README.md) | Configure SSL/TLS for the LINSTOR REST API (HTTPS) and satellite connections (mutual TLS), including private CA, per-node certs, and Java keystores |
| [`peer_trust`](roles/peer_trust/README.md) | Trust a peer LINSTOR cluster's CA in the local Java truststore for cross-cluster backup shipping over HTTPS |
| [`gateway_install`](roles/gateway_install/README.md) | Install the LINSTOR Gateway binary and service, with satellite components on satellite nodes |
| [`gateway_satellite`](roles/gateway_satellite/README.md) | Install LINSTOR Gateway satellite-side components (NFS/iSCSI resource agents, DRBD Reactor), optionally installing the SCST iSCSI target through `linbit.drbd_reactor.scst_install` when `gateway_satellite_scst=true` |
| [`storage_pool`](roles/storage_pool/README.md) | Create LINSTOR storage pools (LVM, LVM thin, ZFS, or filethin) from inventory-defined backing devices |
| [`resource_group`](roles/resource_group/README.md) | Create LINSTOR resource groups and their volume groups from inventory-defined entries |
| [`ha_database`](roles/ha_database/README.md) | Configure highly available LINSTOR database storage for new deployments and existing production clusters |
| [`ha_gateway`](roles/ha_gateway/README.md) | Ansible-driven alternative to `linstor-gateway` CLI: create HA NFS/iSCSI resources via DRBD Reactor promoter configs |

## Modules

Custom Ansible modules for managing LINSTOR objects declaratively. Install [`python-linstor`](https://pypi.org/project/python-linstor/) on the Ansible control node (or wherever modules execute via delegation).

| Module | Description |
|---|---|
| `controller` | Manage controller properties (cluster-wide singleton) |
| `controller_info` | Read-only query for controller properties (cluster-wide singleton) |
| `node` | Manage cluster nodes (create, properties, auxiliary properties) |
| `node_info` | Read-only query for nodes (filter by `name`, or omit for all) |
| `node_interface` | Manage node net interfaces (create, modify, delete) |
| `node_interface_info` | Read-only query for a node's network interfaces (requires `node`, optional `name`) |
| `node_connection` | Manage the properties, DRBD options, and paths of the connection between two nodes |
| `node_connection_info` | Read-only query for node connections (filter by `nodes`, or omit for all) |
| `physical_storage` | Create LVM, LVM thin, ZFS, or SPDK device pools on a satellite from unused block devices, optionally under VDO or on self-encrypting drives, and register a storage pool in the same call (`state: present` only, LINSTOR has no device pool delete) |
| `physical_storage_info` | Read-only query for unused block devices that satellites report as eligible for `physical_storage` (filter by `node`, or omit for all) |
| `storage_pool` | Manage storage pools on nodes (LVM, LVM thin, ZFS, file, etc.) |
| `storage_pool_info` | Read-only query for storage pools (filter by `name` and/or `node`, or omit for all) |
| `resource_group` | Manage resource groups with placement rules, DRBD options, properties |
| `resource_group_info` | Read-only query for resource groups (filter by `name`, or omit for all) |
| `volume_group` | Manage volume groups within a resource group |
| `volume_group_info` | Read-only query for a resource group's volume groups (requires `resource_group`, optional `volume_nr`) |
| `resource_definition` | Manage resource definitions with inline volume definitions and DRBD options |
| `resource_definition_info` | Read-only query for resource definitions and volume definitions (filter by `name`, or omit for all) |
| `resource` | Deploy resources via spawn, autoplace, or manual placement |
| `resource_info` | Read-only query for resources, placement, and flags (filter by `name`, or omit for all) |
| `resource_connection` | Manage the properties, DRBD options, and paths of one resource's connection between two nodes |
| `resource_connection_info` | Read-only query for a resource's connections (requires `resource`, optional `nodes`) |
| `snapshot` | Manage snapshots (create, delete, rollback, restore to new resource) |
| `snapshot_info` | Read-only query for a resource's snapshots (requires `resource`, optional `name`) |
| `remote` | Manage remotes for backup shipping (S3, LINSTOR-to-LINSTOR, EBS) |
| `remote_info` | Read-only query for remotes (filter by `name`, or omit for all) |
| `backup` | Create or delete LINSTOR backups on a remote (`state: present\|absent`) |
| `backup_info` | Read-only query for backups, backup details, and queue (`kind: query\|list\|info\|queued`) |
| `backup_ship` | Initiate a backup shipment between clusters or to S3 (event module, not idempotent) |
| `backup_restore` | Restore a backup to a new resource (idempotent on target RD existence) |
| `backup_abort` | Abort an in-progress backup operation (event module, not idempotent) |
| `schedule` | Manage backup schedules (cron-based) with enable and disable |
| `schedule_info` | Read-only query for backup schedules (filter by `name`, or omit for all) |
| `encryption` | Manage cluster-wide encryption passphrase (create, enter, modify) |
| `encryption_info` | Read-only query for cluster-wide encryption (master passphrase) status |
| `key_value_store` | Manage LINSTOR key-value store instances |
| `key_value_store_info` | Read-only query for a key-value store's entries (requires `name`) |
| `file` | Manage LINSTOR external files (used by `ha_gateway` to push promoter configs) |
| `file_info` | Read-only query for a LINSTOR external file's content, or without `path` for the paths of all external files |
| `error_report_info` | Read-only query for error reports (filter by `nodes`, `since` and `to`, or `ids`) |
| `sos_report` | Create an SOS report and download it to the host that runs the module (event module, not idempotent) |
| `linstor_installed` | Read-only check returning whether `linstor-controller` or `linstor-satellite` is installed on a node (used to gate integration plays) |

Most module tasks should use `run_once: true` or a single-host play. See [Using LINSTOR modules](#using-linstor-modules) for examples.

## Filter plugins

| Filter | Description |
|---|---|
| `linstor_addr` | Resolve a host's LINSTOR address using the `linstor_ip → replication_ip → ansible_host` precedence |
| `gateway_placement` | Build the manual placement list for `resource` in `manual` mode (used internally by `ha_gateway`) |
| `gateway_resolve_satellites` | Split LINSTOR-reported nodes per target into diskful and diskless lists (used internally by `ha_gateway`) |
| `gateway_targets` | Normalize an `ha_gateway` target list into the targets clients connect to: resource name, IQN or NQN, port, export paths, `platform_storage` as null, a boolean, or a dict that maps keys to names or to options (used by `ha_gateway` and the `linbit.linstor_integrations` roles) |
| `host_storage_pools` | Select the `linstor_storage_pools` entries that target a host (via `nodes`/`groups`, or generic to the diskful satellites); used by `storage_pool` to build `_my_pools` |

## Lookup plugins

| Lookup | Description |
|---|---|
| `controller_env` | Build a comma-joined `LS_CONTROLLERS` URI string from the `linstor_controllers` inventory group, reading `linstor_ssl` from the play context |
| `group_addresses` | Return a list of LINSTOR addresses for all hosts in a given inventory group |

## Control node

By default, the `linbit.linstor` modules run on the Ansible control node and connect to the LINSTOR controller service REST API on port 3370, or port 3371 with HTTPS.
When the control node cannot reach the LINSTOR controller service on these ports, set `linstor_api_delegate` to a LINSTOR controller node, so the modules fall back to making their API calls over SSH.
The [Control node](docs/control-node.md) page covers reaching the cluster, several clusters from one control node, and running Ansible from a LINSTOR cluster node.

## Authentication and encryption

Token authentication is on by default.
`linstor_ssl` and `linstor_ssl_mtls` in the inventory add SSL and client certificate authentication (mTLS).
The [Authentication and encryption](docs/authentication-and-encryption.md) page lists the supported combinations and when to use each.

## LINSTOR controller connection

LINSTOR modules need a valid [controller URI](https://linbit.com/drbd-user-guide/linstor-guide-1_0-en/#s-using_the_linstor_client). The URI is defined by setting the `LS_CONTROLLERS` environment variable. There are a few ways to define it, depending on your LINSTOR environment.

### Set `LS_CONTROLLERS` directly

For non-SSL LINSTOR clusters:

```yaml
# Define at play, block, or task level
environment:
  LS_CONTROLLERS: "linstor://10.0.0.10:3370"
```

For SSL enabled clusters:

```yaml
environment:
  LS_CONTROLLERS: "linstor+ssl://10.0.0.10:3371"
```

For multi-controller (HA) non-SSL clusters:

```yaml
environment:
  LS_CONTROLLERS: "linstor://10.0.0.10,linstor://10.0.0.11,linstor://10.0.0.12"  # default non-SSL TCP port 3370
```

### From inventory

```yaml
# group_vars/all/linstor.yml
linstor_controllers_uri: "linstor+ssl://10.0.0.10"  # default SSL TCP port 3371
```

```yaml
environment:
  LS_CONTROLLERS: "{{ linstor_controllers_uri }}"
```

### Auto-discovered

If your inventory uses the suggested [LINSTOR groups](#required-inventory-groups), the `linbit.linstor.controller_env` lookup auto-discovers controllers.

`linstor_ssl: true` marks a cluster as SSL: `cluster_init` runs [`ssl_init`](roles/ssl_init/README.md) for it, and the `controller_env` lookup and the `client_install`, `auth_init` and `gateway_install` roles use the `linstor+ssl://` scheme and the cluster's CA.
Set it in the inventory, so every play against the cluster reads it.
A play that calls LINSTOR modules can also set it itself:

```yaml
# Define at play, block, or task level
environment:
  LS_CONTROLLERS: "{{ lookup('linbit.linstor.controller_env') }}"
vars:
  linstor_ssl: true  # Use linstor+ssl:// URI
```

LINSTOR modules resolve the controller URI in this order (first match wins), similarly to the [LINSTOR client](https://linbit.com/drbd-user-guide/linstor-guide-1_0-en/#s-using_the_linstor_client):

1. `controllers` module parameter (overrides everything else)
2. `LS_CONTROLLERS` environment variable (covered above)
3. The client configuration file in `linstor_client_config_file`, which the collection passes to every module that runs on the control node
4. `~/.config/linstor/linstor-client.conf` (per user, and the default of `linstor_client_config_file`)
5. `/etc/linstor/linstor-client.conf` (system-wide; only consulted when no per-user file exists)
6. Default: `linstor://localhost`

On the control node, the `client_install` role writes `linstor_client_config_file` with the controller list, and the `ssl_init`, `auth_init` and `ha_database` roles add the SSL settings, the token and the controllers after an HA conversion.
With `linstor_api_delegate` set to a cluster node, the roles write the same file, and the modules read root's client configuration on the delegate.
The [`client_install` README](roles/client_install/README.md#control-node-configuration) covers both cases.

## Using LINSTOR modules

With the controller connection configured (see above), invoke LINSTOR modules from any play. Each example below uses the `controller_env` lookup so the `LS_CONTROLLERS:` line stays inventory-driven.

### Provision a resource group and spawn a resource

```yaml
- name: Provision LINSTOR storage
  hosts: localhost
  gather_facts: false
  environment:
    LS_CONTROLLERS: "{{ lookup('linbit.linstor.controller_env') }}"
  tasks:
    - name: Create a resource group
      linbit.linstor.resource_group:
        name: rg-0
        storage_pool: sp-lvm-thin
        place_count: 2

    - name: Spawn a 100 GiB resource from the group
      linbit.linstor.resource:
        name: res-0
        mode: spawn
        resource_group: rg-0
        size: 100G
```

### Add a node to a cluster

```yaml
- name: Add a LINSTOR node
  hosts: localhost
  gather_facts: false
  environment:
    LS_CONTROLLERS: "{{ lookup('linbit.linstor.controller_env') }}"
  tasks:
    - name: Add node-4 as a Satellite
      linbit.linstor.node:
        name: node-4
        ip: 10.0.0.13
        node_type: Satellite
```

### Configure cluster-wide controller properties

```yaml
- name: Configure LINSTOR controller properties
  hosts: localhost
  gather_facts: false
  environment:
    LS_CONTROLLERS: "{{ lookup('linbit.linstor.controller_env') }}"
  tasks:
    - name: Set cluster-wide auto-quorum policy to suspend-io
      linbit.linstor.controller:
        properties:
          DrbdOptions/auto-quorum: suspend-io
```

## Required inventory groups

> [!IMPORTANT]
> The roles use inventory groups to find their hosts.
> For `cluster_init` and the roles it runs to work, the inventory must contain groups named exactly `linstor_controllers` and `linstor_satellites`.

The following inventory groups are used to control role targeting:

| Group | Description |
|---|---|
| `linstor_controllers` | LINSTOR controller nodes |
| `linstor_satellites` | LINSTOR satellite nodes, diskful when a storage pool targets the node, otherwise diskless |
| `linstor_diskful_satellites` | Optional child of `linstor_satellites` for inventory organization; reference it from a pool's `groups` key to scope placement |
| `linstor_diskless_satellites` | Optional child of `linstor_satellites` for organizing Tiebreaker or client-only nodes |
| `linstor_gateway_satellites` | Optional subset of satellite nodes for LINSTOR Gateway resource placement |
| `linstor_cluster` | All `linstor_controllers` and `linstor_satellites` |

[Ansible Inventory Groups for LINSTOR](https://linbit.com/blog/ansible-inventory-groups-for-linstor/) shows how to structure them.

## Licensing

This collection is primarily licensed and distributed as a whole under the MIT License.
See [LICENSE](LICENSE) for the full text.

The files in the following directories use the GNU General Public License v3.0 or later, as the Ansible community package inclusion rules require.
See [LICENSES/GPL-3.0-or-later.txt](LICENSES/GPL-3.0-or-later.txt) for the full text.

- [`plugins/action/`](plugins/action/)
- [`plugins/doc_fragments/`](plugins/doc_fragments/)
- [`plugins/filter/`](plugins/filter/)
- [`plugins/lookup/`](plugins/lookup/)
- [`plugins/plugin_utils/`](plugins/plugin_utils/)

## Authors

Created in 2026 by [Ryan Ronnander](https://github.com/ryan-ronnander) on behalf of [LINBIT](https://linbit.com).

Inspired by pre-collection Ansible contributions from [Matt Kereczman](https://github.com/kermat), [Ryan Ronnander](https://github.com/ryan-ronnander), [Michael Troutman](https://github.com/emteelb), and [Devin Vance](https://github.com/dvance).
