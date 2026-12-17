# client_install

Install and configure the LINSTOR client.

## Requirements

None.

## Role variables

See `defaults/main.yml`.

| Variable | Default | Description |
|---|---|---|
| `linstor_controller_addresses` | *(from inventory)* | Controller IPs for `linstor-client.conf`; auto-discovered from the `linstor_controllers` group `replication_ip` values |
| `linstor_client_auth_token` | `""` | Auth token for clusters with token authentication enabled, emitted as `auth-token =` in `linstor-client.conf` |
| `linstor_client_config_file` | `~/.config/linstor/linstor-client.conf` | Path of the `linstor-client.conf` on the control node; LINSTOR modules that run on the control node read the same path |
| `client_install_local_config` | `true` | Render the `linstor-client.conf` on the control node, set by `linstor_client_config_file`, also when `linstor_api_delegate` is a cluster node |
| `client_install_force_reconfigure` | `false` | Force the configure phase to re-run even when the package install is unchanged, re-asserts `/etc/linstor/` and re-templates `linstor-client.conf` (drift correction) |

The role always writes the full list of controller addresses to `linstor-client.conf`.
The LINSTOR client walks the list and connects to the first responder, so HA failover works without a virtual IP.
The client config lists every controller and never the HA controller VIP, since the client fails over across the controllers on its own.

The token-bearing configs are written by the `configure-control-node` task (the Ansible control node's `linstor_client_config_file`) and the `configure-controller-node` task (a controller's `/root/.config/linstor/linstor-client.conf`), both at mode `0600`.
The `auth_init` role drives both.
The control node render preserves an `auth-token` already present in the file when the file shares at least one controller address with the inventory, so re-runs and controller additions do not strip a saved token and a cluster at other addresses never inherits it.
With `linstor_ssl` true, a caller that passes no SSL settings, as the install roles do, also keeps the saved `linstor+ssl` scheme, `cafile`, `certfile` and `keyfile` of that cluster.
The system-wide `/etc/linstor/linstor-client.conf` written by `configure-client` never carries the token and stays a stock `0644` file.

## Control node configuration

By default the `linstor-client.conf` on the control node lives at `~/.config/linstor/linstor-client.conf`, the per-user location the `linstor` CLI and python-linstor read.

> [!IMPORTANT]
> Every cluster deployed from the same control node uses this one file.
> Deploying a second cluster, or running two playbooks at the same time, replaces the controller list and auth token of the first.
> A file that you keep there by hand is replaced the same way, and LINSTOR shows a user token only once.

To keep the clusters apart, give each cluster its own folder with its own inventory, and keep the cluster's client configuration and CA in that folder:

```yaml
all:
  vars:
    linstor_client_config_file: "{{ inventory_dir }}/linstor-client.conf"
```

The collection's action plugin passes the same path to every `linbit.linstor` module that runs on the control node as its `config_file` option, so you do not set it on each task.
The `ssl_init` role keeps the CA and certificates in the `ssl` folder beside that file, `ssl_init_local_dir`, so the same path keeps each cluster's CA apart too.
The file holds an auth token and the `ssl` folder a CA private key, so keep both out of version control.
If you add them to your Git ignore rules, `git clean -x` deletes them, and with them the only control node copy of the token and the CA key.
When moving an existing token-authenticated cluster to a new path, copy its current `linstor-client.conf` there first, because the role does not carry the token over from the old location.

### Delegating the LINSTOR API calls

`linstor_api_delegate` decides where the LINSTOR API calls run, not whether the roles write the control node file:

```yaml
all:
  vars:
    linstor_api_delegate: "{{ groups['linstor_controllers'][0] }}"
```

With a cluster node as the delegate, the modules read root's client configuration on that node, not the file on the control node.
The control node also does not need `python-linstor`, because every node that `controller_install` or `satellite_install` deployed has it through `linstor-client`.
Delegation works even when a firewall closes the controller's REST API ports (3370 and 3371) to the control node, because Ansible only needs SSH to reach the nodes.

The roles still write the control node file, the way `ssl_init` always keeps its CA and certificates in `ssl_init_local_dir`.
The control node then holds a copy of the auth token, which roles outside this collection read from `linstor_client_config_file`, such as the `linbit.linstor_integrations` platform roles.
Delegation alone does not keep clusters apart on the control node, so set the per-cluster path with it, as the example inventories do.

To write no `linstor-client.conf` on the control node, set `client_install_local_config: false`.
`ssl_init` still writes its CA and certificates to `ssl_init_local_dir`.
Without delegating, that leaves the modules without a saved token or CA file, which only works against a cluster without token authentication or HTTPS.

## Dependencies

None.

## Example playbook

```yaml
- name: Install LINSTOR client
  hosts: all
  any_errors_fatal: true
  become: true
  tasks:
    - ansible.builtin.import_role:
        name: linbit.linstor.client_install
```

## License

MIT

## Author information

[LINBIT](https://linbit.com)
