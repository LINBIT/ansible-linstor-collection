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

> [!TIP]
> For encrypting DRBD&reg; replication traffic between nodes, see [kTLS](https://linbit.com/drbd-user-guide/drbd-guide-9_0-en/#s-tcp_ip-tls).
> For encryption at rest, see [LUKS layers](https://linbit.com/drbd-user-guide/linstor-guide-1_0-en/#s-linstor-encrypted-volumes).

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

The `ssl_init` role keeps the CA key on the control node, in `ssl_init_local_dir`.
When you deploy more than one SSL cluster from one control node, give each cluster its own `ssl_init_local_dir`, as `ssl-mtls.yaml` does.
