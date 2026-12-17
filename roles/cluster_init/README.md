# cluster_init

Deploy a complete LINSTOR cluster with a single role call.
The role runs these steps in order:

1. A check that each node has the addresses LINSTOR and DRBD use (when `cluster_init_network_check: true`), see [Address check](#address-check)
1. `linbit.drbd.drbd_install` with `tasks_from: secure-boot` (on `linstor_satellites` nodes with Secure Boot), which checks and enrolls the DRBD module signing key, see [`linbit.drbd.secure_boot`](https://github.com/LINBIT/ansible-drbd-collection/tree/main/roles/secure_boot)
1. `linbit.common.customer_repo` or `linbit.common.public_repo` (based on `cluster_init_repo_access`)
1. `linbit.linstor.satellite_install` (on `linstor_satellites` nodes)
1. `linbit.linstor.controller_install` (on `linstor_controllers` nodes)
1. `linbit.linstor.ssl_init` (when `linstor_ssl: true`)
1. `linbit.linstor.cluster_membership` (register all nodes)
1. `linbit.linstor.auth_init` (when `cluster_init_token_auth: true`)
1. `linbit.linstor.gateway_install` (when `cluster_init_linstor_gateway: true`)
1. `linbit.linstor.storage_pool` (when `cluster_init_deploy_storage: true`)
1. `linbit.linstor.resource_group` (when `cluster_init_deploy_resource_groups: true`)
1. `linbit.linstor.ha_database` (when `cluster_init_ha_database: true`)

## Requirements

The following inventory groups are used:

| Group | Description |
|---|---|
| `linstor_satellites` | Nodes to install the LINSTOR satellite on |
| `linstor_controllers` | Nodes to install the LINSTOR controller on |
| `linstor_diskful_satellites` | Optional child of `linstor_satellites` for inventory organization; reference it from a pool's `groups` key to scope placement |

## Role variables

| Variable | Default | Description |
|---|---|---|
| `cluster_init_repo_access` | `customer` | Repo access type: `customer` (LINBIT Customer Portal), `public` (the LINBIT PPA on Ubuntu and the LINBIT public repository on Proxmox VE, see [`linbit.common.public_repo`](https://github.com/LINBIT/ansible-common-collection/blob/main/roles/public_repo/README.md)), or `none` (self-managed repos). Every other distribution, including plain Debian, needs `customer` or `none` |
| `cluster_init_linstor_gateway` | `false` | Also install LINSTOR Gateway on the cluster |
| `cluster_init_deploy_storage` | `true` | Create storage pools from `linstor_storage_pools` inventory variable. Auto-skips when no pool targets a host |
| `cluster_init_deploy_resource_groups` | `true` | Create resource groups from the `linstor_resource_groups` inventory variable |
| `cluster_init_ha_database` | `true` | Convert LINSTOR database to HA. Auto-skips unless at least 2 combined controller+satellite nodes and at least 3 total satellites exist |
| `linstor_ssl` | `false` | Encrypt all LINSTOR communication (HTTPS REST API + satellite SSL). The roles `cluster_init` runs and the `controller_env` lookup read the same variable |
| `linstor_ssl_mtls` | `false` | Restrict REST API to clients with a valid certificate (requires `linstor_ssl: true`). The `ssl_init` role reads it as the default of `ssl_init_https_mtls`, and the `auth_init` role leaves token authentication off; on a running cluster that already uses token authentication, `ssl_init` stops instead |
| `cluster_init_network_check` | `false` | Before anything is installed, check that each node has the addresses LINSTOR and DRBD use, see [Address check](#address-check) |
| `cluster_init_network_check_subnets` | `false` | With `cluster_init_network_check`, also require one subnet for the registration addresses and one for the `replication_ip` addresses, see [Address check](#address-check) |
| `cluster_init_token_auth` | `true` | Require token authentication for the REST API; the `auth_init` role is skipped on controllers older than version 1.34.0. Set to `false` to disable |

The [Authentication and encryption](../../docs/authentication-and-encryption.md) page lists the supported combinations of `linstor_ssl`, `linstor_ssl_mtls`, and `cluster_init_token_auth`.

When `cluster_init_deploy_storage` is enabled, the role includes `linbit.linstor.storage_pool` which reads the `linstor_storage_pools` inventory variable.
See the `storage_pool` role README for the full variable reference.

When `cluster_init_deploy_resource_groups` is enabled, the role includes `linbit.linstor.resource_group` which reads the `linstor_resource_groups` inventory variable.
See the `resource_group` role README for the entry keys.

When the `linstor_master_passphrase` inventory variable is set, `linbit.linstor.controller_install` writes it to `linstor.toml` on every controller, and the controller creates and unlocks the LINSTOR master passphrase by itself.
Resource groups with `LUKS` in their `layer_list` need it.
See the `controller_install` role README for the variable and the rules for changing it.

When `cluster_init_ha_database` is enabled, the role includes `linbit.linstor.ha_database`.
Set `ha_database_pool` in the playbook vars to specify which storage pool to use; when omitted, the role auto-selects from the diskful pools on the combined nodes.
See the `ha_database` role README for additional variables.

See also `linbit.linstor.satellite_install`, `linbit.linstor.controller_install`, and `linbit.linstor.cluster_membership` for their available variables.

### Address check

LINSTOR registers a node on any address and reports success, whether the node has that address or not.
A wrong `replication_ip` then leaves its node `OFFLINE`, and the run fails later at an unrelated task, or not at all.
With `cluster_init_network_check: true`, the role checks the addresses before it installs anything.

For each host, the check takes the addresses that LINSTOR and DRBD use:

- The address `cluster_membership` registers: `linstor_ip`, else `replication_ip`, else `ansible_host`.
- `replication_ip`, when it differs.

No two nodes may share one of these addresses, and the check compares them from the inventory alone.
An address with a prefix length, such as `192.168.222.10/24`, or a zone index, such as `fe80::1%eth1`, stops the play with a message that asks for the plain address.
Every other address must be on one of the interfaces of the host.
When an address is missing, the play stops and names the host, the missing address and the addresses the host has.
The check skips host names and loopback addresses.

`ansible_host` is checked only when LINSTOR registers it.
Otherwise it is only the address Ansible connects to, and the SSH connection already proves it works.

To run the check on its own, without installing anything, run the `linbit.linstor.network_check` playbook with the cluster inventory:

```bash
ansible-playbook -i hosts.yaml linbit.linstor.network_check
```

The playbook checks the hosts in `linstor_controllers` and `linstor_satellites`.
`--limit` narrows the checks on each node, and the duplicate check still compares every node in the inventory, so a new node cannot take the address of a node that is already deployed.

Before you run the check, confirm that `ansible all -m ansible.builtin.ping` reaches every host from the control node.
That proves the connection from the control node to each host, not the connections between the nodes.

It leaves these out:

- **Connections between the nodes:** it sends no ping, because a firewall can drop ICMP and still pass LINSTOR and DRBD traffic.
- **Ports:** nothing listens on the LINSTOR and DRBD ports before the packages are installed, and the install roles open the firewall ports as they run.
- **Subnets and prefixes:** LINSTOR and DRBD traffic can be routed, so nodes on different subnets, a `/32` on a tunnel interface, or a `/31` point-to-point link are all valid.
  Set `cluster_init_network_check_subnets: true` to check them anyway, see [Strict subnet check](#strict-subnet-check).
- **Virtual IP addresses:** `linstor_ha_vip` is on no node until DRBD Reactor promotes one.

#### Strict subnet check

When you know that the nodes are not routed, set `cluster_init_network_check_subnets: true` as well.
The check then reads the subnet of the interface that has each address, and requires:

- One subnet and prefix length for the registration addresses of all nodes.
- One subnet and prefix length for the `replication_ip` addresses of all nodes.

A node with a `/22` among nodes with a `/24`, or a node on another subnet, stops the play with a message that lists each node with its address and prefix length.
The two kinds of address can be on different subnets from each other.
Leave the option off for routed nodes, which LINSTOR and DRBD support.

## Dependencies

`linbit.linstor.satellite_install`, `linbit.linstor.controller_install`, `linbit.linstor.cluster_membership`

The address check uses the `linbit.common.in_network` filter.

Optional: `linbit.common.customer_repo`, `linbit.common.public_repo`, `linbit.linstor.ssl_init`, `linbit.linstor.auth_init`, `linbit.linstor.gateway_install`, `linbit.linstor.storage_pool`, `linbit.linstor.resource_group`, `linbit.linstor.ha_database` (included dynamically based on variables)

## Example playbook

Minimal deployment (install and register only):

```yaml
- name: Deploy LINSTOR
  hosts: linstor_cluster
  any_errors_fatal: true
  become: true
  tasks:
    - name: Install and initialize LINSTOR
      ansible.builtin.import_role:
        name: linbit.linstor.cluster_init
      vars:
        cluster_init_repo_access: customer   # cluster_init default
```

Full deployment with LINSTOR Gateway, storage pools, and HA database:

```yaml
- name: Deploy LINSTOR
  hosts: linstor_cluster
  any_errors_fatal: true
  become: true
  tasks:
    - name: Install and initialize LINSTOR
      ansible.builtin.import_role:
        name: linbit.linstor.cluster_init
      vars:
        cluster_init_deploy_storage: true
        cluster_init_ha_database: true      # cluster_init default
        cluster_init_linstor_gateway: true
        cluster_init_repo_access: customer  # cluster_init default
```

Full deployment with SSL/TLS encryption and client certificate authentication (mTLS) instead of token authentication:

```yaml
- name: Deploy LINSTOR
  hosts: linstor_cluster
  any_errors_fatal: true
  become: true
  tasks:
    - name: Install and initialize LINSTOR
      ansible.builtin.import_role:
        name: linbit.linstor.cluster_init
      vars:
        cluster_init_deploy_storage: true
        cluster_init_ha_database: true      # cluster_init default
        linstor_ssl: true
        linstor_ssl_mtls: true
        cluster_init_repo_access: customer  # cluster_init default
```

This encrypts the REST API (HTTPS on port 3371) and all controller-to-satellite connections (SSL on port 3367).
REST API clients authenticate with client certificates that `ssl_init` signs, which the role adds to the LINSTOR client configuration on every node and on the control node.
See the `ssl_init` role README for additional variables such as certificate parameters and passwords.

To use the LINBIT public repo instead of the customer portal (for example, on Proxmox):

```yaml
- name: Deploy LINSTOR
  hosts: linstor_cluster
  any_errors_fatal: true
  become: true
  tasks:
    - name: Install and initialize LINSTOR
      ansible.builtin.import_role:
        name: linbit.linstor.cluster_init
      vars:
        cluster_init_deploy_storage: true
        cluster_init_ha_database: true      # cluster_init default
        cluster_init_repo_access: public
```

To skip repo configuration entirely (self-managed repos, building from source):

```yaml
- name: Deploy LINSTOR
  hosts: linstor_cluster
  any_errors_fatal: true
  become: true
  tasks:
    - name: Install and initialize LINSTOR
      ansible.builtin.import_role:
        name: linbit.linstor.cluster_init
      vars:
        cluster_init_repo_access: none
```

Restrict LINSTOR Gateway satellite components to a subset of nodes using the `linstor_gateway_satellites` group:

```yaml
# hosts.yaml
# cluster_init filters gateway satellite components to this group when defined,
# otherwise falls back to all linstor_satellites
linstor_gateway_satellites:
  hosts:
    linstor-1:
    linstor-2:
```

Only `linstor-1` and `linstor-2` receive NFS/iSCSI resource agents, DRBD Reactor, and other satellite-side components.
All other satellites are left untouched.

## Equivalent play without `cluster_init`

For reference, the expanded form below calls each sub-role individually and is functionally equivalent to a single `cluster_init` call.
Use this form when you want to insert custom tasks between roles, run a different subset, or pin per-role variables that `cluster_init` does not expose.
For everyday deployments, prefer `cluster_init`.

```yaml
- name: Deploy LINSTOR
  hosts: linstor_cluster
  any_errors_fatal: true
  become: true
  vars:
    cluster_init_network_check: false    # cluster_init default
    cluster_init_network_check_subnets: false  # cluster_init default
    cluster_init_deploy_storage: true    # cluster_init default
    cluster_init_deploy_resource_groups: true  # cluster_init default
    cluster_init_ha_database: true       # cluster_init default
    cluster_init_linstor_gateway: false  # cluster_init default
    cluster_init_repo_access: customer   # cluster_init default
    linstor_ssl: false                   # cluster_init default
    linstor_ssl_mtls: false              # cluster_init default
    cluster_init_token_auth: true        # cluster_init default
    # Inventory variable that controller_install reads itself, shown here for completeness
    linstor_master_passphrase: "{{ vault_linstor_master_passphrase }}"
  tasks:
    - name: Check that each node has its LINSTOR addresses
      tags:
        - linstor
        - linstor_network_check
      ansible.builtin.include_role:
        name: linbit.linstor.cluster_init
        tasks_from: check-addresses
        apply:
          tags:
            - linstor
            - linstor_network_check
      when: cluster_init_network_check | bool

    - name: Configure LINBIT public repo
      tags:
        - linstor
        - linstor_registration
      ansible.builtin.include_role:
        name: linbit.common.public_repo
        apply:
          tags:
            - linstor
            - linstor_registration
      when: cluster_init_repo_access == 'public'

    - name: Configure LINBIT customer repo
      tags:
        - linstor
        - linstor_registration
      ansible.builtin.include_role:
        name: linbit.common.customer_repo
        apply:
          tags:
            - linstor
            - linstor_registration
      when: cluster_init_repo_access == 'customer'

    - name: Install LINSTOR satellite
      tags:
        - linstor
        - linstor_installation
      ansible.builtin.include_role:
        name: linbit.linstor.satellite_install
        apply:
          tags:
            - linstor
            - linstor_installation
      when: inventory_hostname in groups['linstor_satellites']

    - name: Install LINSTOR controller
      tags:
        - linstor
        - linstor_installation
      ansible.builtin.include_role:
        name: linbit.linstor.controller_install
        apply:
          tags:
            - linstor
            - linstor_installation
      when: inventory_hostname in groups['linstor_controllers']

    - name: Configure LINSTOR SSL/TLS
      tags:
        - linstor
        - linstor_ssl
      ansible.builtin.include_role:
        name: linbit.linstor.ssl_init
        apply:
          tags:
            - linstor
            - linstor_ssl
      when: linstor_ssl | bool

    - name: Register LINSTOR cluster membership
      tags:
        - linstor
        - linstor_cluster_membership
      ansible.builtin.include_role:
        name: linbit.linstor.cluster_membership
        apply:
          tags:
            - linstor
            - linstor_cluster_membership

    - name: Initialize LINSTOR token authentication
      tags:
        - linstor
        - linstor_auth
      ansible.builtin.include_role:
        name: linbit.linstor.auth_init
        apply:
          tags:
            - linstor
            - linstor_auth
      vars:
        auth_init_no_https: "{{ linstor_ssl | bool }}"
      when: cluster_init_token_auth | bool

    - name: Install LINSTOR Gateway
      tags:
        - linstor
        - linstor_installation
        - linstor_gateway
      ansible.builtin.include_role:
        name: linbit.linstor.gateway_install
        apply:
          tags:
            - linstor
            - linstor_installation
            - linstor_gateway
      when: cluster_init_linstor_gateway | bool

    - name: Create LINSTOR storage pools
      tags:
        - linstor
        - linstor_storage_pool
      ansible.builtin.include_role:
        name: linbit.linstor.storage_pool
        apply:
          tags:
            - linstor
            - linstor_storage_pool
      when: cluster_init_deploy_storage | bool

    - name: Create LINSTOR resource groups
      tags:
        - linstor
        - linstor_resource_group
      ansible.builtin.include_role:
        name: linbit.linstor.resource_group
        apply:
          tags:
            - linstor
            - linstor_resource_group
      when: cluster_init_deploy_resource_groups | bool

    # Requires storage pools to already exist in the cluster
    # The role self-detects diskful nodes from a live query and skips when they are absent
    - name: Convert LINSTOR database to HA
      tags:
        - linstor
        - linstor_ha_database
      ansible.builtin.include_role:
        name: linbit.linstor.ha_database
        apply:
          tags:
            - linstor
            - linstor_ha_database
      when: cluster_init_ha_database | bool
```

## License

MIT

## Author information

[LINBIT](https://linbit.com)
