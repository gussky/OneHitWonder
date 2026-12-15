#!/usr/bin/env bash
# Open Grafana (useful queries are in the README). Keep this running; stop with Ctrl+C.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"

# use the cluster's k3s.yaml unless KUBECONFIG is already set
if [ -z "${KUBECONFIG:-}" ] && [ -f k3s.yaml ]; then
  export KUBECONFIG="$PWD/k3s.yaml"
fi

PORT="${1:-3000}"
URL="http://localhost:$PORT/explore"

if curl -s -o /dev/null --max-time 2 "http://localhost:$PORT"; then
  echo "ERROR: port $PORT is already in use, maybe by an old port-forward." >&2
  echo "Stop that one, or pick another port: ./grafana.sh 3001" >&2
  exit 1
fi

kubectl -n monitoring rollout status deployment/monitoring-grafana --timeout=120s

echo "Grafana: $URL"
echo "The login is in monitoring/values.yaml (adminUser / adminPassword)"
(
  for _ in $(seq 1 30); do
    if curl -s -o /dev/null --max-time 2 "http://localhost:$PORT/api/health"; then
      command -v xdg-open >/dev/null && xdg-open "$URL" >/dev/null 2>&1
      break
    fi
    sleep 1
  done
) &

# a port-forward stops when the Grafana pod is replaced, so start it again
trap 'exit 0' INT TERM
while true; do
  kubectl -n monitoring port-forward svc/monitoring-grafana "$PORT:80" || true
  echo "Connection lost, reconnecting..."
  sleep 2
done
