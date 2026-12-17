# gateway_install

Install the `linstor-gateway` binary and service.

The role installs the `linstor-gateway` daemon (via package manager or GitHub release), deploys its configuration, opens firewall port `8337/tcp`, and starts the service.

On satellite nodes, the role also installs satellite-side components via `linbit.linstor.gateway_satellite` (NFS/iSCSI resource agents, DRBD Reactor, supplemental packages).
Standalone controllers get the daemon and its token but no satellite components, since the LINSTOR GUI's Gateway mode talks to the daemon on the controller.

By default, satellite related components are installed on all `linstor_satellites`.
In larger clusters, where LINSTOR Gateway resources might be restricted to a small subset of nodes, define hosts as members of the `linstor_gateway_satellites` group to restrict installation to those nodes only.

## Requirements

The following inventory groups must be defined:

| Group | Description |
|---|---|
| `linstor_controllers` | Controller nodes (`linstor-gateway` daemon only) |
| `linstor_satellites` | All satellite nodes |
| `linstor_gateway_satellites` | (optional) Satellites to install LINSTOR Gateway components on; falls back to all `linstor_satellites` if not defined |

## Role variables

| Variable | Default | Description |
|---|---|---|
| `gateway_install_package_state` | `present` | Package state for `linstor-gateway`; set `latest` to upgrade |
| `gateway_install_from_github` | `false` | Skip the package manager and install the latest release binary from GitHub; useful when the package repositories lag behind an upstream release |
| `gateway_install_firewall_rules` | `true` | Manage firewall rules for LINSTOR Gateway ports; set `false` to skip |
| `gateway_install_firewalld_zone` | `""` | firewalld zone to open the LINSTOR Gateway ports in; empty uses the default zone, set it when a zone is bound to a source; ignored by UFW |
| `gateway_install_firewall_ports` | `8337/tcp` | Ports to open in firewalld or UFW for LINSTOR Gateway |
| `gateway_install_force_reconfigure` | `false` | Force the configure phase to re-run even when the package install is unchanged; also re-runs `gateway_satellite` on satellites (drift correction) |
| `linstor_ha_vip` | `""` | Virtual IP of the HA controller, allowed as an origin of the LINSTOR GUI |
| `linstor_api_delegate` | `localhost` | Delegation target for LINSTOR API tasks; override to a cluster node (for example `{{ groups['linstor_controllers'][0] }}`) when the Ansible control node cannot directly reach the LINSTOR controller API endpoint |

## Controller REST endpoint

The `controllers` list in `linstor-gateway.toml` has to name the scheme and port the controller actually serves.
The role writes `https://<address>:3371` when the REST API runs over HTTPS and `http://<address>:3370` otherwise.

HTTPS applies when `linstor_ssl` is set for a cluster initialized with [`ssl_init`](../ssl_init/README.md), or when the controller has token authentication enabled, which turns on auto-HTTPS unless `auth_init_no_https` was set during [`auth_init`](../auth_init/README.md).
Token authentication is auto-detected from the controller, and `gateway_satellite_token_auth` forces it either way.

Plain HTTP against a token-authenticated controller does not work.
The controller answers port 3370 with a redirect to the HTTPS endpoint, and the daemon's Go client drops the `Authorization` header across the scheme and port change, so every LINSTOR Gateway operation fails with a misleading `404 Not Found`.

## LINSTOR GUI access

The LINSTOR GUI's Gateway mode calls the daemon from the browser, so the daemon has to allow the GUI's origin.
`linstor-gateway` derives its own allowed origins only from bare controller addresses on port 3370, which the URLs in `controllers` do not match.
The role therefore writes `cors_allowed_origins` in the `[server]` section: the GUI on every controller address and on `linstor_ha_vip`, with the same scheme and port as `controllers`.

## Token authentication

On a token-authenticated cluster the role adds a `token_file` key to the `[linstor]` section, which `linstor-gateway` 2.3.0 and later read natively.
It points at a dedicated per-node token that the role creates with `linbit.linstor.auth_token` at `/etc/linstor-gateway/auth-token` on every node that runs the daemon, controller-only nodes included.
Set `gateway_satellite_token_force: true` to replace the token on the next run, for rotation or after the token was revoked.
The daemon reads the token once at startup, so it cannot use the satellite token in `/var/lib/linstor.d/auth.json`, which the controller replaces every time it starts.
The role never writes the `token` key, so the two can never be set at the same time, which `linstor-gateway` rejects.

Creating the token needs the controller API, so the role leaves `token_file` out when the inventory has no `linstor_controllers` group.
`linstor-gateway server` exits when `token_file` names a file it cannot read.

Earlier `linstor-gateway` releases ignore `token_file` and fail against a token-authenticated controller.

## Certificate trust

Token authentication serves the REST API over HTTPS, so the daemon also has to trust the controller's certificate.
The role resolves the trust on every node that runs the daemon, in this order:

1. `gateway_satellite_ca_cert` content when set, installed into the operating system trust store.
1. The [`ssl_init`](../ssl_init/README.md) CA when present, installed the same way.
1. Otherwise, the certificate the controller generated for itself when token authentication enabled HTTPS. The role fetches it from the controller and passes it to the daemon alone, as golinstor's `LS_ROOT_CA` environment variable in the `/etc/systemd/system/linstor-gateway.service.d/root-ca.conf` drop-in.

The drop-in keeps the self-generated certificate out of the system trust store, which is not meant for internal certificates.
The role removes the drop-in once one of the CAs is available.
A controller that regenerates its certificate, for example when it expires after a year, needs a rerun with `gateway_install_force_reconfigure=true`.

## Client certificate

With `linstor_ssl_mtls`, the controller accepts HTTPS connections only from clients that present a certificate from its CA.
`linstor-gateway.toml` has no key for a client certificate, so the role passes the [`ssl_init`](../ssl_init/README.md) client certificate and key in `/etc/linstor/ssl` to the daemon as golinstor's `LS_USER_CERTIFICATE` and `LS_USER_KEY` environment variables.
It writes them to `/etc/linstor-gateway/client-cert.env` with mode `0600`, which the `/etc/systemd/system/linstor-gateway.service.d/client-cert.conf` drop-in loads, so `systemctl show` does not show the key.
A new client certificate from `ssl_init` reaches the daemon on a rerun with `gateway_install_force_reconfigure=true`.
The `linstor-gateway` commands that call the controller themselves, such as `check-health` and `upgrade`, do not read the daemon environment and fail under mTLS.

## Dependencies

No formal role dependencies.
On satellite nodes, conditionally includes `linbit.linstor.gateway_satellite`.

## Example playbook

To install LINSTOR Gateway as part of a new LINSTOR cluster deployment, set `cluster_init_linstor_gateway: true` when using the `linbit.linstor.cluster_init` role:

```yaml
- name: Deploy LINSTOR
  hosts: linstor_cluster
  any_errors_fatal: true
  become: true
  tasks:
    - name: Install and initialize LINSTOR with LINSTOR Gateway
      ansible.builtin.import_role:
        name: linbit.linstor.cluster_init
      vars:
        cluster_init_linstor_gateway: true
```

Standalone LINSTOR Gateway install against an existing LINSTOR cluster:

```yaml
- name: Install LINSTOR Gateway
  hosts: linstor_satellites
  any_errors_fatal: true
  become: true
  tasks:
    - name: Install LINSTOR Gateway
      ansible.builtin.import_role:
        name: linbit.linstor.gateway_install
```

To use SCST as the iSCSI target backend, add `gateway_satellite_scst: true`:

```yaml
- name: Install LINSTOR Gateway
  hosts: linstor_satellites
  any_errors_fatal: true
  become: true
  tasks:
    - name: Install LINSTOR Gateway
      ansible.builtin.import_role:
        name: linbit.linstor.gateway_install
      vars:
        gateway_satellite_scst: true
```

## License

MIT

## Author information

[LINBIT](https://linbit.com)
