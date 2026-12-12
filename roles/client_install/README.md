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
| `client_install_local_config` | `true` unless `linstor_api_delegate` points at another host | Render the `linstor-client.conf` on the control node, set by `linstor_client_config_file` |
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

To keep the clusters apart, choose one of these options in each cluster's inventory:

1. Delegate the LINSTOR API calls to the first LINSTOR controller node:

   ```yaml
   all:
     vars:
       linstor_api_delegate: "{{ groups['linstor_controllers'][0] }}"
   ```

   `client_install_local_config` then defaults to `false`, and the role writes nothing on the control node.
   The control node also does not need `python-linstor`, because every node that `controller_install` or `satellite_install` deployed has it through `linstor-client`.
   Delegation works even when a firewall closes the controller's REST API ports (3370 and 3371) to the control node, because Ansible only needs SSH to reach the nodes.

1. Give each cluster its own folder with its own inventory, and keep the cluster's client configuration and CA in that folder:

   ```yaml
   all:
     vars:
       linstor_client_config_file: "{{ inventory_dir }}/linstor/linstor-client.conf"
       ssl_init_local_dir: "{{ inventory_dir }}/linstor/ssl"
   ```

   The collection's action plugin passes the same path to every `linbit.linstor` module that runs on the control node as its `config_file` option, so you do not set it on each task.
   `ssl_init_local_dir` does the same for the `ssl_init` CA and certificates.
   The folder holds an auth token and a CA private key, so keep it out of version control.
   If you add the folder to your Git ignore rules, `git clean -x` deletes it, and with it the only control node copy of the token and the CA key.
   When moving an existing token-authenticated cluster to a new path, copy its current `linstor-client.conf` there first, because the role does not carry the token over from the old location.

Setting `client_install_local_config: false` without delegating leaves the modules without a saved token or CA file, which only works against a cluster without token authentication or HTTPS.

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
