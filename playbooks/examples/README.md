# Quick start

Each file in [`inventories/`](inventories/) describes a complete LINSTOR cluster, and [`deploy_linstor.yml`](deploy_linstor.yml) deploys any of them with `linbit.linstor.cluster_init`.
Copy the playbook and the inventory closest to your servers, edit the inventory, and run the playbook.

| Inventory | Cluster |
|---|---|
| [`three-node-lvm-thin.yaml`](inventories/three-node-lvm-thin.yaml) | Three combined nodes with one disk each in an LVM thin pool, the place to start |
| [`single-network.yaml`](inventories/single-network.yaml) | The same cluster on one network, for a quick demo or a test, with the separate network addresses commented out |
| [`install-only.yaml`](inventories/install-only.yaml) | The packages and the cluster without storage pools, with one controller until you add storage and run the playbook again |
| [`striped-nvme.yaml`](inventories/striped-nvme.yaml) | Three combined nodes with three NVMe disks each, striped in an LVM thin pool |
| [`lvm-raid5.yaml`](inventories/lvm-raid5.yaml) | Three combined nodes with three SATA hard disks each in an LVM thin pool on LVM RAID 5, which tolerates one failed drive per node without rebuilding the storage pool |
| [`raid5-nvme-writecache.yaml`](inventories/raid5-nvme-writecache.yaml) | The LVM RAID 5 cluster with one NVMe disk per node as a write cache in front of the hard disks |
| [`zfs-thin.yaml`](inventories/zfs-thin.yaml) | Three combined nodes with two disks each in a mirrored ZFS pool, with thin LINSTOR volumes |
| [`ssl-mtls.yaml`](inventories/ssl-mtls.yaml) | Three combined nodes with SSL from a private CA and client certificate authentication (mTLS) instead of token authentication |
| [`luks-encrypted.yaml`](inventories/luks-encrypted.yaml) | Three combined nodes with a resource group whose volumes LUKS encrypts, and the LINSTOR master passphrase from Ansible Vault |
| [`proxmox-qdevice.yaml`](inventories/proxmox-qdevice.yaml) | A "2.5-node" Proxmox VE cluster: two combined nodes with storage, and a Proxmox QDevice as the diskless third node for quorum |
| [`diskless-clients.yaml`](inventories/diskless-clients.yaml) | Ten nodes: three combined nodes with storage, and seven satellites without storage that attach LINSTOR volumes as diskless DRBD clients |
| [`ha-nfs.yaml`](inventories/ha-nfs.yaml) | Three combined nodes with an HA NFS export through LINSTOR Gateway and DRBD Reactor |
| [`ha-iscsi.yaml`](inventories/ha-iscsi.yaml) | The same with an HA iSCSI target |
| [`ha-nvmeof.yaml`](inventories/ha-nvmeof.yaml) | The same with an HA NVMe-oF target |

Every example except `single-network.yaml` puts DRBD replication on a dedicated network, separate from LINSTOR management traffic.
LINBIT recommends a dedicated replication network, but LINSTOR does not require one.
[Cluster layout](#cluster-layout) shows which address variables put which traffic on which network.

A combined node is both a LINSTOR controller node and a satellite node.
In every example except `install-only.yaml`, `cluster_init` makes the LINSTOR database highly available on the combined nodes.
The smallest LINSTOR cluster is a "2.5-node" cluster: two nodes with storage, and a third node without storage for quorum, as in [`proxmox-qdevice.yaml`](inventories/proxmox-qdevice.yaml).

## Deploy a cluster

The control node needs `ansible-core` 2.16 or newer and SSH access to every node as root or as a user with sudo.
The nodes need Python 3.

Before the first run, it is recommended to:

- Update every node, for example with `dnf update`, `apt full-upgrade` or `zypper update`, depending on your environment. Reboot after updates to boot into the newest default Linux kernel. This is helpful later when installing DRBD with the [`linbit.drbd.drbd_install`](https://github.com/LINBIT/ansible-drbd-collection/tree/main/roles/drbd_install) role, which builds or installs the DRBD kernel module for the currently running kernel on each node.
- Configure DNS or `/etc/hosts` on every node, so that each node can reach the others by name.
- Configure the networking you need on each host. The LINSTOR roles do not set up network interfaces, but configure LINSTOR to use the available networks.

First, install the collections with the `requirements.yml` from [Installation](../../README.md#installation).

Next, copy `deploy_linstor.yml` and the inventory of the example into a folder for the cluster, and edit the inventory:

- Name each host after its hostname (`uname -n`), because LINSTOR registers the nodes under these names.
- Set `ansible_host` to the IP address of each server, and replace every other example value: the replication addresses and, in the LINSTOR Gateway examples, the service IP, the node names, and the allowed network of the NFS export.
- List only empty disks, by ID from `ls -l /dev/disk/by-id/`, because kernel names such as `/dev/nvme0n1` can change between boots. The `storage_pool` role wipes the listed disks when it creates the pool.

The [`storage_pool`](../../roles/storage_pool/README.md) and [`resource_group`](../../roles/resource_group/README.md) READMEs describe the keys of `linstor_storage_pools` and `linstor_resource_groups`.

Then, set `cluster_init_repo_access` in `deploy_linstor.yml` to where the nodes get LINBIT packages:

- `customer`: the LINBIT Customer Portal, for every supported distribution. The role prompts for the portal user name and password unless `linbit_username` and `linbit_password` are set.
- `public`: the LINBIT PPA on Ubuntu and the LINBIT public repository on Proxmox VE. Every other distribution, including plain Debian, needs `customer` or `none`.
- `none`: your own repositories, for example with packages that you build from the LINBIT source code. The roles skip the repository setup and install the same package names from the repositories that the nodes already have.

Token authentication is on by default with LINSTOR 1.34.0 and later: the [`auth_init`](../../roles/auth_init/README.md) role requires a token for the LINSTOR REST API and turns on HTTPS with a self-signed certificate.
To authenticate REST API clients with certificates (mTLS) instead, set `linstor_ssl: true` and `linstor_ssl_mtls: true`, as `ssl-mtls.yaml` does, and `auth_init` leaves token authentication off.
The [Authentication and encryption](../../docs/authentication-and-encryption.md) page lists every supported combination.
The [`cluster_init`](../../roles/cluster_init/README.md) README lists the other variables.

Finally, run the playbook from that folder, for example for the LVM thin cluster:

```bash
ansible-playbook -i three-node-lvm-thin.yaml deploy_linstor.yml
```

Every inventory sets `linstor_api_delegate` to the first controller, so the control node does not need `python-linstor` and reaches the cluster over SSH alone, as [Reaching the cluster](../../docs/control-node.md#reaching-the-cluster) explains.
Every inventory also sets `linstor_client_config_file` to a `linstor` folder beside the inventory, so each cluster keeps its own LINSTOR client configuration and auth token on the control node.
Without that path, every cluster deployed from one control node shares `~/.config/linstor/linstor-client.conf`, and each deployment replaces it.
The folder holds the auth token, so keep it out of version control.
The [Control node configuration](../../roles/client_install/README.md#control-node-configuration) section of the `client_install` README describes both settings.

> [!TIP]
> The playbook runs on `hosts: linstor_cluster`, a group that every example inventory defines.
> `hosts: all` works the same when the inventory holds only the LINSTOR cluster.

## Check the cluster

Run these commands as root on a controller node:

```bash
linstor node list
linstor storage-pool list
linstor resource-group list
linstor resource list --resources linstor_db
drbd-reactorctl status linstor_db
```

The node list shows the nodes as `Online`, and the storage pool list shows the pool on each node that has storage.
The `linstor_db` resource holds the HA database, and `drbd-reactorctl status linstor_db` shows on each node whether DRBD Reactor runs the controller there.
For the LINSTOR Gateway clusters, `linstor-gateway nfs list`, `linstor-gateway iscsi list`, or `linstor-gateway nvme list` also shows the export or target and the node that serves it.

## Next step

The cluster now has its storage pools and a resource group, but no volumes.

To create a first 10 GiB volume from the resource group, run this command on a controller node:

```bash
linstor resource-group spawn-resources rg-2-replica res-data 10G
```

Replace `rg-2-replica` with the resource group of your inventory.
To manage resources from Ansible instead, refer to [Using LINSTOR modules](../../README.md#using-linstor-modules).

## Cluster layout

The address variables of each host decide which network carries what:

| Variables set | Ansible connects to | LINSTOR management | DRBD replication |
|---|---|---|---|
| `ansible_host` | `ansible_host` | `ansible_host` | `ansible_host` |
| `ansible_host`, `linstor_ip` | `ansible_host` | `linstor_ip` | `linstor_ip` |
| `ansible_host`, `replication_ip` | `ansible_host` | `replication_ip` | `replication_ip` |
| `ansible_host`, `linstor_ip`, `replication_ip`, as in most examples | `ansible_host` | `linstor_ip` | `replication_ip`, through a second LINSTOR interface that the `PrefNic` node property selects |

A cluster on one network, with only `ansible_host` as in `single-network.yaml`, works for a quick demo or a test.
Keep DRBD replication on its own network for anything else.

> [!TIP]
> DRBD works like network RAID 1: it keeps a copy of every volume on one or more other nodes.
> A cluster with striped storage pools works like RAID 0+1 across nodes, and one with RAID 5 pools like RAID 5+1, with one leg of the mirror on each node that holds a replica.
> When a local drive fails, DRBD detaches the affected volumes from their backing storage and serves their I/O over the network from a node with a full replica.
> Replacing the drive then means rebuilding that node's storage pool and resynchronizing its data from the other nodes.
> Local RAID tolerates a failed drive without that rebuild, at the cost of usable capacity, whether it is LVM RAID, Linux software RAID (`mdadm`), a hardware RAID controller, or a ZFS mirror or RAIDZ.
> Whatever the layout, spread a storage pool's data evenly across its devices.
> With several disks and neither `raid` nor `lv_create_options`, the `storage_pool` role stripes the thin pool across them, as in `striped-nvme.yaml`.

A cluster with one controller also works, but LINBIT does not recommend it.
While that controller is down, DRBD keeps replicating, but you cannot create, change, or delete LINSTOR resources.
To convert such a cluster later, add combined nodes to `linstor_controllers`, keep the original controller listed first, and run the playbook again.
The [`ha_database`](../../roles/ha_database/README.md#converting-a-running-cluster) README describes the conversion.
