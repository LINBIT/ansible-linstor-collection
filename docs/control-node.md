# Control node

By default, the `linbit.linstor` modules run on the Ansible control node and call the LINSTOR&reg; controller service REST API, as the LINSTOR client CLI does when managing external LINSTOR clusters.
When the control node cannot reach that API, delegate the calls to a LINSTOR controller node, so the control node only needs SSH to reach the cluster.

This page covers how the control node reaches the cluster, how one control node manages several clusters, and how to run Ansible from a cluster node when nothing else can.
The [Authentication and encryption](authentication-and-encryption.md) page covers the tokens, certificates and CA themselves.

## Reaching the cluster

Ansible only requires SSH to reach the nodes, so you can run Ansible tasks on your cluster through a bastion host, a `ProxyJump` setting, a VPN, or a cloud jump host.

By default, the `linbit.linstor` modules run on the control node and connect to the LINSTOR controller service REST API on port 3370, or port 3371 with HTTPS:

```yaml
all:
  vars:
    # The LINSTOR modules run on the Ansible control node by default
    linstor_api_delegate: localhost
```

If your Ansible control node cannot reach the LINSTOR controller service on port 3370 or 3371, set `linstor_api_delegate` to a LINSTOR controller node, such as `linstor_controllers[0]` in the examples.
The modules then run on the cluster and make LINSTOR API calls over SSH instead of connecting on port 3370 or 3371.

```yaml
all:
  vars:
    # Run the modules on the first LINSTOR controller node, over SSH
    linstor_api_delegate: "{{ groups['linstor_controllers'][0] }}"
```

When you delegate, the control node does not need `python-linstor`, and it still keeps the LINSTOR client configuration locally, including the bearer token from the `auth_init` role and, if you use the `ssl_init` role, its CA certificate.

The collection defaults `linstor_api_delegate` to `localhost`, because the LINSTOR modules do not require SSH.
The modules work similarly to the LINSTOR client, which can manage a LINSTOR cluster from outside it through the REST API that a LINSTOR controller node serves.

In practice, administrators often cannot reach the LINSTOR controller service ports from outside their clusters because of security policies or limited network access from their Ansible control node.

> [!NOTE]
> For the same reasons, many LINSTOR administrators run the LINSTOR client CLI (`linstor-client` package) in an SSH session on a controller node, not on their own machine.

The example inventories in the [Quick start](../playbooks/examples/README.md) therefore set `linstor_api_delegate` to the first controller, so you can deploy your first LINSTOR cluster without troubleshooting firewalls and security policies.

## Several clusters from one control node

By default, every cluster that one control node deploys shares one LINSTOR client configuration and one CA folder: `~/.config/linstor/linstor-client.conf` and `~/.config/linstor/ssl`.
Each deployment then replaces the previous cluster's controller list, auth token and CA.
To keep the clusters apart, give each one a folder of its own for its inventory and client configuration, as the [Quick start](../playbooks/examples/README.md) inventories do.

```yaml
all:
  vars:
    linstor_client_config_file: "{{ inventory_dir }}/linstor-client.conf"
```

The `ssl_init` role keeps the cluster's CA and certificates in the `ssl` folder beside that file.
The file holds the auth token and, with SSL, the `ssl` folder holds the CA key, so keep both out of version control.
The [Control node configuration](../roles/client_install/README.md#control-node-configuration) section of the `client_install` README describes both settings in detail.

## Running Ansible from a LINSTOR cluster node

If you cannot run Ansible outside of your LINSTOR cluster, such as a Windows workstation without WSL, install `ansible-core` on the first controller node.
Run the playbooks from there, with `ansible_connection: local` for that host and `linstor_api_delegate: localhost`.
While valid, consider this method a last resort when deploying a LINSTOR cluster through Ansible.
