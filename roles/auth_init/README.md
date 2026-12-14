# auth_init

Initialize bearer token authentication for the LINSTOR&reg; REST API.

LINSTOR 1.34.0 adds bearer-token authentication for the REST API, which also enables HTTPS with a self-signed certificate.
This role initializes it on a deployed cluster.
It enables token authentication, creates the first user token, and distributes a per-satellite token to `/var/lib/linstor.d/auth.json`.

The user token is saved in two places: the `linstor-client.conf` on the control node, set by `linstor_client_config_file`, and the controller's `/root/.config/linstor/linstor-client.conf`.
The control node copy serves the `linbit.linstor` modules that run there and roles outside this collection that read the token from it, such as the `linbit.linstor_integrations` platform roles.
The controller copy serves the `linstor` CLI, and the modules when `linstor_api_delegate` is that controller.
Satellite nodes are left untouched; their CLI uses the satellite token automatically.

It gates on the controller's running version reported by the REST API, so it skips cleanly on controllers older than 1.34.0 and is safe to run by default.
Re-running is a no-op, and because LINSTOR reveals the user token only once, the saved configs are its only durable copy.

## Relationship to ssl_init

Token authentication is the default way to secure REST API access.
On clusters that use `ssl_init`, client certificates (mTLS) are the alternative, and the `ssl_init` role does not enable mTLS by default.
The [Authentication and encryption](../../docs/authentication-and-encryption.md) page lists the supported combinations.
When `linstor_ssl` and `linstor_ssl_mtls` are both true, this role does not turn on token authentication, because client certificates already authenticate REST API clients.
HTTPS enablement secures the client-to-controller REST API channel only.

Use `ssl_init` for:

- Wire-encrypting the controller-to-satellite channel (port 3367), which token authentication does not do.
- Providing CA-verifiable certificates for strict TLS clients.

When running this role on an already SSL-enabled cluster, set `auth_init_no_https: true` so it adds token authentication only and keeps the existing certificate, rather than overwriting it with a self-signed one.
The `cluster_init` role sets this automatically when `linstor_ssl` is enabled.

## Requirements

LINSTOR 1.34.0 or later on the cluster (older clusters skip through the version gate), and a python-linstor release with token authentication support on the host that runs the LINSTOR API calls: the Ansible control node, or the host `linstor_api_delegate` names.

Run after `cluster_membership`: satellite tokens are distributed to connected satellites.
Satellites that join later receive their token automatically on connect.

## Role variables

| Variable | Default | Description |
|---|---|---|
| `auth_init_description` | `ansible-managed` | Description label for the initial user token |
| `auth_init_no_https` | `false` | Skip the automatic HTTPS setup (use with `ssl_init`-managed HTTPS) |
| `auth_init_no_log` | `true` | Hide the raw token in task output |
| `auth_init_save_control_node` | `true` | Save the token to the control node client config |
| `auth_init_save_controllers` | `true` | Save the token to the root user's `/root/.config/linstor/linstor-client.conf` on controllers |
| `auth_init_client_https` | `{{ linstor_ssl \| default(false) }}` | Render client configs with the `linstor+ssl://` scheme |
| `auth_init_local_cafile` | `ssl_init` CA path when HTTPS, else empty | CA file for the control node client config |
| `auth_init_cluster_cafile` | `ssl_init` CA path when HTTPS, else empty | CA file for the controller-node client config |
| `linstor_client_config_file` | `~/.config/linstor/linstor-client.conf` | Control node client config the token is saved into; set in inventory so `client_install` and the LINSTOR modules share the path |
| `linstor_api_delegate` | `localhost` | Delegation target for LINSTOR API tasks; override to a cluster node (for example `{{ groups['linstor_controllers'][0] }}`) when the Ansible control node cannot directly reach the LINSTOR controller API endpoint |

The role refuses to initialize token authentication when the token would not be saved, that is when `auth_init_save_controllers` is `false` and `auth_init_save_control_node` or `client_install_local_config` is `false` too, since LINSTOR shows the first user token only once.
Reruns on a cluster that already has token authentication are not affected.

The HTTPS variables only matter on clusters that ran `ssl_init` previously.
Authentication token initialization does not require `linstor-client.conf` configuration changes: the controller redirects a plain `linstor://` connection to HTTPS, and the client follows the redirect automatically.

## Dependencies

None.

## Example playbook

```yaml
- name: Secure the LINSTOR REST API with token authentication
  hosts: linstor_cluster
  become: true
  tasks:
    - name: Initialize LINSTOR token authentication
      ansible.builtin.import_role:
        name: linbit.linstor.auth_init
```

To rotate satellite tokens or manage user tokens after initialization, use the `linbit.linstor.auth_init`, `linbit.linstor.auth_token`, and `linbit.linstor.auth_token_info` modules directly.

## How it works

On connect, the module reads the controller's running version from the REST API (`/v1/controller/version`) and compares the major.minor prefix against 1.34.
A controller older than 1.34.0 is skipped with a warning and no change.

Initialization itself is a single controller API call (`controller auth init`) that enables token authentication, enables HTTPS, mints the first user token, and distributes a satellite token to every connected satellite.
The raw user token is returned exactly once by that call and is never retrievable again; LINSTOR stores only its hash.

The role captures that one-time token and writes it into the client configuration files so the rest of the collection keeps working:

- Control node: `linstor_client_config_file`, by default `~/.config/linstor/linstor-client.conf`, so `linbit.linstor` modules that run on the control node authenticate automatically. The role also writes this copy when `linstor_api_delegate` is a cluster node.
- Controller nodes: `/root/.config/linstor/linstor-client.conf`, the location native `linstor controller auth init` uses, so the `linstor` CLI on a controller keeps working.
- Satellite nodes: not touched. Each already has its own token in `/var/lib/linstor.d/auth.json`, which the `linstor` CLI reads automatically.

Token reading is handled once at the collection's base level (`module_utils`), mirroring the `linstor` CLI resolution order: the `auth_token` parameter, then `auth-token` in `linstor-client.conf`, then the satellite `auth.json` fallback.
Every module inherits this, so no module or role needs token-specific code.

On re-runs the module detects authentication is already enabled, skips the init call, and returns no token, so the role reuses the token already saved in the control node config.
With a `linstor_api_delegate` other than `localhost`, it reuses the token in `/root/.config/linstor/linstor-client.conf` on the delegate instead, so name a controller there.
The role then writes that token to the control node config again.
This keeps re-runs idempotent and the saved configs stable.

## Recovering from a lockout

Because the user token is shown only once, losing it while authentication is enabled locks you out of the API (every request returns HTTP 401).
This can happen if the saved client configs are deleted, or if initialization enabled authentication but did not save the token.
The role detects this state on a later run (authentication enabled, but no token available on the control node, or on the `linstor_api_delegate` controller) and prints a warning with the two recovery paths below.

Recovery requires root (or equivalent) access to a node, and does not need the lost token:

- From any satellite, mint a fresh user token using the satellite's own token, which the CLI reads automatically from `/var/lib/linstor.d/auth.json`:

  ```sh
  linstor controller auth create recovery-admin
  ```

  Copy the printed token into the `[global]` section as `auth-token = <token>`, then re-run the role.
  With `linstor_api_delegate` set to `localhost`, the file is the control node's `linstor_client_config_file`.
  With a controller as the delegate, it is `/root/.config/linstor/linstor-client.conf` on that controller, which the re-run reads and copies to the control node.

- Or disable token authentication on the controller, which requires brief controller downtime:

  ```sh
  systemctl stop linstor-controller
  /usr/share/linstor-server/bin/linstor-config disable-token-auth
  systemctl start linstor-controller
  ```

  Re-running the role then re-initializes authentication and saves a fresh token.

## License

MIT

## Author information

[LINBIT](https://linbit.com)
