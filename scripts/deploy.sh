#!/usr/bin/env bash
# Build + deploy UC09 (bundle: app + medallion job). The deployer identity comes from the CLI, never a literal.
#   scripts/deploy.sh                # build frontend, deploy bundle, (re)start app, verify
#   scripts/deploy.sh --skip-frontend
#   scripts/deploy.sh --reseed       # also run the medallion job with reseed=true (regenerates bronze)
set -euo pipefail
P=${UC09_PROFILE:-fevm-serverless-stable-bico5u}
APP=stryker-uc09-concur-spend
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
SKIP_FE=0; RESEED=0
for a in "$@"; do case "$a" in --skip-frontend) SKIP_FE=1;; --reseed) RESEED=1;; esac; done
ME=$(databricks current-user me --profile "$P" -o json | python3 -c "import json,sys; print(json.load(sys.stdin)['userName'])")
VARS=(--var "bootstrap_admins=$ME" --var "deployer_email=$ME")
if [ "$SKIP_FE" = 0 ]; then (cd frontend && npm run build); fi
test -f app/static/index.html || { echo "app/static/index.html missing: build the frontend first"; exit 1; }
databricks bundle validate --strict -t fevm --profile "$P" "${VARS[@]}" >/dev/null
databricks bundle deploy -t fevm --profile "$P" "${VARS[@]}"
databricks bundle run concur_spend -t fevm --profile "$P" "${VARS[@]}"
if [ "$RESEED" = 1 ]; then
  databricks bundle run medallion -t fevm --profile "$P" "${VARS[@]}" --params reseed=true
fi
databricks apps get "$APP" --profile "$P" -o json | python3 -c "
import json,sys; d=json.load(sys.stdin)
print('url', d['url']); print('compute', d['compute_status']['state'], '| app', d['app_status']['state'], '| deployment', d['active_deployment']['status']['state'])"
