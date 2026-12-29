#!/usr/bin/env bash
# Proves that backup.sh + restore.sh bring an instance back, with fictitious data, on this machine:
# start an instance -> create an account, project and secrets -> back up -> destroy everything ->
# restore in an empty directory -> log in, list the project and read the secrets.
#
# Needs: docker, age, and a Python with the CLI installed (PYTHON=apps/cli/.venv/bin/python).
# Never run it on a server: it refuses if a CriptEnv database container already exists.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$here/../.." && pwd)"
python="$(command -v "${PYTHON:-$repo/apps/cli/.venv/bin/python}")" || { echo "Set PYTHON to one with the CLI installed." >&2; exit 1; }
export COMPOSE_PROJECT_NAME=criptenv-restore-test
port=18100

if docker ps -a --format '{{.Names}}' | grep -qx criptenv-postgres; then
  echo "ERROR: a 'criptenv-postgres' container already exists here. Not touching it." >&2
  exit 1
fi

work="$(mktemp -d)"
cleanup() {
  for d in "$work"/old "$work"/new; do
    [[ -f "$d/.env" ]] && (cd "$d" && docker compose down -v --remove-orphans >/dev/null 2>&1) || true
  done
  rm -rf "$work"
}
trap cleanup EXIT
step() { printf '\n== %s\n' "$*"; }
copy_deploy_files() {  # what the repository gives to a new machine: no .env, no backups
  mkdir "$1"
  cp -r "$here"/{docker-compose.yml,postgres-config,lib.sh,backup.sh,restore.sh} "$1"
  # Only to make the test faster: production checks its health every 30 s.
  printf 'services:\n  api: { healthcheck: { interval: 2s } }\n  redis: { healthcheck: { interval: 2s } }\n' \
    > "$1/docker-compose.override.yml"
}

step "Build the API image"
docker build -q -t criptenv-restore-test/criptenv-api:local -f "$repo/apps/api/Dockerfile" "$repo"

step "Keys: the private one stays away from the 'server'"
age-keygen -o "$work/chave.txt" 2>/dev/null
age-keygen -o "$work/outra-chave.txt" 2>/dev/null

step "Original instance"
copy_deploy_files "$work/old"
random() { od -An -tx1 -N24 /dev/urandom | tr -d ' \n'; }
db_password="$(random)"
cat > "$work/old/.env" <<ENV
DOCKER_REGISTRY=criptenv-restore-test
CRIPTENV_VERSION=local
API_LOCAL_PORT=$port
WEB_CONCURRENCY=1
DB_USER=criptenv
DB_PASSWORD=$db_password
DB_NAME=criptenv
DATABASE_URL=postgresql+asyncpg://criptenv:$db_password@postgres:5432/criptenv
SECRET_KEY=$(random)
INTEGRATION_CONFIG_SECRET=$(random)
TUNNEL_TOKEN=unused
APP_ENV=development
DEBUG=true
DEFAULT_PLAN=unlimited
RATE_LIMIT_ENABLED=false
export BACKUP_AGE_RECIPIENT="$(age-keygen -y "$work/chave.txt")"   # quotes, export and comment, on purpose
RETENTION_DAYS=14   # days
BACKUP_REMOTE=${TEST_BACKUP_REMOTE:-}
BACKUP_PING_URL=${TEST_BACKUP_PING_URL:-}
ENV
(cd "$work/old" && docker compose up -d --wait postgres && docker compose up -d --wait redis api) 2>&1 | tail -n 1
"$python" "$here/test_restore_data.py" seed "http://127.0.0.1:$port" "$work/expected.json"

(cd "$work/old" && docker compose exec -T postgres psql -q -U criptenv -d criptenv \
  -c "create role relatorios" -c "grant select on all tables in schema public to relatorios")

step "Backup, with an old one past the retention"
mkdir -m 700 "$work/old/backups" && touch -d '20 days ago' "$work/old/backups/criptenv-old.dump.age"
"$work/old/backup.sh"
[[ ! -e "$work/old/backups/criptenv-old.dump.age" ]] || { echo "ERROR: retention did not run." >&2; exit 1; }
ls -l "$work/old/backups"
if grep -rlaE "FICTICIO|LAB_TOKEN|$db_password|restore-test@" "$work/old/backups"; then
  echo "ERROR: plaintext in the backup." >&2; exit 1
fi

step "Drill of a real backup, next to the instance that is still alive"
drill() {
  # Registry and tag: the image built above. The .env inside a backup never chooses what runs here.
  PATH="$(dirname "$python"):$PATH" DOCKER_REGISTRY=criptenv-restore-test CRIPTENV_VERSION=local "$python" "$here/test_restore_data.py" drill "http://127.0.0.1:$port" \
    "$work/expected.json" "$here/drill-restore.sh" "$work"/old/backups/*.dump.age "$1" >"$work/drill.log" 2>&1
}
drill "$work/chave.txt" || { cat "$work/drill.log" >&2; exit 1; }
grep -E 'identical values|DRILL' "$work/drill.log"
if drill "$work/outra-chave.txt"; then echo "ERROR: the drill passed with the wrong key." >&2; exit 1; fi
tail -n 1 "$work/drill.log"
if grep -qE 'FICTICIO|LAB_TOKEN' "$work/drill.log"; then echo "ERROR: a secret in the output of the drill." >&2; exit 1; fi

step "A failed backup says so and leaves the good ones alone"
before="$(ls "$work/old/backups")"
touch -d '20 days ago' "$work/old/backups/criptenv-old.dump.age"
cp "$work/old/.env" "$work/env-good"
sed -i 's#:5432/criptenv$#:5432/postgres#' "$work/old/.env"
if "$work/old/backup.sh"; then echo "ERROR: reported success for an empty database." >&2; exit 1; fi
cp "$work/env-good" "$work/old/.env"
(cd "$work/old" && docker compose stop postgres >/dev/null 2>&1)
if "$work/old/backup.sh"; then echo "ERROR: reported success without a database." >&2; exit 1; fi
[[ -e "$work/old/backups/criptenv-old.dump.age" ]] || { echo "ERROR: deleted an old backup after a failure." >&2; exit 1; }
rm "$work/old/backups/criptenv-old.dump.age"
[[ "$(ls "$work/old/backups")" == "$before" ]] || { echo "ERROR: left something behind." >&2; exit 1; }
mkdir "$work/offsite" && cp "$work/old/backups/"* "$work/offsite/"
cp "$work/old/.env" "$work/env-original"

step "The server is gone: containers, volumes and files"
(cd "$work/old" && docker compose down -v 2>&1 | tail -n 1)
rm -rf "$work/old"

step "New machine"
copy_deploy_files "$work/new"
age -d -i "$work/chave.txt" "$work"/offsite/*.config.age | tar -xp -C "$work/new"
cmp "$work/env-original" "$work/new/.env" && echo ".env recovered, identical"

step "The wrong private key must change nothing"
if "$work/new/restore.sh" "$work"/offsite/*.dump.age "$work/outra-chave.txt" >"$work/wrong.log" 2>&1; then
  echo "ERROR: restored with the wrong key." >&2; exit 1
fi
tail -n 2 "$work/wrong.log"

step "Restore"
"$work/new/restore.sh" "$work"/offsite/*.dump.age "$work/chave.txt" 2>&1 | grep -vE "^ (Container|Network|Volume)"

step "Log in, list projects, read the secrets"
"$python" "$here/test_restore_data.py" check "http://127.0.0.1:$port" "$work/expected.json"

step "A second restore over existing data is refused"
if "$work/new/restore.sh" "$work"/offsite/*.dump.age "$work/chave.txt" >"$work/twice.log" 2>&1; then
  echo "ERROR: restored over existing data." >&2; exit 1
fi
tail -n 1 "$work/twice.log"

printf '\nPASSED: the instance came back from the backup alone.\n'
