# Study notes: Cloud Native Applications on Kubernetes

These are study notes for the labs at https://k8s.cs.ut.ee/, written from the solution in this repo. Each lab section explains the concepts, what was built and why, the commands to remember, and the problems we ran into. Each one ends with questions to check yourself.

- [How the repo fits together](#how-the-repo-fits-together)
- [Lab 1: VM, Consul, scoring, cron](#lab-1-vm-consul-scoring-cron)
- [Lab 2: Containers](#lab-2-containers)
- [Lab 3: Building a Kubernetes cluster](#lab-3-building-a-kubernetes-cluster)
- [Lab 4: Workloads](#lab-4-workloads)
- [Lab 5: Networking](#lab-5-networking)

---

## How the repo fits together

```
laptop (Ansible + kubectl)
  ├── ansible-playbook playbooks/labN.yml ──SSH──> VMs (kast, kast-worker-a, kast-worker-b)
  └── kubectl apply -f k8s/labN/...      ──6443──> Kubernetes API on kast
```

- **Ansible** configures machines: packages, users, files, services, and the cluster bootstrap (kubeadm, Cilium).
- **kubectl** manages what runs *inside* Kubernetes: the YAML manifests in `k8s/`.
- **apps/** holds the application code: the price fetcher and the history server.
- **Secrets** live in `inventory/group_vars/all/vault.yml`, which is encrypted with Ansible Vault. View it with `ansible-vault view inventory/group_vars/all/vault.yml`.

### Ansible concepts used everywhere

| Concept | What it is | Where |
|---|---|---|
| Inventory | The list of hosts and their groups | `inventory/hosts.yml` |
| group_vars | Variables that apply to a group (`all` = every host) | `inventory/group_vars/all/vars.yml` |
| Role | A reusable bundle of tasks, handlers and templates | `roles/<name>/` |
| Task | One step, which calls one module (`dnf`, `copy`, `template`, ...) | `roles/*/tasks/main.yml` |
| Handler | A task that runs only when another task reports a change, once, at the end (or at `meta: flush_handlers`) | `roles/*/handlers/main.yml` |
| Template | A Jinja2 file filled in with variables | `roles/*/templates/*.j2` |
| Idempotency | Running a playbook twice changes nothing the second time | every role |
| Vault | Encrypted variable files | `vault.yml` |

```bash
ansible-playbook playbooks/labN.yml --check --diff   # dry run: show what would change
ansible-playbook playbooks/labN.yml --diff           # apply and show file changes
ansible-playbook playbooks/labN.yml --limit kast     # only one host
ansible-lint playbooks/                              # style and correctness checks
```

For `command` and `shell` tasks, Ansible can't know whether something changed. Idempotency comes from checking first, using `creates:`, `when:` or a registered result, and from setting `changed_when:` honestly.

---

## Lab 1: VM, Consul, scoring, cron

Lab page: https://k8s.cs.ut.ee/lab1/

### What the lab is about
You get a cloud VM and make it ready for automatic grading:
- the scoring server must find the VM (through **Consul**)
- the scoring server must log in to it (through the **scoring user**)
- the VM must say who it belongs to (in **/etc/identity**)

You also write the first version of the course's use case, an **electricity price fetcher** that runs on a schedule.

### Concepts

**Cloud VM basics (ETAIS / OpenStack)**
- *Floating IP:* the address you reach the VM on (`172.17.90.253`). Inside the VM the network card has a private address (`192.168.42.15`). OpenStack translates between the two (NAT).
- *Security group:* the cloud firewall in front of the VM. A port must be opened here, or traffic never reaches the VM.
- *SSH keys:* the public key goes on the VM, the private key stays on your laptop. There's no password login.
- *Metadata service* (`http://169.254.169.254/latest/meta-data/...`): a special address where the VM can ask the cloud about itself, for example its public IP or hostname.

**Consul.** Consul is a service-discovery tool. Agents "gossip" with each other over **port 8301** (TCP and UDP). The course runs a Consul server (`nagios.openstacklocal`), and your VM runs a **client** that joins it. That's how the scoring system learns your VM exists. Key settings in `/etc/consul/config.json`:
- `retry_join`: which server to join
- `encrypt`: the shared gossip key. With a wrong key, the cluster ignores you.
- `server: false`: this agent is a client

The systemd unit passes `-advertise <public IP>`. The VM only sees its private IP, so without this flag Consul would tell others to contact an address they can't reach.

**systemd.** A unit file (`/etc/systemd/system/consul.service`) describes how to run a service. After changing one, run `systemctl daemon-reload`. `systemctl enable --now X` starts the service and makes it start on boot.

**sudoers.** `/etc/sudoers.d/scoring` contains `scoring ALL=(ALL) NOPASSWD: ALL`, which gives the scoring user root rights without a password. A syntax error in sudoers can break `sudo` for everyone, so the file is checked with `visudo -cf` before it's put in place (`validate:` in Ansible).

**cron.** The fields are `minute hour day-of-month month day-of-week`. `0 12 * * *` means every day at 12:00 in the machine's timezone, here UTC. That's 14:00 in Estonian winter time and 15:00 in summer time.

### What we built

| Role | Does |
|---|---|
| `common` | Sets the timezone to UTC and sets the root password (from a hash in the vault) |
| `consul` | Downloads the Consul binary and checks its checksum, creates the `consul` user and folders, writes the config and unit file, starts the service |
| `scoring` | Creates the `scoring` user, its `authorized_keys` (the scoring server's key) and a sudoers file |
| `identity` | Writes `/etc/identity` in the exact format the scoring scripts read |
| `prices` | Installs `fetch_prices.py` and a cron job |

`/etc/identity` must look exactly like this:
```
VM name: kast
Matrix number: <student number>
```

**The price fetcher (`apps/prices/fetch_prices.py`)**
- It asks Elering for **tomorrow's** prices. "Tomorrow" is an Estonian calendar day: midnight to midnight in Europe/Tallinn, converted to UTC for the API.
- It writes `/tmp/prices.csv` atomically: first to a temporary file, then renamed. A crash never leaves a half-written file.
- It uses only the Python standard library.

### Commands to remember
```bash
ssh -i ~/.ssh/id_ed25519 centos@172.17.90.253
/usr/local/bin/consul members              # should list nagios.openstacklocal
systemctl status consul; journalctl -u consul -n 50
sudo -l -U scoring                         # what the scoring user may run
crontab -l -u centos                       # the cron job
journalctl -t fetch_prices                 # output of the cron job
```

### Problems we hit
- **The Consul 2.1.1 client logs `can't find method Operator.FeatureGateGet`.** The server runs an older version (1.16.1). It's harmless.
- **`ansible-vault` wasn't on PATH.** It was in the Ansible virtualenv but not linked into `~/.local/bin`.

### Check yourself
1. Why does Consul need `-advertise` on this VM?
2. What happens if port 8301 is closed in the security group?
3. Why use `validate: visudo -cf %s` when writing sudoers?
4. Is `0 12 * * *` noon in Tallinn? When is it, and why?

---

## Lab 2: Containers

Lab page: https://k8s.cs.ut.ee/lab2/

### What the lab is about
You run containers without Docker, using the same pieces Kubernetes uses underneath. You build your own image, store it in your own registry, and run the price fetcher as a container that has its own cron inside.

### Concepts

**Image vs container.** An *image* is a read-only template, made of layers plus metadata (the command to run, ports, environment). A *container* is a running instance of an image with its own filesystem, process tree and network.

**The container tool chain**

| Tool | Role |
|---|---|
| **containerd** | The container *runtime daemon*: pulls images, starts and stops containers. Kubernetes talks to it too. |
| `ctr` | containerd's low-level debug CLI |
| **nerdctl** | A Docker-compatible CLI for containerd (`nerdctl run`, `ps`, `logs`, `exec`) |
| **buildah** | Builds images from a Dockerfile. It has its **own image store**, separate from containerd's. |
| **CNI plugins** | Small programs (`bridge`, `portmap`, ...) in `/opt/cni/bin` that give containers network interfaces |

Because buildah and containerd keep separate image stores, an image built with buildah doesn't show up in `nerdctl images`. You move it with a registry (push, then pull) or with a tar file (`buildah push ... docker-archive:x.tar`, then `nerdctl load`).

**Container networking.** nerdctl creates a Linux bridge `nerdctl0` with the subnet `10.4.0.0/24`. Each container gets an IP there. `-p 8001:80` (port publishing) adds iptables NAT rules so the host's port 8001 forwards to the container's port 80. `-p 127.0.0.1:5000:5000` publishes only on localhost, so nothing outside the VM can reach it.

**Dockerfile basics**
```dockerfile
ARG BASE_IMAGE=...      # build-time variable
FROM ${BASE_IMAGE}      # base image
RUN apk add ...         # run a command at build time, creating a layer
COPY src dest           # add files from the build context
ENTRYPOINT [...]        # always-run program
CMD [...]               # default arguments (or default command)
VOLUME /path            # marks a directory meant to be mounted
```
`ENTRYPOINT` plus `CMD`: our `entrypoint.sh` does one fetch at startup, then runs `exec "$@"`, which replaces itself with the CMD (`crond -f`). That way crond becomes the main process.

**Registry.** A registry stores images, addressed as `host/name:tag`. We ran `registry:2` as a container. Tools use HTTPS by default, but `localhost` is allowed over plain HTTP. That's why we published the registry on `127.0.0.1:5000` and skipped the lab's insecure-registry setup.

**Mirror.** `registry.hpc.ut.ee/mirror/...` is the university's proxy cache for Docker Hub. It avoids Docker Hub's pull rate limits. `docker.io/library/alpine` becomes `registry.hpc.ut.ee/mirror/library/alpine`.

**Volumes / bind mounts.** `-v /mnt/price-data:/tmp/price-data` makes a host folder visible inside the container. Data written there outlives the container.

### What we built

| Role | Does |
|---|---|
| `containerd` | Adds the Docker CE repo; installs containerd.io, iptables, buildah and jq; installs nerdctl and the CNI plugins |
| `registry` | Runs the `registry` container on `127.0.0.1:5000` with `--restart=always` |
| `price_fetcher` | Copies `apps/prices/` to the VM, builds `price-fetcher-service:latest`, pushes it to the local registry, pulls it into containerd, and runs the `price-fetcher` container with `/mnt/price-data` mounted |

The build, push, pull and recreate steps are **handlers**, so they run only when the app files changed.

### Commands to remember
```bash
sudo nerdctl ps -a                         # containers
sudo nerdctl logs price-fetcher            # container output
sudo nerdctl exec -it price-fetcher sh     # shell inside
sudo nerdctl inspect registry | jq '.[0].NetworkSettings'
sudo buildah images                        # buildah's image store
curl -s localhost:5000/v2/_catalog         # what's in the registry
head -2 /mnt/price-data/prices.csv
```

### Problems we hit
- **The CSV is ISO-8859-1 encoded, as Elering sends it**, so `ä` in the header looks garbled in a UTF-8 terminal.
- **Cilium (Lab 3) renamed nerdctl's network config** to `nerdctl-bridge.conflist.cilium_bak`. Running containers keep working, but a recreated nerdctl container may start without networking.

### Check yourself
1. Why doesn't `nerdctl images` show an image built with buildah?
2. What does `-p 127.0.0.1:5000:5000` do differently from `-p 5000:5000`?
3. Why must crond run in the foreground (`-f`) as the container's main process?
4. What is the mirror for, and how do you turn a Docker Hub image name into a mirror name?

---

## Lab 3: Building a Kubernetes cluster

Lab page: https://k8s.cs.ut.ee/lab3/

### What the lab is about
You build a three-node Kubernetes cluster with **kubeadm**: one control plane (`kast`, which also runs workloads) and two workers. You add a network plugin (**Cilium**) and run a first Pod and Service.

### Concepts

**Cluster parts**

| Component | Runs on | Job |
|---|---|---|
| kube-apiserver | control plane | The front door. Every `kubectl` command and every component talks to it on port 6443. |
| etcd | control plane | Key-value database holding the whole cluster state |
| kube-scheduler | control plane | Picks a node for each new Pod |
| kube-controller-manager | control plane | Control loops that make reality match the spec (Deployments, nodes, ...) |
| **kubelet** | every node | Starts and stops the node's Pods through containerd (CRI), and reports status |
| kube-proxy | every node | Implements Services with iptables rules (replaced by Cilium in Lab 5) |
| CNI plugin (Cilium) | every node | Gives Pods IPs and connects Pods across nodes |

**Node preparation, and why each step is needed**
- `SystemdCgroup = true` in containerd: kubelet and containerd must use the same cgroup driver (systemd), or Pods get killed or misbehave.
- `net.ipv4.ip_forward = 1`: the node must route packets between Pods and the network.
- SELinux permissive: avoids SELinux blocking container file access in this setup.
- The pause image: every Pod has a tiny "pause" container that holds its network namespace.
- containerd's default config enables the **CRI plugin**. The Docker package's config had `disabled_plugins = ["cri"]`, so Kubernetes couldn't use containerd until we replaced it.

**kubeadm**
- `kubeadm init --config` creates the control plane: certificates, static Pods for the apiserver, etcd and the rest, and `/etc/kubernetes/admin.conf`.
- `controlPlaneEndpoint: 172.17.90.253:6443` is the address everyone uses to reach the API. It's also put in the API server's certificate.
- `podSubnet` and `serviceSubnet` are the IP ranges for Pods and Services.
- `kubeadm join` uses a **bootstrap token** (who you are) and a **CA cert hash**, which lets the worker verify it's talking to the real control plane.

**kubeconfig.** `admin.conf` holds the API address, the CA certificate and an admin client certificate. Whoever has it has full control of the cluster, so treat it like a password. We copied it to `~/.kube/config` on the laptop and for `centos` on the VM.

**Taints.** The control plane has the taint `node-role.kubernetes.io/control-plane:NoSchedule`, which keeps normal Pods off it. Removing it (`... control-plane-`) lets workloads run on `kast` too.

**Cilium.** A CNI plugin built on eBPF. It gives every Pod an IP. Cilium's default address range is `10.0.0.0/8`, which is why Pods got `10.0.x.x` and not the `10.217.0.0/16` from the kubeadm config. It connects nodes with a VXLAN tunnel over UDP 8472. **Hubble** is its observability layer: Hubble UI shows live traffic between Pods.

**Pod and Service (first look).** A Pod is one or more containers sharing a network IP. A Pod's IP changes when it's recreated. A Service gives a stable virtual IP and DNS name, and load-balances to all Pods matching its **selector** (labels).

### What we built

| Role | Runs on | Does |
|---|---|---|
| `k8s_node` | all nodes | containerd config, ip_forward, SELinux, socat, Kubernetes repo, kubelet/kubeadm/kubectl 1.36.4 |
| `k8s_control_plane` | kast | kubeadm config and `init`, kubeconfig for centos and the laptop, removes the taint, installs the cilium CLI and runs `cilium install`, waits for `cilium status` |
| `k8s_worker` | workers | Creates a 30-minute join token on the control plane (`delegate_to`), templates the join config, runs `kubeadm join`, then deletes the file holding the token |

The kubelet configuration is a single variable (`k8s_kubelet_config`), shared by the init and join configs.

### Commands to remember
```bash
kubectl get nodes -o wide
kubectl get pods -A -o wide                 # everything, with IPs and nodes
kubectl describe pod <name>                 # events: why a Pod doesn't start
kubectl logs <pod>  /  kubectl exec -it <pod> -- sh
kubeadm token create --print-join-command   # on the control plane
cilium status; cilium connectivity test     # on the control plane
kubectl get --raw /healthz
kubectl auth can-i create pods --as system:anonymous
```

### Problems we hit
- **Hubble pods ended up on the nerdctl bridge (10.4.0.x).** They started on `kast` before Cilium's CNI config existed, so containerd used `nerdctl-bridge.conflist`. This only broke later, in Lab 5 (see there). Fix: `kubectl rollout restart` the Deployments.

### Check yourself
1. What breaks if containerd and kubelet use different cgroup drivers?
2. What does the CA cert hash protect against during `kubeadm join`?
3. Why do Pods get `10.0.x.x` IPs and not `10.217.x.x`?
4. Why use a Service instead of the Pod IP?

---

## Lab 4: Workloads

Lab page: https://k8s.cs.ut.ee/lab4/

### What the lab is about
You learn the main workload types by running nginx and the price fetcher in different ways, then set up Garage, an S3-compatible object store, for later labs. Images now go to **Docker Hub**.

### Concepts

**Namespaces** split the cluster into separate areas (`test`, `production`). Names only need to be unique inside a namespace. `production` is what the scoring system checks.

**Workload types**

| Kind | Use it for | Key behaviour |
|---|---|---|
| Pod | Experiments only | If deleted or its node dies, it's gone |
| **Deployment** | Stateless long-running apps | Keeps N replicas running, replaces dead Pods, does rolling updates |
| **CronJob** | Scheduled tasks | Creates a Job on a schedule. The Job runs Pods until they succeed. |
| **StatefulSet** | Stateful apps (databases, storage) | Stable Pod names (`garage-0`), stable DNS, ordered start and stop, per-Pod storage |

**Labels and selectors.** Labels are key/value tags. A Deployment's `selector.matchLabels` must match its Pod template's labels: that's how it finds "its" Pods. To filter by several labels, use `-l a=b,c=d`. Repeating `-l` keeps only the last one.

**Resources.** `requests` is what the scheduler reserves for the Pod. `limits` is the most it may use. Going over the memory limit gets the container killed (OOMKilled). Going over the CPU limit slows it down (throttling).

**ConfigMap.** It holds non-secret configuration and is mounted as files or used as environment variables. We mounted the key `cronjobs` over `/etc/crontabs/root` with `subPath`. With `subPath`, later ConfigMap changes are **not** picked up, so after editing the schedule you run `kubectl rollout restart`.

**Secret.** Like a ConfigMap, but for sensitive data. The values are **base64-encoded, not encrypted**: anyone who can read the Secret can decode it. Created from a file with `kubectl create secret generic NAME --from-file=key=path`.

**Image tags.** `latest` changes over time, so you can't tell which version a Pod is running. Use version tags (`1.0.0`) for anything important, and never overwrite a version tag.

**Docker Hub and access tokens.** A personal access token replaces your password and can be limited (Read & Write is needed to push). The cluster pulls through the UT mirror, which only works for **public** repositories, so no `imagePullSecret` is needed.

**Garage.** An S3-compatible object store. A new node has no role until a **layout** is assigned and applied. Then you create a **bucket** (`price-data`) and a **key** (`price-fetcher-key`), and allow the key to read and write the bucket. Our StatefulSet uses `emptyDir`, so the layout, bucket and key are **lost when the Pod restarts**.

### What we built
- `dockerhub_images` role: logs in with the token from the vault (passed on stdin, not logged) and builds and pushes the images listed in `dockerhub_images`. Version tags are built only when missing on Docker Hub; `latest` is rebuilt when the app files change.
- `apps/prices/Dockerfile.script`: a run-once image without crond, for the CronJob.
- `k8s/lab4/`: namespaces, the nginx Pod and Deployment, the price-fetcher Deployment and ConfigMap, the CronJob (later replaced by Lab 5's), the Garage StatefulSet.
- `garage.toml` is encrypted with Ansible Vault. `garage-secret.sh` pipes the decrypted file into `kubectl`, so the plain text never touches disk.

### Commands to remember
```bash
kubectl get deploy,pods -n test -l app=nginx
kubectl rollout restart deployment/price-fetcher -n test
kubectl rollout status deployment/price-fetcher -n test
kubectl create job --from=cronjob/price-fetcher my-test -n production
kubectl logs -n production -l job-name=my-test
kubectl get secret garage-secret -n production -o jsonpath='{.data.garage\.toml}' | base64 -d
kubectl exec -n production garage-0 -- /garage status
kubectl exec -n production garage-0 -- /garage bucket info price-data
```

### Problems we hit
- **The first Docker Hub token was read-only** (`insufficient scopes` on push). Pushing needs Read & Write.
- **The image role first rebuilt every tag when any file changed.** That would have silently changed `1.0.0`, so version tags are now immutable.

### Check yourself
1. You delete a Pod owned by a Deployment. What happens, and which component does it?
2. Why doesn't editing the `cron-schedule` ConfigMap change the running Pod?
3. Is a Kubernetes Secret encrypted? Who can read it?
4. Why `price-fetcher-script:1.0.0` instead of `:latest` in the CronJob?
5. What does Garage lose when `garage-0` restarts, and why?

---

## Lab 5: Networking

Lab page: https://k8s.cs.ut.ee/lab5/

### What the lab is about
The price data gets a home: a **history server** stores each day's prices in Garage, and the CronJob sends them there. You learn the Service types, expose an app through the **Gateway API**, and restrict traffic with **NetworkPolicies**.

### Concepts

**Service types**

| Type | Reachable from | How |
|---|---|---|
| **ClusterIP** | Inside the cluster | A virtual IP plus a DNS name; load-balances to the Pods matching the selector |
| **NodePort** | Outside, on `<any node IP>:<30000-32767>` | ClusterIP plus a port opened on every node |
| **Headless** (`clusterIP: None`) | Inside | No virtual IP; DNS returns each Pod's IP. With a StatefulSet every Pod gets its own name: `postgresql-hl-test-1.postgresql-hl` |

`port` is the Service's port, `targetPort` the container's. A Service can use a named port (`targetPort: http`). Our history-server Service maps 80 to 8080.

**Service DNS.** `<service>.<namespace>.svc.cluster.local`. Inside the same namespace `<service>` alone works, which is why `GARAGE_URI=http://garage:3900` works from `production`. Across namespaces you need at least `<service>.<namespace>`.

**Environment variables from Secrets.** `env[].valueFrom.secretKeyRef` puts one Secret key into one variable. The history server gets `ACCESS_KEY` and `SECRET_KEY` this way. The credentials stay out of the image and out of the manifest.

**Readiness probe.** Kubernetes sends traffic to a Pod only after its readiness probe passes (`GET /` on the history server). Without one, requests can hit a Pod that's still starting.

**Gateway API.** This is the newer replacement for Ingress, split into roles:
- **GatewayClass** (`cilium`): which controller implements Gateways. Cilium provides it once `gatewayAPI.enabled=true`.
- **Gateway** (`echoserver-gateway`): a listener, here HTTP on port 31112. With `hostNetwork` it listens on every node.
- **HTTPRoute** (`echoserver-route`): routing rules. Host `echoserver.172.17.90.253.nip.io` with path `/` goes to Service `echoserver:80`.

`nip.io` is a public DNS trick: `anything.1.2.3.4.nip.io` resolves to `1.2.3.4`, so you get hostnames without your own DNS. The CRDs (the new resource types) must be installed **before** Cilium's operator starts, or the operator doesn't enable Gateway support.

**kube-proxy replacement.** With `kubeProxyReplacement=true`, Cilium implements Services and NodePorts in eBPF instead of kube-proxy's iptables rules. It can only forward to Pods on **its own** network, which exposed the Lab 3 Hubble problem: the Hubble pods were on the nerdctl bridge, so NodePort 31000 stopped answering. Restarting the Hubble Deployments put them on Cilium's network and fixed it.

**NetworkPolicy.** By default every Pod can talk to every Pod. A NetworkPolicy that selects a Pod (`podSelector`) with `policyTypes: [Ingress]` blocks all incoming traffic to it **except** what the `ingress` rules allow:
- `namespaceSelector`: allow from every Pod in the matching namespaces (`kubernetes.io/metadata.name` is a label every namespace gets automatically)
- `podSelector` with no namespace: allow from matching Pods in the policy's own namespace
- Two items in `from:` are **OR**. Putting both selectors in one item would mean **AND**.

The CNI enforces policies (Cilium here). Traffic inside a Pod over localhost isn't affected, so `kubectl exec garage-0 -- /garage ...` still works with `garage-network-policy` in place.

### What we built
- **`apps/history-server/`:** Flask + boto3 on gunicorn, port 8080. `GET`/`POST /api/prices?day=YYYY-MM-DD` reads and writes `<day>.json` in the bucket `price-data`. It creates the bucket if it's missing. `/` is the health check. Invalid input gets a 400.
- **Price fetcher:** when `HISTORY_SERVER_URI` is set, it also gets Elering's JSON prices and POSTs `{"estonian_time", "price", "timestamp"}` records. Image `price-fetcher-script:1.1.0`.
- **`k8s/lab5/`:** the `garage` Service, `price-data-secret` (created from the vault by a script), the history-server Deployment and Service, the updated CronJob, NodePort and headless examples, the Gateway and HTTPRoute, the `k8s-lab5` namespace, two NetworkPolicies.
- **Ansible:** `cilium upgrade` runs only when the version or settings change (recorded in `/etc/kubernetes/cilium-settings`), then restarts Cilium through a handler. The Hubble NodePort 31000 is now a Cilium setting, so upgrades don't reset it.

### Commands to remember
```bash
kubectl get svc,endpointslice -n production
kubectl exec echoserver -- wget -q -O- http://echoserver.k8s-lab5.svc.cluster.local/
kubectl get gatewayclass; kubectl get gateway,httproute
kubectl describe httproute echoserver-route          # Accepted / ResolvedRefs conditions
kubectl get networkpolicy -A
kubectl exec deploy/nginx -n test -- curl -sv --connect-timeout 5 http://echoserver.default/   # should time out
kubectl get cm cilium-config -n kube-system -o yaml | grep -E 'gateway|kube-proxy'
curl -I <history-server ClusterIP>                   # from a node: HTTP/1.1 200 OK
```

### Problems we hit
- **`service-garage.yaml` has no namespace.** Applied without `-n production`, it created a useless `garage` Service in `default`.
- **The Hubble NodePort broke after the Cilium upgrade**, as explained above.
- **`echoserver-network-policy` can break the Lab 3 scoring check**, because the scoring server is then blocked. Delete it after testing.

### Check yourself
1. Which Service type would you use for a database that each client must reach Pod by Pod?
2. From namespace `test`, what's the shortest name that reaches the `history-server` Service?
3. In a NetworkPolicy, what's the difference between two items in `from:` and one item with two selectors?
4. Why must the Gateway API CRDs exist before Cilium's operator starts?
5. After the policy, why does `kubectl exec garage-0 -- /garage status` still work?
