# ha_gateway

Create highly available iSCSI targets, NFS exports, and NVMe-oF targets using DRBD Reactor promoter configs.
This is an Ansible-only implementation of [LINSTOR Gateway](https://github.com/LINBIT/linstor-gateway), interoperable with the `linstor-gateway` CLI: resources created by this role show up in `linstor-gateway iscsi list`, `linstor-gateway nfs list`, and `linstor-gateway nvme list`, and that CLI can inspect or remove them.

This role processes three inventory variables (`linstor_iscsi_targets`, `linstor_nfs_exports`, `linstor_nvmeof_targets`) through a shared task flow:

1. Validate target definitions and pre-flight checks
1. Place LINSTOR resources (manual or autoplace)
1. Format partitions
1. Set DRBD resource options
1. Push promoter TOML configs to LINSTOR as external files and attach them to each resource definition

Targets with explicit `nodes` use manual placement; targets without `nodes` use LINSTOR autoplace.
A `resource_group` drives autoplace and is mutually exclusive with `nodes`.
A pre-flight check asserts that `drbd-reactor.service` exists on each target's satellites.
Setting `state: absent` on a target removes the promoter config (undeploying from all satellites) and deletes the LINSTOR resource.
Like `linstor-gateway create`, the role fails when the definition of a deployed target changes its volumes, exports, export order or service IPs.
Change a deployed target with the `linstor-gateway` CLI, for example `linstor-gateway iscsi add-volume`.
The role also fails when another deployed gateway target uses one of its service IPs.
That includes a target that is not in the definition and one that the same run removes with `state: absent`.
`platform_storage` on a target selects the storage that the platform integration roles in `linbit.linstor_integrations` create on it, such as a Proxmox VE storage or an oVirt data domain.
It takes the same values as `platform_storage` on a `linstor_resource_groups` entry of the `resource_group` role.
This role does not use the key: the integration roles read it from these inventory lists through the `linbit.linstor.gateway_targets` filter.

## Requirements

Install `gateway_satellite` on all satellite nodes before using this role.
It installs iSCSI and NFS resource agents, the portblock RA fix, and DRBD Reactor.

```yaml
- name: Install LINSTOR Gateway satellite components
  hosts: linstor_satellites
  any_errors_fatal: true
  become: true
  tasks:
    - name: Install gateway satellite prerequisites
      ansible.builtin.import_role:
        name: linbit.linstor.gateway_satellite
```

IPv6 service IPs do not work with every resource agent in resource-agents v4.18.0, the latest release:

| Target | IPv6 status in v4.18.0 |
|---|---|
| NVMe-oF | Limited by `portblock` (a bundled HA service requirement). Set `resource_agents_upstream_version: main` until the next release. |
| NFS | Limited by `portblock` (a bundled HA service requirement). Set `resource_agents_upstream_version: main` until the next release. |
| iSCSI | Not supported. `iSCSITarget` cannot parse IPv6 portal addresses for LIO. |

## Role variables

See `defaults/main.yml`.

| Variable | Default | Description |
|---|---|---|
| `ha_gateway_storage_pool` | `""` | Default storage pool for targets that do not set `storage_pool`. A target with `nodes` needs a pool name here or on the target. Empty lets LINSTOR pick a pool only for autoplace |
| `ha_gateway_place_count` | `2` | Default replica count |
| `ha_gateway_tickle_dir_size` | `64M` | Size of the portblock tickle_dir volume |
| `ha_gateway_fstype` | `ext4` | Filesystem for the portblock tickle_dir and data volumes |
| `ha_gateway_filesystem_blocksize` | `4096` | Filesystem block size; forces 4K for cross-node 4Kn sector compatibility |
| `ha_gateway_drbd_options` | see defaults | DRBD resource options for HA operation |
| `ha_gateway_iscsi_port` | `3260` | Default iSCSI target port |
| `ha_gateway_iscsi_iqn_base` | `iqn.2026-06.com.linbit` | Default IQN base when `iqn` is not set on target |
| `ha_gateway_nfs_port` | `2049` | NFS service port |
| `ha_gateway_nfs_implementation` | `kernel` | Default NFS server for exports that do not set `implementation`: `kernel` (in-kernel nfsd) or `ganesha` (NFS-Ganesha userspace server) |
| `ha_gateway_nfs_allowed_ips` | `["0.0.0.0/0.0.0.0"]` | Default client CIDRs for NFS exports; use the dotted-mask form (`rpc.mountd` rejects `0.0.0.0/0`, and a literal `0.0.0.0/0` is auto-corrected at template time). An export with an IPv6 service IP turns this default into `*`, since mountd also ignores `::/0` |
| `ha_gateway_nfs_options` | `rw,all_squash,anonuid=0,anongid=0` | Default NFS export options |
| `ha_gateway_nvmeof_port` | `4420` | Default NVMe-oF target port |
| `ha_gateway_nvmeof_nqn_base` | `nqn.2026-06.io.linbit:nvme` | Default NQN base when `nqn` is not set on a target; must include the `:nvme` segment per NVMe-oF spec (`<vendor>:nvme:<subsystem>`) |
| `linstor_api_delegate` | `localhost` | Delegation target for LINSTOR API tasks; override to a cluster node (for example `{{ groups['linstor_controllers'][0] }}`) when the Ansible control node cannot directly reach the LINSTOR controller API endpoint |

## Resource naming

LINSTOR resource definition names follow the LINSTOR Gateway scheme so the CLI can recognize them:

| Protocol | LINSTOR resource name | Example |
|---|---|---|
| iSCSI | WWN (last colon-separated part of IQN) | `iqn.2026-06.com.linbit:web` → `web` |
| NFS | target name as-is | `name: shared` → `shared` |
| NVMe-oF | NQN subsystem (last colon-separated part of NQN) | `nqn.2026-06.io.linbit:nvme:fast` → `fast` |

When `iqn` or `nqn` is omitted, defaults `ha_gateway_iscsi_iqn_base:{name}` / `ha_gateway_nvmeof_nqn_base:{name}` are used, so the WWN/subsystem becomes `{name}`.
A name that starts with the protocol is kept too, as `linstor-gateway nfs create nfs-shared` keeps it: `name: nfs-shared` becomes the resource `nfs-shared`, the export root `/srv/gateway-exports/nfs-shared` and the promoter file `linstor-gateway-nfs-nfs-shared.toml`.
An iSCSI WWN must start with a lowercase letter and hold only lowercase letters, digits and `-`, since the target driver rejects `_`, and an NQN needs exactly three `:`-separated parts. The role fails on a target that breaks either rule, before it creates anything.
Because the resource namespace is shared across protocols (no per-protocol prefix), an iSCSI target `name: data` collides with an NFS export `name: data`. The role asserts uniqueness across all targets.
The `linbit.linstor.gateway_targets` filter applies these rules and defaults, and the role deploys its targets from the filter's output, so another role that reads the same lists through the filter gets the same names.

Promoter config files are stored in LINSTOR as external files with the path pattern `/etc/drbd-reactor.d/linstor-gateway-{protocol}-{resource}.toml`, where `{resource}` is the LINSTOR resource name from the table, as `linstor-gateway` names them. The LINSTOR controller distributes them to every satellite holding a replica of the attached resource definition. This filename pattern is what makes the resources visible to `linstor-gateway <protocol> list`.

DRBD device paths follow the resource name, for example `/dev/drbd/by-res/shared/0`.

## iSCSI targets

Each entry in `linstor_iscsi_targets`:

| Key | Required | Default | Description |
|---|---|---|---|
| `name` | yes | | Target name (WWN portion of IQN; see Resource Naming) |
| `service_ips` | yes | | List of VIPs, with or without a prefix (iSCSI portals) |
| `volumes` | yes | | List of volume definitions (`size` key) |
| `nodes` | no | (autoplace) | Inventory hostnames for manual placement (at least `place_count`, max 3); omit for autoplace; mutually exclusive with `resource_group` |
| `resource_group` | no | | Pre-existing LINSTOR resource group for autoplace (must already exist); mutually exclusive with `nodes` |
| `storage_pool` | no | `ha_gateway_storage_pool` | Storage pool for the diskful replicas, ignored when `resource_group` is set. Required, here or in `ha_gateway_storage_pool`, for a target with `nodes`, and must exist on its first `place_count` nodes. For autoplace without a `resource_group`, empty lets LINSTOR pick a pool |
| `place_count` | no | `ha_gateway_place_count` | Replica count for manual placement and for autoplace without a `resource_group`, ignored when `resource_group` is set (the group defines it) |
| `layer_list` | no | (LINSTOR default) | DRBD layer stack, e.g. `[DRBD, LUKS, STORAGE]`; applies to manual or autoplace, ignored when `resource_group` is set (the group defines layers) |
| `iqn` | no | `{{ iqn_base }}:{{ name }}` | iSCSI Qualified Name |
| `target_port` | no | `3260` | iSCSI target port |
| `implementation` | no | (auto) | iSCSI implementation: `lio`, `tgt`, or `scst` |
| `allowed_initiators` | no | `[]` | List of initiator IQNs for ACLs |
| `username` | no | | CHAP authentication username |
| `password` | no | | CHAP authentication password |
| `fstype` | no | `ext4` | Portblock tickle_dir filesystem |
| `state` | no | `present` | `present` or `absent` |

## NFS exports

Each entry in `linstor_nfs_exports`:

| Key | Required | Default | Description |
|---|---|---|---|
| `name` | yes | | Export name (becomes the LINSTOR resource name; see Resource Naming) |
| `service_ips` | yes | | List of VIPs, with or without a prefix |
| `exports` | yes | | List of export definitions (see below) |
| `nodes` | no | (autoplace) | Inventory hostnames for manual placement (at least `place_count`, max 3); omit for autoplace; mutually exclusive with `resource_group` |
| `resource_group` | no | | Pre-existing LINSTOR resource group for autoplace (must already exist); mutually exclusive with `nodes` |
| `storage_pool` | no | `ha_gateway_storage_pool` | Storage pool for the diskful replicas, ignored when `resource_group` is set. Required, here or in `ha_gateway_storage_pool`, for a target with `nodes`, and must exist on its first `place_count` nodes. For autoplace without a `resource_group`, empty lets LINSTOR pick a pool |
| `place_count` | no | `ha_gateway_place_count` | Replica count for manual placement and for autoplace without a `resource_group`, ignored when `resource_group` is set (the group defines it) |
| `layer_list` | no | (LINSTOR default) | DRBD layer stack, e.g. `[DRBD, LUKS, STORAGE]`; applies to manual or autoplace, ignored when `resource_group` is set (the group defines layers) |
| `fstype` | no | `ext4` | Default filesystem for all volumes |
| `port` | no | `2049` | NFS service port |
| `implementation` | no | `ha_gateway_nfs_implementation` | `kernel` (in-kernel nfsd) or `ganesha` (NFS-Ganesha userspace server) |
| `state` | no | `present` | `present` or `absent` |

Each entry in `exports`:

| Key | Required | Default | Description |
|---|---|---|---|
| `size` | yes | | Export volume size (for example `50G`) |
| `path` | no | `/` | Path under `/srv/gateway-exports/<resource_name>/`; clients mount via the full server path (for example `mount -t nfs <VIP>:/srv/gateway-exports/shared/data /mnt`) |
| `allowed_ips` | no | `ha_gateway_nfs_allowed_ips` | List of client CIDRs; use the dotted-mask form (for example `192.168.0.0/255.255.0.0`) for the broadest mountd/linstor-gateway compatibility |
| `export_options` | no | `ha_gateway_nfs_options` | NFS export options |
| `fstype` | no | service-level `fstype` | Filesystem for this volume |

Multiple exports within a single NFS service are supported and fail over together as a unit.

### Kernel and Ganesha implementations

Set `implementation: ganesha` on an export to serve it with the NFS-Ganesha userspace server instead of the in-kernel nfsd.
This mirrors `linstor-gateway nfs create --implementation=ganesha`, and the resulting promoter config is interoperable with the `linstor-gateway` CLI.

The kernel NFS server is a per-host singleton: multiple kernel NFS service definitions must use non-overlapping nodes, so the role applies `do_not_place_with_regex` on autoplace and validates non-overlapping placement.
Ganesha exports have no such restriction and may colocate, so these checks apply only to kernel exports.
Ganesha applies one client allowlist per server, so the per-export `allowed_ips` are combined into a single `clients` list for the export (a catch-all entry becomes `*`).

Ganesha exports require the `ganesha-nfs` OCF resource agent and the NFS-Ganesha daemon on the satellites.
Run `gateway_satellite` with `gateway_satellite_ganesha: true`, and `resource_agents_upstream` with `resource_agents_upstream_version: main`, since the agent is not part of a `resource-agents` release yet.

## NVMe-oF targets

Each entry in `linstor_nvmeof_targets`:

| Key | Required | Default | Description |
|---|---|---|---|
| `name` | yes | | Target name (NQN subsystem; see Resource Naming) |
| `nqn` | no | `{{ nqn_base }}:{{ name }}` | NVMe Qualified Name; auto-generated from `ha_gateway_nvmeof_nqn_base` and target name if omitted |
| `service_ips` | yes | | List of VIPs, with or without a prefix |
| `volumes` | yes | | List of volume definitions (`size` key) |
| `nodes` | no | (autoplace) | Inventory hostnames for manual placement (at least `place_count`, max 3); omit for autoplace; mutually exclusive with `resource_group` |
| `resource_group` | no | | Pre-existing LINSTOR resource group for autoplace (must already exist); mutually exclusive with `nodes` |
| `storage_pool` | no | `ha_gateway_storage_pool` | Storage pool for the diskful replicas, ignored when `resource_group` is set. Required, here or in `ha_gateway_storage_pool`, for a target with `nodes`, and must exist on its first `place_count` nodes. For autoplace without a `resource_group`, empty lets LINSTOR pick a pool |
| `place_count` | no | `ha_gateway_place_count` | Replica count for manual placement and for autoplace without a `resource_group`, ignored when `resource_group` is set (the group defines it) |
| `layer_list` | no | (LINSTOR default) | DRBD layer stack, e.g. `[DRBD, LUKS, STORAGE]`; applies to manual or autoplace, ignored when `resource_group` is set (the group defines layers) |
| `target_port` | no | `4420` | NVMe-oF target port |
| `fstype` | no | `ext4` | Portblock tickle_dir filesystem |
| `state` | no | `present` | `present` or `absent` |

## Per-target placement

Each target supports two placement modes:

**Explicit nodes** (recommended for production): provide a `nodes` list with at least `place_count` entries (max 3).
The first `place_count` nodes receive diskful replicas.
Any additional nodes are placed as diskless (explicit TieBreaker control).
All nodes are placed in a single batch API call.

Examples with `place_count: 2` (default):
- `nodes: [A, B]`: 2 diskful, LINSTOR auto-creates a TieBreaker on a random satellite.
- `nodes: [A, B, C]`: 2 diskful on A and B, diskless on C (you control the TieBreaker node).

With `place_count: 3` and `nodes: [A, B, C]`, all three are diskful and quorum is inherent.
All diskful nodes must be diskful satellites (a storage pool targets them).

**Autoplace**: omit `nodes` (or set `nodes: []`) to let LINSTOR select nodes automatically based on `place_count`.
The role queries LINSTOR after placement to discover the selected nodes and deploys promoter configs accordingly.
Set a `resource_group` to have the group control placement (storage pool, replica count, and constraints).
A `resource_group` implies autoplace and cannot be combined with `nodes`.

## Dependencies

No hard role dependencies.
`linbit.linstor.gateway_satellite` must run on all satellite nodes before this role (see Requirements above).
It installs DRBD Reactor (`linbit.drbd_reactor.reactor_install`) transitively.

## Example playbook

```yaml
- name: Deploy HA gateway targets
  hosts: linstor_cluster
  any_errors_fatal: true
  become: true
  tasks:
    - name: Create HA gateway targets
      ansible.builtin.import_role:
        name: linbit.linstor.ha_gateway
```

With `group_vars/all/ha-gateway.yaml`:

```yaml
# iSCSI target with 2 replicas (default) -> LINSTOR resource "web" (= IQN WWN)
# LINSTOR auto-creates a TieBreaker on a third satellite for quorum
linstor_iscsi_targets:
  - name: web
    iqn: iqn.2026-06.com.linbit:web
    service_ips:
      - 192.168.222.240/24
    volumes:
      - size: 10G
    storage_pool: sp-fast
    nodes:
      - node-1
      - node-2

# NFS export with 2 replicas -> LINSTOR resource "shared"
linstor_nfs_exports:
  - name: shared
    service_ips:
      - 192.168.222.241
    exports:
      - path: /data
        size: 50G
      - path: /home
        size: 100G
    nodes:
      - node-4
      - node-5

# NVMe-oF target with 2 replicas -> LINSTOR resource "fast" (= NQN subsystem)
# NQN auto-generated from ha_gateway_nvmeof_nqn_base when omitted
linstor_nvmeof_targets:
  - name: fast
    service_ips:
      - 192.168.222.242
    volumes:
      - size: 20G
    nodes:
      - node-1
      - node-2
```

Autoplace targets (omit `nodes` to let LINSTOR select nodes automatically):

```yaml
# group_vars/all/ha-autoplace.yaml
# No 'nodes' key - LINSTOR autoplace selects satellites based on place_count
linstor_iscsi_targets:
  - name: auto
    service_ips:
      - 192.168.222.246
    volumes:
      - size: 10G
    storage_pool: sp0

linstor_nfs_exports:
  - name: auto
    service_ips:
      - 192.168.222.247
    exports:
      - path: /data
        size: 50G
```

NVMe-oF target with 3 diskful replicas (inherent quorum, no dedicated TieBreaker needed):

```yaml
# group_vars/all/ha-3-replica-nvmeof.yaml
linstor_nvmeof_targets:
  - name: critical
    nqn: nqn.2026-06.io.linbit:nvme:critical
    service_ips:
      - 192.168.222.243
    volumes:
      - size: 100G
    place_count: 3
    nodes:
      - node-1
      - node-2
      - node-3
```

Explicit TieBreaker placement (2 diskful + 1 diskless on a specific node):

```yaml
# group_vars/all/ha-explicit-tiebreaker.yaml
linstor_iscsi_targets:
  - name: pinned
    service_ips:
      - 192.168.222.250
    volumes:
      - size: 10G
    # place_count defaults to 2: node-1 and node-2 are diskful,
    # node-3 is placed as diskless (TieBreaker)
    nodes:
      - node-1
      - node-2
      - node-3
```

Multiple NFS services on non-overlapping nodes:

```yaml
# group_vars/all/ha-multi-nfs.yaml
# The kernel NFS server cannot have more than one instance per node
linstor_nfs_exports:
  - name: engineering
    service_ips:
      - 192.168.222.243
    exports:
      - path: /builds
        size: 100G
    nodes:
      - node-1
      - node-2
  - name: marketing
    service_ips:
      - 192.168.222.244
      - 10.0.0.244
    exports:
      - path: /assets
        size: 200G
    nodes:
      - node-4
      - node-5
```

Ganesha (userspace NFS) exports, including two services colocated on the same nodes (which the kernel server cannot do):

```yaml
# group_vars/all/ha-ganesha-nfs.yaml
# Requires gateway_satellite_ganesha: true and resource_agents_upstream_version: main
linstor_nfs_exports:
  - name: research
    service_ips:
      - 192.168.222.245
    implementation: ganesha
    exports:
      - path: /datasets
        size: 500G
        allowed_ips:
          - 10.0.0.0/8
    nodes:
      - node-1
      - node-2
  - name: scratch
    service_ips:
      - 192.168.222.246
    implementation: ganesha
    exports:
      - path: /tmp1
        size: 100G
      - path: /tmp2
        size: 100G
    nodes:
      - node-1
      - node-2
```

Targets with a pre-existing resource group (storage pool, replica count, and constraints managed externally).
A `resource_group` drives LINSTOR autoplace, so do not set `nodes` on these targets:

```yaml
# group_vars/all/ha-custom-rg.yaml
linstor_iscsi_targets:
  - name: database
    service_ips:
      - 192.168.222.248
    volumes:
      - size: 100G
    resource_group: rg-ssd-fast

linstor_nfs_exports:
  - name: archive
    service_ips:
      - 192.168.222.249
    exports:
      - path: /archive
        size: 500G
    resource_group: rg-hdd-bulk
```

iSCSI target with CHAP authentication and initiator ACLs:

```yaml
# group_vars/all/ha-iscsi-chap.yaml
linstor_iscsi_targets:
  - name: secure
    iqn: iqn.2026-06.com.linbit:secure
    service_ips:
      - 192.168.222.245
    # multi-LUN
    volumes:
      - size: 50G
      - size: 100G
    nodes:
      - node-1
      - node-2
    username: admin
    password: s3cret
    allowed_initiators:
      - iqn.2026-06.com.linbit:initiator1
      - iqn.2026-06.com.linbit:initiator2
```

Remove targets by setting `state: absent`:

```yaml
linstor_iscsi_targets:
  - name: web
    state: absent

linstor_nfs_exports:
  - name: shared
    state: absent

linstor_nvmeof_targets:
  - name: fast
    state: absent
```

## License

MIT

## Author information

[LINBIT](https://linbit.com)
