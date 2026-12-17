# Authentication and encryption

LINSTOR&reg; 1.34.0 introduced [token authentication](https://linbit.com/drbd-user-guide/linstor-guide-1_0-en/#s-linstor-token-authentication) for the LINSTOR REST API.
The `linbit.linstor` collection uses it as the default, secure way to initialize a new LINSTOR cluster: every REST API request needs a token, and the REST API serves HTTPS.
SSL and client certificate authentication (mTLS) from the `ssl_init` role remain available for clusters that need them.

The collection supports the following combinations of REST API authentication and SSL.
Set the variables in the inventory, so that every play against the cluster reads them.

| Deployment | Inventory variables | REST API | Controller to satellites | Use case |
|---|---|---|---|---|
| [Token authentication](#token-authentication), the default | none | HTTPS with a self-signed certificate, token required | not encrypted, port 3366 | most clusters |
| [SSL with token authentication](#ssl-with-token-authentication) | `linstor_ssl: true` | HTTPS from a private CA, token required | SSL, port 3367 | encrypted satellite traffic, or certificates that strict TLS clients verify |
| [SSL with mTLS](#ssl-with-mtls) | `linstor_ssl: true`, `linstor_ssl_mtls: true` | HTTPS from a private CA, client certificate required | SSL, port 3367 | sites that require client certificates instead of tokens |
| SSL without authentication, discouraged | `linstor_ssl: true`, `cluster_init_token_auth: false` | HTTPS from a private CA, **no authentication** | SSL, port 3367 | a common deployment before LINSTOR 1.34.0 |
| No SSL or authentication | `cluster_init_token_auth: false` | HTTP, **no authentication** | not encrypted, port 3366 | short-lived test clusters, and LINSTOR older than 1.34.0, which has no token authentication |

> [!NOTE]
> Before the Ansible collection was public (with `ssl_init`), administrators interested in using SSL and mTLS needed to enable and configure these options manually.
> As a result, few clusters used SSL or mTLS, and many clusters deployed before LINSTOR 1.34.0 run without SSL or authentication options.
> The `auth_init` and `ssl_init` roles can be used standalone to convert existing clusters to SSL and authentication.

Token authentication together with mTLS is not a supported combination: with `linstor_ssl` and `linstor_ssl_mtls` both true, the `auth_init` role does not turn on token authentication.
On a running cluster that already uses token authentication, the `ssl_init` role stops before it turns on mTLS.

Replication traffic and the data on the backing disks need encryption of their own, which the [last two sections](#encrypting-data-at-rest-with-luks) describe.

## Token authentication

LINSTOR 1.34.0 and later require a token for every REST API request once token authentication is on, and serve the REST API over HTTPS with a self-signed certificate.
The `cluster_init` role turns it on by default through the [`auth_init`](../roles/auth_init/README.md) role.
The controller to satellite connection stays unencrypted.

## SSL with token authentication

With `linstor_ssl: true`, the `cluster_init` role runs the [`ssl_init`](../roles/ssl_init/README.md) role, which creates a private CA, signs a certificate for every node, and moves the satellite connections to SSL on port 3367.
The `auth_init` role then adds token authentication and keeps the `ssl_init` certificate.
This is the only combination that works with [certificates from your own CA](../roles/ssl_init/README.md#using-externally-provided-certificates).

## SSL with mTLS

With `linstor_ssl_mtls: true` as well, the controller accepts REST API requests only from clients with a certificate that the cluster CA signed, and the `auth_init` role leaves token authentication off.
The `ssl_init` role signs a client certificate and adds it to the LINSTOR client configuration on the nodes and the control node.
The [`ssl-mtls.yaml`](../playbooks/examples/inventories/ssl-mtls.yaml) example cluster uses this combination.

The `ssl_init` role keeps the CA key on the control node, in `ssl_init_local_dir`, and with `ssl_init_save_ca_controllers: true` also on every controller.
The [`ssl_init` README](../roles/ssl_init/README.md#where-the-ca-key-is-kept) describes both places.
The CA folder follows `linstor_client_config_file`, so a separate client configuration for each cluster, as [Several clusters from one control node](control-node.md#several-clusters-from-one-control-node) describes, also keeps each cluster's CA apart.

## Encrypting data at rest with LUKS

To encrypt every replica on its node, put the LUKS layer between DRBD&reg; and the storage in a resource group's layer list, and set a LINSTOR master passphrase:

```yaml
linstor_master_passphrase: "{{ vault_linstor_master_passphrase }}"
linstor_resource_groups:
  - name: rg-2-replica-luks
    storage_pool: sp-lvm-thin
    place_count: 2
    layer_list: [DRBD, LUKS, STORAGE]
```

The [`controller_install`](../roles/controller_install/README.md) role writes the passphrase to every controller.
The controller creates the master passphrase on a new cluster and unlocks it on every start, so resources from the group come up after a restart or an HA failover without anyone entering the passphrase.
Keep the passphrase in Ansible Vault.
The [`luks-encrypted.yaml`](../playbooks/examples/inventories/luks-encrypted.yaml) example cluster uses this setup, and the LINSTOR User Guide covers [encrypted volumes](https://linbit.com/drbd-user-guide/linstor-guide-1_0-en/#s-linstor-encrypted-volumes) in detail.

## Encrypting DRBD replication traffic with TLS

DRBD 9.2.6 and later can encrypt all DRBD network traffic with TLS in the kernel (kTLS).
DRBD passes the handshake of each connection to `tlshd`, from the `ktls-utils` package, which authenticates the peers with certificates.
The [`linbit.drbd.ktls_init`](https://github.com/LINBIT/ansible-drbd-collection/tree/main/roles/ktls_init) role prepares the nodes: it loads the `tls` kernel module, installs `ktls-utils`, creates the node certificates from a CA of its own or copies yours, and configures and starts `tlshd`.

> [!WARNING]
> TLS encrypts all DRBD network traffic, including replication writes, resyncs and the reads and writes of diskless clients.
> This costs CPU time, lowers throughput and reduces IOPS.
> Enable it only when necessary.
> Toggling TLS on an existing resource currently requires a manual reconnect of all its connections: run `drbdadm disconnect <resource>` on every node that holds the resource, then `linstor node reconnect` for those nodes.

> [!IMPORTANT]
> Set `tls` on a resource group for all of its resources, or on a resource definition for one resource.
> Never set it on the resource of a single node with `linstor resource set-property`: only that node writes `tls yes` to its DRBD configuration, and its connections to the other nodes fail.

DRBD cannot combine TLS with [TCP load balancing](https://linbit.com/drbd-user-guide/drbd-guide-9_0-en/#s-tcp_ip-tls) on the same resource.

### Turning TLS on from the inventory

Set `tls: "yes"` in the `net` DRBD options of a `linstor_resource_groups` entry:

```yaml
linstor_resource_groups:
  - name: rg-2-replica-tls
    storage_pool: sp-lvm-thin
    place_count: 2
    drbd_options:
      net:
        tls: "yes"
```

The `resource_group` role, and so `cluster_init`, runs `ktls_init` on each satellite in the play before it creates the resource groups.
LINSTOR stores the option as the `DrbdOptions/Net/tls` property of the resource group.

### Turning TLS on in an existing cluster

1. Run `linbit.drbd.ktls_init` on every satellite, diskless satellites included.
1. Turn TLS on for a resource group:

   ```bash
   linstor resource-group drbd-options --tls yes rg-2-replica-tls
   ```

The [`resource_group` README](../roles/resource_group/README.md#drbd-replication-with-tls) has a play for the first step and the module form of the second.

### Checking the connections

Spawn a resource from the group, and check on a node that holds it that its connections use TLS:

```bash
drbdsetup show <resource> | grep tls
ss -tie | grep tcp-ulp-tls
```

`drbdsetup show` lists `tls yes` on every connection, and `ss` shows the TLS version and cipher on the replication addresses.
With `ktls_init_debug: true`, the `tlshd` log names each successful handshake (`journalctl -u tlshd`).
