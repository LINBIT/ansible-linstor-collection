# ha_database

Configure highly available LINSTOR database storage using DRBD replication and DRBD Reactor.

This role works for both new deployments and existing production clusters.
It migrates the LINSTOR database onto a DRBD resource replicated across 2-3 combined controller and satellite nodes.
DRBD Reactor manages automatic failover of the controller service.

The role is idempotent: it checks the `Aux/ClusterIsHA` controller property and skips if the conversion has already been completed.
It also skips when the `linstor_db` resource definition already exists, so a cluster converted outside this role — for example with the `linstor-controller-ha-setup` script that ships with `linstor-controller` 1.35.0 and later — is detected and left untouched.
It also skips when the inventory contains fewer than 2 combined nodes or fewer than 3 total satellites.
This makes it safe to include in deployment playbooks that run repeatedly, even for standalone controller clusters.

## Requirements

The role requires 2-3 Combined LINSTOR nodes: hosts that are LINSTOR controllers and are also diskful satellites (a storage pool targets them).
The play can target any host group that includes the combined nodes, such as `linstor_cluster`.
The role determines which nodes to act on from inventory groups, not from the play's host list.

The total LINSTOR cluster must have at least 3 satellites (for quorum).
In a 2-node combined setup, LINSTOR auto-quorum adds a diskless TieBreaker on another satellite automatically.

DRBD Reactor is installed automatically if not already present via a dynamic `include_role` of `linbit.drbd_reactor.reactor_install`.

## External database

The role also works when `controller_install` connects the controllers to an external MariaDB, MySQL, or PostgreSQL database.
The DRBD resource then holds no database, but it still carries the rest of `/var/lib/linstor`, such as the controller's HTTPS keystore (`autohttps-keystore.p12`) and its automatic database exports.
The keystore follows the active controller, so clients that trust its certificate keep working after a failover.
DRBD quorum and DRBD Reactor decide which node runs the controller, as they do with the built-in database.

## Role variables

See `defaults/main.yml`.

| Variable | Default | Description |
|---|---|---|
| `ha_database_pool` | `""` | Storage pool for the HA database resource; empty auto-selects the first diskful pool name alphabetically on the combined nodes; an explicitly set pool must exist as a diskful pool on every combined node |
| `ha_database_rg` | `linstor-db-grp` | LINSTOR resource group name |
| `ha_database_res_size` | `200M` | Size of the HA database resource |
| `ha_database_max_controllers` | `3` | Maximum number of combined controller nodes allowed |
| `ha_database_allow_2_replica` | `false` | Allow 2-combined + tiebreaker topology when 3+ diskful satellites exist; the role otherwise fails and asks for a third combined node (ignored with only 2 diskful satellites) |
| `ha_database_haproxy` | `false` | Deploy the `ha_controller_proxy` role on the controllers after conversion, an HAProxy alternative to `linstor_ha_vip` (see [HA controller proxy](#ha-controller-proxy)) |
| `ha_database_drbd_options` | *(see defaults)* | DRBD options applied to the resource group |
| `linstor_ha_vip` | `""` | Virtual IP for the HA controller, for example `10.0.0.100`, shared with `ssl_init` and `gateway_install` (see [HA controller VIP](#ha-controller-vip)) |
| `linstor_api_delegate` | `localhost` | Delegation target for LINSTOR API tasks; override to a cluster node (for example `{{ groups['linstor_controllers'][0] }}`) when the Ansible control node cannot directly reach the LINSTOR controller API endpoint |

## HA controller VIP

`linstor_ha_vip` floats an IPaddr2 resource with the active controller, for example `10.0.0.100`.
Set it once in the inventory: `ssl_init` adds it to the controller certificates, and `gateway_install` allows the LINSTOR GUI on it.
Once the cluster is converted, the role fails when `linstor_ha_vip` differs from the VIP of the conversion, and `cluster_init` and `ssl_init` fail before they change anything.
LINSTOR clients do not use it, since every client config lists all controllers and the client fails over across them on its own.
The VIP serves the LINSTOR GUI and storage plugins that take a single controller address.
When set, the role installs the IPaddr2 OCF resource agent through `linbit.drbd_reactor.resource_agents_upstream` (narrowed to just `IPaddr2`) on combined nodes where it is not already present.
Where the distribution `resource-agents` package is installed, for example with `gateway_satellite_resource_agents: distro`, `IPaddr2` is already there and this step is only a check.

## HA controller proxy

`ha_database_haproxy` deploys the [`ha_controller_proxy`](../ha_controller_proxy/README.md) role on the controller nodes after the conversion.
It runs a TCP-passthrough HAProxy instance that forwards client traffic to the active controller, so clients reach the controller from any controller node.
This is an alternative to `linstor_ha_vip`: the VIP floats a single address with the active node, while the proxy needs no floating address and works across routed and cloud networks.

## Converting a running cluster

The role converts a cluster that started with one controller, after more combined nodes join the `linstor_controllers` group, whether `cluster_init` runs again or the role runs alone.
Before the conversion, it prepares each combined node that was a satellite only:

- It installs the controller through `controller_install` where the package is missing.
- It copies `/etc/linstor/linstor.toml` and root's `linstor-client.conf` from the running controller, so the new controllers get its HTTPS settings, master passphrase and auth token.
- When the running controller serves HTTPS with `ssl_init` certificates, it includes `ssl_init`, which gives each new controller a certificate that covers every controller address and `linstor_ha_vip`.

After the conversion, it lists every controller in `/etc/linstor/linstor-client.conf` on each node, in root's client config on the controllers, and in the control node client config.

## Dependencies

No hard role dependencies.
`linbit.drbd_reactor.reactor_install` is included dynamically if DRBD Reactor is not present.

## Example playbook

```yaml
- name: LINSTOR HA database conversion
  hosts: linstor_cluster
  any_errors_fatal: true
  become: true
  tasks:
    - name: Convert LINSTOR database to HA
      ansible.builtin.import_role:
        name: linbit.linstor.ha_database
      vars:
        # If ha_database_pool is omitted, the role auto-selects from the
        # diskful pools on the combined nodes
        ha_database_pool: my-pool
```

With a floating VIP for the controller:

```yaml
- name: LINSTOR HA database conversion
  hosts: linstor_cluster
  any_errors_fatal: true
  become: true
  tasks:
    - name: Convert LINSTOR database to HA
      ansible.builtin.import_role:
        name: linbit.linstor.ha_database
      vars:
        ha_database_pool: my-pool
        linstor_ha_vip: "10.0.0.100"
```

## License

MIT

## Author information

[LINBIT](https://linbit.com)
