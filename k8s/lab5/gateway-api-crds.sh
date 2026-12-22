#!/bin/sh
# Install the Gateway API CRDs (lab 5, Gateway API step 1). Must run BEFORE the
# Cilium upgrade that enables gatewayAPI (ansible-playbook playbooks/lab3.yml).
set -eu
VERSION=v1.6.1
BASE=https://raw.githubusercontent.com/kubernetes-sigs/gateway-api/$VERSION/config/crd/standard
for crd in gatewayclasses gateways httproutes referencegrants grpcroutes backendtlspolicies tlsroutes tcproutes; do
  kubectl apply --server-side -f "$BASE/gateway.networking.k8s.io_$crd.yaml"
done
