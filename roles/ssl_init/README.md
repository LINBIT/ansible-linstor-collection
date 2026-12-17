# ssl_init

Configure SSL/TLS for LINSTOR REST API and satellite connections.

> [!IMPORTANT]
> Most clusters do not need this role.
> Use token authentication instead, which the [`auth_init`](../auth_init/README.md) role sets up and `cluster_init` turns on by default.
> LINSTOR 1.34.0 and later enable it with a single command, which requires a token for every REST API request and turns on HTTPS with a self-signed certificate.
> This role stays supported for what token authentication does not cover: certificates from a private CA that strict TLS clients verify, and SSL between the controller and the satellites.
> With this role, REST API clients authenticate with a token or with a client certificate (mTLS).
> Through `cluster_init`, `linstor_ssl: true` keeps token authentication, and `linstor_ssl_mtls: true` as well replaces it with mTLS, so `auth_init` leaves token authentication off.
> With [externally-provided certificates](#using-externally-provided-certificates), which mTLS does not support, keep token authentication.
> The [Authentication and encryption](../../docs/authentication-and-encryption.md) page compares every supported combination.

This role automates the full certificate lifecycle and LINSTOR configuration for two independently toggleable features:
REST API HTTPS (controller serves HTTPS on port 3371) and satellite SSL (controller-to-satellite mutual TLS on port 3367).
An optional third feature, REST API mTLS, adds client certificate authentication on top of HTTPS.
REST API mTLS is off by default, and `linstor_ssl_mtls: true` in the inventory turns it on.

On clusters running LINSTOR 1.34.0 or later, token authentication from the `auth_init` role is the default way to secure REST API access.
REST API mTLS is the alternative for clusters that use this role.

The role generates a private CA, signs per-node certificates with Subject Alternative Names (SANs), converts them to Java keystores for LINSTOR's Java components, and installs the CA certificate into the operating system trust store.
This CA-based approach ensures that all clients (Java, Python, Go, Perl) trust the LINSTOR certificates without manual trust store configuration.
After the role completes, `linstor-client.conf` is updated with the `linstor+ssl://` scheme so that subsequent module calls (for example `cluster_membership`) connect over HTTPS.

## Requirements

The following inventory groups must be defined:

- `linstor_controllers`: nodes running the LINSTOR controller
- `linstor_satellites`: nodes running the LINSTOR satellite

`openssl` must be available on the Ansible control node (for CA and certificate generation) and on all cluster nodes (for PKCS12 keystore conversion).

Java `keytool` must be available on all cluster nodes (installed by the `linstor-controller` and `linstor-satellite` packages) for JKS keystore conversion.

## Role variables

| Variable | Default | Description |
|---|---|---|
| `ssl_init_https` | `true` | Enable HTTPS on the LINSTOR REST API (port 3371) |
| `ssl_init_satellite` | `true` | Enable SSL for controller-to-satellite communication (port 3367) |
| `ssl_init_https_mtls` | `{{ linstor_ssl_mtls \| default(false) }}` | Enable client certificate authentication for the REST API (requires `ssl_init_https` and `ssl_init_generate_certs`) |
| `ssl_init_force_reconfigure` | `false` | Run the SSL setup also on nodes the role finds already configured, for example to restore a configuration file changed by hand; reuses what is in place, so only missing parts change |
| `ssl_init_generate_certs` | `true` | Generate a private CA and sign per-node certificates |
| `ssl_init_ca_name` | `LINSTOR CA` | Common name for the private CA certificate |
| `ssl_init_ca_validity_days` | `3650` | Validity period in days for the CA certificate |
| `ssl_init_cert_validity_days` | `3650` | Validity period in days for node and client certificates |
| `ssl_init_key_algorithm` | `EC` | Key algorithm: `EC` (ECDSA) or `RSA` |
| `ssl_init_ca_curve` | `secp384r1` | Elliptic curve for the CA key (EC only), also selects the RFC 5480 signature digest (SHA-384 for `secp384r1`) |
| `ssl_init_node_curve` | `prime256v1` | Elliptic curve for node and client keys (EC only) |
| `ssl_init_rsa_key_size` | `4096` | Key size in bits for RSA keys (RSA only) |
| `ssl_init_cert_ou` | `{{ inventory_hostname }}` | Organizational unit for the certificate DN |
| `ssl_init_cert_o` | `""` | Organization for the certificate DN |
| `ssl_init_cert_c` | `""` | Country code for the certificate DN |
| `ssl_init_dir` | `/etc/linstor/ssl` | Directory for SSL keystores and certificates on cluster nodes |
| `ssl_init_local_dir` | `ssl` folder beside `linstor_client_config_file` (`~/.config/linstor/ssl`) | Directory on the Ansible control node for the CA key, CA cert, and signed per-node certs; persists across runs so new nodes can be signed without touching the cluster; follows the per-cluster `linstor_client_config_file`, so each cluster keeps its own CA |
| `ssl_init_keystore_password` | `linstor` | Password for Java keystores (use Ansible Vault for production) |
| `ssl_init_truststore_password` | `linstor` | Password for Java truststores (use Ansible Vault for production) |
| `ssl_init_key_password` | `linstor` | Password for private keys in TOML configuration (use Ansible Vault for production) |
| `ssl_init_save_ca_control_node` | `true` | Keep the CA key in `ssl_init_local_dir` on the Ansible control node after the run |
| `ssl_init_save_ca_controllers` | `false` | Keep the CA key and CA certificate in `/root/.config/linstor/ca` on every controller, readable by root only |
| `ssl_init_no_log` | `true` | Hide the keystore and truststore passwords on the `openssl` and `keytool` command lines in task output; disable only for debugging, since it also hides their error output |
| `ssl_init_https_port` | `3371` | HTTPS port for the LINSTOR REST API |
| `ssl_init_satellite_port` | `3367` | SSL port for satellite communication |
| `ssl_init_satellite_protocol` | `TLSv1.3` | TLS protocol version for satellite SSL |
| `linstor_ha_vip` | `""` | Virtual IP of the HA controller, added to the certificate of every controller |
| `linstor_api_delegate` | `localhost` | Delegation target for LINSTOR API tasks; override to a cluster node (for example `{{ groups['linstor_controllers'][0] }}`) when the Ansible control node cannot directly reach the LINSTOR controller API endpoint; OpenSSL and keytool tasks always run on the control node regardless |

Firewall ports 3370-3371 (controller) and 3366-3367 (satellite) are managed by the `controller_install` and `satellite_install` roles respectively.

### Certificate files

When `ssl_init_generate_certs` is true, the role creates the following files on the Ansible control node at `ssl_init_local_dir`:

| File | Purpose |
|---|---|
| `ca.key` | CA private key, kept where `ssl_init_save_ca_control_node` and `ssl_init_save_ca_controllers` say |
| `ca.crt` | CA certificate |
| `<hostname>/node.key` | Per-node private key |
| `<hostname>/node.crt` | CA-signed per-node certificate with SANs |

The following files are pushed to each cluster node at `ssl_init_dir`:

| File | Purpose |
|---|---|
| `ca.crt` | CA certificate |
| `node.key` | Node private key |
| `node.crt` | CA-signed node certificate with SANs |
| `keystore.jks` | Java keystore containing node key and certificate |
| `certificates.jks` | Java truststore containing the CA certificate |
| `client.pem`, `client.key` | Client certificate and key, with mTLS |
| `truststore_client.jks` | Java truststore containing the CA certificate, on controllers with mTLS, so the controller accepts every client certificate the CA signed; a replaced client certificate stays valid until the CA changes |

After completing the SSL configuration, the `linstor-client.conf` on the control node, set by `linstor_client_config_file` from `client_install` (default `~/.config/linstor/linstor-client.conf`), is written with the `linstor+ssl://` controller address and `cafile` pointing to `ssl_init_local_dir/ca.crt`.

The CA certificate is also installed into the operating system trust store:

- Debian/Ubuntu: `/usr/local/share/ca-certificates/linstor-ca.crt`
- Red Hat: `/etc/pki/ca-trust/source/anchors/linstor-ca.crt`
- SUSE: `/etc/pki/trust/anchors/linstor-ca.crt`

### Using externally-provided certificates

Set `ssl_init_generate_certs: false` to use certificates from an external CA instead of the built-in private CA.
Place PEM certificate files on each node before running the role.
It handles JKS keystore conversion, truststore creation, OS trust store installation, and LINSTOR configuration.

#### Required files

Place the following files in `ssl_init_dir` (`/etc/linstor/ssl` by default) on each node:

| File | Purpose |
|---|---|
| `ca.crt` | CA certificate, or full chain (root and intermediates concatenated) |
| `node.crt` | CA-signed node certificate with SANs |
| `node.key` | Node private key |

The role asserts that all three files exist before proceeding.
The role builds the keystores from these files once and leaves them in place on later runs.
To replace the certificates of a node, place the new files, remove `keystore.jks` and `certificates.jks` from `ssl_init_dir` on that node, and run the role again.

#### Subject alternative names (SANs)

Request certificates from your CA with the following SANs per node:

- `DNS:<inventory_hostname>` (the LINSTOR node name)
- `DNS:<inventory_hostname_short>` (when the inventory entry is an FQDN)
- `IP:<replication_ip>` (the node's replication network address)
- `IP:127.0.0.1`

Controller certificates need additional SANs:

- `IP:<replication_ip>` for every controller node (so any controller certificate is valid behind a VIP)
- `IP:<linstor_ha_vip>` if using HA database with a virtual IP

These match the SANs that the built-in certificate generation creates automatically.
For complete certificate generation instructions, refer to the SSL/TLS section in the LINSTOR User's Guide.

mTLS client certificate authentication (`linstor_ssl_mtls`) is not supported with external certificates because client certificate signing requires the CA private key.

#### Example playbook

```yaml
- name: Deploy LINSTOR with external certificates
  hosts: linstor_cluster
  any_errors_fatal: true
  become: true
  tasks:
    - name: Install and initialize LINSTOR
      ansible.builtin.import_role:
        name: linbit.linstor.cluster_init
      vars:
        linstor_ssl: true
        ssl_init_generate_certs: false
        ssl_init_keystore_password: "{{ vault_ssl_keystore_password }}"
        ssl_init_truststore_password: "{{ vault_ssl_truststore_password }}"
        ssl_init_key_password: "{{ vault_ssl_key_password }}"
```

## Dependencies

None.

This role should run after `controller_install` and `satellite_install` (services must be installed).
The role updates node network interfaces to SSL automatically, so it can run before or after `cluster_membership`.

When used through `cluster_init`, ordering is handled automatically.

## Example playbook

Enable SSL through `cluster_init` (encrypts both REST API and satellite connections):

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
        linstor_ssl: true
```

Use the role standalone (after controller and satellite are installed).
Set `linstor_ssl: true` in the inventory first, and `linstor_ssl_mtls: true` for mTLS, so that later runs of `client_install` and `auth_init` keep the `linstor+ssl://` client configuration:

```yaml
- name: Configure LINSTOR SSL
  hosts: linstor_cluster
  any_errors_fatal: true
  become: true
  tasks:
    - name: Configure SSL/TLS
      ansible.builtin.import_role:
        name: linbit.linstor.ssl_init
```

### Converting an existing cluster to SSL

Run the role against an existing non-SSL cluster to enable SSL.
Set `linstor_ssl: true` in the inventory before the run, as for a standalone run, so later playbook runs keep the SSL client configuration.
It generates certificates, configures TOML files, updates node network interfaces to SSL, and restarts services.
Use `--limit` for staged rollouts: the role detects which nodes still need SSL and only processes those.

### Adding mTLS to a cluster that runs SSL

This applies to a cluster without token authentication, such as one deployed with `cluster_init_token_auth: false`.
Token authentication and mTLS are alternative ways to authenticate REST API clients, and the role does not turn token authentication off on a running cluster.
On a cluster that uses token authentication, the role stops before any change.
A cluster that already runs mTLS keeps it.

Set `linstor_ssl_mtls: true` in the inventory and run the role again.
The role finds the nodes without the client certificate and the controllers without the client truststore of the CA, and runs the SSL setup on them.
It reuses the CA, node certificates, keystores and settings, creates the client certificate, and restarts the controller once to load the client truststore.
The satellites keep running, because nothing they use changes.

LINSTOR Gateway reads the client certificate when `gateway_install` configures it, so rerun `gateway_install` with `gateway_install_force_reconfigure=true` after the conversion.

A control node without the per-node certificates or the client certificate in `ssl_init_local_dir`, such as one that took over the cluster, copies them from the nodes instead of signing new ones.
It keeps a copied certificate only when the cluster CA signed it, and signs a new one otherwise.
Such a control node still needs the CA key, which it gets back from a controller only with `ssl_init_save_ca_controllers: true`, as [Where the CA key is kept](#where-the-ca-key-is-kept) describes.

### Where the CA key is kept

The role signs every certificate on the Ansible control node, and two variables set where the CA key stays after the run:

| `ssl_init_save_ca_control_node` | `ssl_init_save_ca_controllers` | CA key after the run |
|---|---|---|
| `true` | `false` | In `ssl_init_local_dir` on the control node only, the default |
| `true` | `true` | On the control node, and in `/root/.config/linstor/ca` on every controller |
| `false` | `true` | On the controllers only |
| `false` | `false` | Nowhere, so the role stops before it creates or signs anything |

The controllers keep `ca.key` and `ca.crt` with mode `0600` in a directory with mode `0700`, both owned by root.
The CA certificate, and the client certificate and key with mTLS, always stay in `ssl_init_local_dir`, because the `linstor-client.conf` on the control node names them.

With `ssl_init_save_ca_control_node: false`, a run that has to sign a certificate copies the key from a controller to the control node, signs, and removes the key from the control node again, also when the run fails.
The role removes the key from the control node only when a controller holds the same key.

With `ssl_init_save_ca_controllers: false`, the role removes `/root/.config/linstor/ca` from the controllers, and only while the control node holds the key.

A control node that lacks the key, such as a new or reinstalled one, gets it back from a controller that holds a copy, whatever the two variables say.
Without a copy on any controller, a control node with the CA certificate but without its key cannot sign certificates, so the role stops with instructions instead of generating a key that does not match the certificate.

### Adding a new node

When adding a node to an existing CA-secured cluster, run the role again.
The role signs a new certificate for the new node without touching any running cluster node or affecting existing nodes.
It takes the CA key from `ssl_init_local_dir` on the control node, or else from a controller that holds a copy, as [Where the CA key is kept](#where-the-ca-key-is-kept) describes.
A control node that manages more than one cluster needs a separate `linstor_client_config_file` for each cluster, which also gives each cluster its own `ssl_init_local_dir`, so the clusters do not share or overwrite each other's CA.

## License

MIT

## Author information

[LINBIT](https://linbit.com)
