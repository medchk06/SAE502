#!/usr/bin/env bash
# Usage : tests/idempotence.sh [--from-scratch] [options ansible, ex. -K]
#   --from-scratch : supprime toute l'infra (teardown.yml) avant de commencer
# Lance site.yml deux fois et vérifie que la 2e exécution ne change rien.
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ "${1:-}" == "--from-scratch" ]]; then
  shift
  echo "=== 0. Suppression complète (teardown.yml) ==="
  ansible-playbook teardown.yml "$@"
fi

echo "=== 1. Première exécution (déploiement) ==="
ansible-playbook site.yml "$@"

echo "=== 2. Deuxième exécution (doit ne rien changer) ==="
ansible-playbook site.yml "$@" | tee /tmp/run2.log

if grep -qE 'changed=0\s+unreachable=0\s+failed=0' /tmp/run2.log; then
  echo "✅ IDEMPOTENT : changed=0 failed=0"
else
  echo "❌ NON IDEMPOTENT : tâches modifiées à la 2e exécution :"
  grep -B1 '^changed:' /tmp/run2.log || true
  exit 1
fi
