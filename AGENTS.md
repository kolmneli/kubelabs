# AGENTS.md

Guidance for AI coding agents working in this repository.

## Project

Solutions for the University of Tartu course **Cloud Native Applications on Kubernetes (LTAT.06.025)**.

- Lab instructions: https://k8s.cs.ut.ee/ (Lab 1 to Lab 13, at `/lab1/` through `/lab13/`)
- Scoring: https://scoring.k8s.cs.ut.ee. Grading is automatic: the scoring server checks the VMs over SSH (as the `scoring` user) and through Consul.
- Course repository: https://gitlab.hpc.ut.ee/Docker/k8s

## Environment

- **Control node:** the user's laptop (Pop!_OS 24.04), which has `ansible`, `kubectl` and `python3`. Agents run here.
- **Targets:** ETAIS cloud VMs running CentOS (`centos10` image), login user `centos`, SSH key only. Use `dnf` for packages.
- The VMs accept SSH only from the university network, so the university VPN must be on before running any playbook. If a host can't be reached, check the VPN before debugging anything else.
- Work in the ETAIS web UI (creating VMs, SSH keys in the UI, security groups, the web console) is done by the user. Agents cannot do it.

## How the work is split

| Area | Tool |
|------|------|
| Configuring VMs and hosts (packages, users, files, services, cron, sudoers, timezone) | **Ansible** |
| Cluster bootstrap: `kubeadm init`/`join`, the control-plane taint, installing Cilium with the `cilium` CLI, fetching the kubeconfig | **Ansible** (the user's decision for Lab 3) |
| Kubernetes resources (workloads, services, everything in `k8s/labN/`) | **Plain YAML manifests applied with `kubectl`**. Ansible must never manage or apply them. |
| Application logic (for example the electricity price fetcher) | **Python** |

## Workflow rules

- **Work one task at a time.** Finish the current lab task, verify it, then stop so the user can review it. Don't work ahead through the rest of a lab.
- **Never run `git commit` or `git push`.** The user commits.
- Playbooks must be idempotent, so a second run reports no changes.
- Follow the lab text exactly where the scoring checks for it: file paths, file formats, owners and permissions, service names.
- If the lab page contradicts itself, follow the task text and point out the contradiction to the user.
- Run destructive or outward-facing actions only after the user confirms them. Examples: deleting resources, `kubectl delete`, changes to sudoers.

## Secrets and personal data

- Secrets go only in the encrypted Ansible Vault file `inventory/group_vars/all/vault.yml`: the Consul gossip key and the root password hash. The identity values (VM alias, student number) are plain variables in `vars.yml`. Never write them to any other file.
- Edit the vault with `ansible-vault edit inventory/group_vars/all/vault.yml`. The vault password is read from `.vault_pass` (set in `ansible.cfg`). `.vault_pass` is git-ignored and must never be committed or printed.
- Before anything is committed, `vault.yml` must start with `$ANSIBLE_VAULT;`. Never decrypt it on disk (`ansible-vault decrypt`). Use `view` or `edit`.
- The VM alias shows up publicly on the scoring site, so it must not identify the student.

## Repository layout

```
ansible.cfg                                # inventory, roles_path, become, remote_user
inventory/hosts.yml                        # VM IPs and SSH settings
inventory/group_vars/all/vars.yml          # the ONE variables file, for every non-secret var
inventory/group_vars/all/vault.yml         # secrets (vault_*), encrypted with Ansible Vault; template in vault.yml.example
playbooks/labN.yml                         # one playbook per lab, which only lists roles
roles/<role>/tasks/main.yml                # tasks
roles/<role>/handlers/main.yml             # handlers, always in this separate file
roles/<role>/templates/, files/            # as needed
apps/prices/                               # Python electricity price fetcher
k8s/labN/                                  # Kubernetes manifests, applied with kubectl
```

Ansible conventions:
- Put every variable in `inventory/group_vars/all/vars.yml`. Roles get no `defaults/` or `vars/` folder of their own. Name variables with the role as prefix (`consul_*`, `prices_*`).
- Secrets are named `vault_*` and kept in the encrypted `vault.yml`. `vars.yml` refers to them, for example `consul_encrypt: "{{ vault_consul_encrypt }}"`.
- Put handlers only in `handlers/main.yml`, and notify them from tasks.
- Use fully qualified module names (`ansible.builtin.copy`), and give every task a `name`.
- Run commands from the repo root: `ansible-playbook playbooks/labN.yml`. Check with `ansible-playbook --syntax-check` and `ansible-lint`.

## Lab 1 notes

- Install the Consul client from the official AMD64 binary, not from a package manager. Install it to `/usr/local/bin` (owner root, mode 0755), with a `consul` system user and the folders `/etc/consul` and `/var/lib/consul`. Write `/etc/consul/config.json` with `datacenter` and `domain` set to `k8s` and `server: false`, and run it as the systemd unit `consul.service`. To verify, run `consul members`; the list should include `nagios.openstacklocal`.
- `scoring` user: no password, its `authorized_keys` taken from https://scoring.k8s.cs.ut.ee/files/id_rsa.pub, and NOPASSWD sudo. Write the sudoers file with `validate: visudo -cf %s`.
- The format of `/etc/identity` is strict, because a script parses it:
  ```
  VM name: <alias>
  Matrix number: <student number>
  ```
- Set the timezone to UTC.
- Price fetcher: download Estonian (`ee`) day-ahead prices from `https://dashboard.elering.ee/api/nps/price/csv`, passing `start` and `end` as ISO UTC times, and save them to `/tmp/prices.csv`. Run it from cron once a day at about 12:00 UTC to fetch the next day's prices.
