#!/bin/sh
# Create or update the garage-secret Secret (lab 4, task 7) from the vaulted garage.toml.
# The decrypted config only passes through a pipe; it is never written to disk.
# Run from the repo root:  sh k8s/lab4/garage-secret.sh
set -eu
ansible-vault view k8s/lab4/garage.toml \
  | kubectl create secret generic garage-secret -n production \
      --from-file=garage.toml=/dev/stdin --dry-run=client -o yaml \
  | kubectl apply -f -
