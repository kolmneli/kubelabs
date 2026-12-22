#!/bin/sh
# Create or update price-data-secret (lab 5, task 4) with the Garage key of price-fetcher-key.
# The values come from the Ansible Vault (vault_garage_access_key_id, vault_garage_secret_key)
# and only pass through a pipe; nothing is written to disk.
# Run from the repo root:  sh k8s/lab5/price-data-secret.sh
set -eu
ansible-vault view inventory/group_vars/all/vault.yml | python3 -c '
import re, sys, json
v = dict(re.findall(r"^(vault_garage_\w+):\s*\"(.*)\"", sys.stdin.read(), re.M))
print(json.dumps({
    "apiVersion": "v1", "kind": "Secret", "type": "Opaque",
    "metadata": {"name": "price-data-secret", "namespace": "production"},
    "stringData": {"ACCESS_KEY": v["vault_garage_access_key_id"],
                   "SECRET_KEY": v["vault_garage_secret_key"]},
}))' | kubectl apply -f -
