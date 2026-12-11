#!/usr/bin/env bash
# Deploy the pilot to Google Cloud Run. Safe to re-run (updates secrets and redeploys).
# Usage: cp pilot.env.example pilot.env && edit && ./deploy/cloudrun.sh
set -euo pipefail
cd "$(dirname "$0")/.."
[[ -f pilot.env ]] || { echo "Create pilot.env from pilot.env.example first"; exit 1; }
set -a; source pilot.env; set +a

SERVICE=lending-copilot
SA="${SERVICE}-run@${PROJECT_ID}.iam.gserviceaccount.com"
DB_BUCKET="${PROJECT_ID}-lending-copilot-db"
FILES_BUCKET="${PROJECT_ID}-lending-copilot-files"
step() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }

# generate the two secrets once and remember them in pilot.env
gen() { if [[ -z "${!1:-}" ]]; then v=$(openssl rand -hex 24); sed -i.bak "s|^$1=.*|$1=$v|" pilot.env && rm -f pilot.env.bak; export "$1=$v"; fi; }
gen MCP_PATH_SECRET
gen OWNER_TOKEN

step "Project + APIs"
gcloud config set project "$PROJECT_ID" >/dev/null
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
  secretmanager.googleapis.com storage.googleapis.com iam.googleapis.com

step "Service account"
gcloud iam service-accounts describe "$SA" >/dev/null 2>&1 || \
  gcloud iam service-accounts create "${SERVICE}-run" --display-name="Lending Copilot runtime"

step "Buckets (database replica + files)"
for b in "$DB_BUCKET" "$FILES_BUCKET"; do
  gcloud storage buckets describe "gs://$b" >/dev/null 2>&1 || \
    gcloud storage buckets create "gs://$b" --location="$REGION" --uniform-bucket-level-access
  gcloud storage buckets add-iam-policy-binding "gs://$b" --member="serviceAccount:$SA" \
    --role=roles/storage.objectAdmin >/dev/null
done

step "Secrets"
put_secret() {  # name value
  if gcloud secrets describe "$1" >/dev/null 2>&1; then
    printf '%s' "$2" | gcloud secrets versions add "$1" --data-file=- >/dev/null
  else
    printf '%s' "$2" | gcloud secrets create "$1" --data-file=- --replication-policy=automatic >/dev/null
  fi
  gcloud secrets add-iam-policy-binding "$1" --member="serviceAccount:$SA" \
    --role=roles/secretmanager.secretAccessor >/dev/null
  echo "   $1 ✓"
}
put_secret lc-mcp-path-secret "$MCP_PATH_SECRET"
put_secret lc-owner-token "$OWNER_TOKEN"
put_secret lc-slack-bot-token "$SLACK_BOT_TOKEN"
put_secret lc-hubspot-token "$HUBSPOT_TOKEN"
[[ -f "$GMAIL_TOKEN_FILE" ]] || { echo "Missing $GMAIL_TOKEN_FILE. Run: python scripts/gmail_auth.py"; exit 1; }
put_secret lc-gmail-token "$(cat "$GMAIL_TOKEN_FILE")"

step "Environment"
ENVFILE=$(mktemp)
python3 - "$ENVFILE" <<'PY'
import json, os, sys
keys = ["OWNER_NAME", "OWNER_EMAIL", "BOOKING_LINK", "PILOT_REDIRECT_EMAIL_TO", "SLACK_OWNER_USER_ID", "SLACK_CHANNELS"]
env = {k: os.environ.get(k, "") for k in keys}
env.update(ADAPTER_MODE="live", BORROWER_EMAIL_MODE="gmail_draft", COPILOT_STATE="/tmp/state", COPILOT_OUT="/data/out",
           LITESTREAM_BUCKET=f"{os.environ['PROJECT_ID']}-lending-copilot-db")
with open(sys.argv[1], "w") as f:
    for k, v in env.items():
        f.write(f"{k}: {json.dumps(v)}\n")
PY

step "Build + deploy (Cloud Build from source, ~3-5 min)"
# One always-on instance: the SQLite + Litestream design needs a single writer and CPU for background replication.
gcloud run deploy "$SERVICE" --source . --region="$REGION" --service-account="$SA" \
  --min-instances=1 --max-instances=1 --no-cpu-throttling --cpu=1 --memory=1Gi --timeout=3600 \
  --execution-environment=gen2 --allow-unauthenticated \
  --add-volume=name=files,type=cloud-storage,bucket="$FILES_BUCKET" --add-volume-mount=volume=files,mount-path=/data/out \
  --env-vars-file="$ENVFILE" \
  --set-secrets=MCP_PATH_SECRET=lc-mcp-path-secret:latest,OWNER_TOKEN=lc-owner-token:latest,SLACK_BOT_TOKEN=lc-slack-bot-token:latest,HUBSPOT_TOKEN=lc-hubspot-token:latest,GMAIL_TOKEN_JSON=lc-gmail-token:latest \
  --quiet
rm -f "$ENVFILE"

URL=$(gcloud run services describe "$SERVICE" --region="$REGION" --format='value(status.url)')
curl -fsS "$URL/healthz" && echo
cat <<EOF

$(printf '\033[1;32mDeployed.\033[0m')
  Claude custom connector URL (keep private):  $URL/$MCP_PATH_SECRET/mcp
  Your approval inbox (bookmark on your phone): $URL/inbox/?token=$OWNER_TOKEN
  Next: python scripts/check_services.py --url "$URL"
EOF
