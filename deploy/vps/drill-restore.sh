#!/usr/bin/env bash
# Restore drill with a REAL backup, on your own machine. The server and the remote copy are not touched.
#
#   ./drill-restore.sh <backup.dump.age> <age private key file> [<project-id> <environment>]
#
# The matching .config.age must be next to the dump. Restores into a throwaway instance, counts what
# came back and deletes everything at the end, even when it fails.
#
# With a project and an environment it also reads the secrets through the CLI, from the restored
# instance and from the live server, and compares them. It asks for the API key and the vault password,
# or takes CRIPTENV_API_KEY and CRIPTENV_VAULT_PASSWORD. Only counts are printed, never names or values.
#
# Nothing from production reaches the disk in plaintext: the .env in the backup is only checked, inside a
# pipe, because Docker would write the variables of a container to its own files. The throwaway instance
# runs with random secrets and keeps its database in memory.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
. "$here/lib.sh"
[[ $# -eq 2 || $# -eq 4 ]] || fail "usage: ./drill-restore.sh <backup.dump.age> <age private key file> [<project-id> <environment>]"
dump="$(realpath -e "$1")"
identity="$(realpath -e "$2")"
project="${3:-}"
environment="${4:-}"
config="${dump%.dump.age}.config.age"
[[ -f "$config" ]] || fail "Missing $(basename "$config") next to the dump."
# With a remote context, the drill would run on that server.
[[ "${DOCKER_HOST:-$(docker context inspect -f '{{.Endpoints.docker.Host}}')}" == unix://* ]] || fail "Docker points to another machine."

ask() {  # variable, question
  [[ -n "${!1:-}" ]] || { read -rsp "$2: " "$1" && echo; } || fail "$1 is required."
  [[ -n "${!1}" ]] || fail "$1 is required."
  export -n "$1"  # only the CLI gets it, not every command below
}
if [[ -n "$project" ]]; then
  command -v criptenv >/dev/null || fail "Comparing the secrets needs the CriptEnv CLI."
  ask CRIPTENV_API_KEY "API key (read-only is enough)"
  ask CRIPTENV_VAULT_PASSWORD "Vault password"
fi

export COMPOSE_PROJECT_NAME=criptenv-drill
port=18110
work="$(mktemp -d)"
cleanup() {
  local status=$? label="label=com.docker.compose.project=$COMPOSE_PROJECT_NAME"
  trap '' INT TERM HUP  # a second Ctrl+C must not stop the cleaning
  trap - EXIT
  # setsid: out of reach of the Ctrl+C of this terminal, which Compose would obey.
  if [[ -f "$work/.env" ]]; then (cd "$work" && setsid -w docker compose down -v --remove-orphans >/dev/null 2>&1) || true; fi
  rm -rf "$work"
  if [[ -n "$(docker ps -aq --filter "$label")$(docker volume ls -q --filter "$label")" ]]; then
    echo "ERROR: the drill left containers or volumes behind: docker compose -p $COMPOSE_PROJECT_NAME down -v" >&2
    status=1
  fi
  if [[ $status -eq 0 ]]; then printf '\nDRILL PASSED\n'; else printf '\nDRILL FAILED\n' >&2; fi
  exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT TERM HUP

echo "Backup: $(basename "$dump")"
# Never extracted: age does not say who encrypted the file, and files from it would run on this machine.
missing="$(age -d -i "$identity" "$config" | tar -xO .env | awk -F= '
  { sub(/^[ \t]*(export[ \t]+)?/, "") } $2 != "" { seen[$1] }
  END { n = split("DATABASE_URL DB_PASSWORD INTEGRATION_CONFIG_SECRET", need, " ")
        for (i = 1; i <= n; i++) if (!(need[i] in seen)) printf "%s ", need[i] }')" || fail "Could not open $(basename "$config")."
[[ -z "$missing" ]] || fail "The .env in the backup has no value for: $missing"
echo "Configuration: opens, with the variables a recovery needs"

cp -r "$here"/{docker-compose.yml,postgres-config,lib.sh,restore.sh} "$work"
cd "$work"
random() { od -An -tx1 -N24 /dev/urandom | tr -d ' \n'; }
db_password="$(random)"
cat > .env <<ENV
DB_PASSWORD=$db_password
DATABASE_URL=postgresql+asyncpg://criptenv:$db_password@postgres:5432/criptenv
SECRET_KEY=$(random)
INTEGRATION_CONFIG_SECRET=$(random)
TUNNEL_TOKEN=unused
API_LOCAL_PORT=$port
WEB_CONCURRENCY=1
ENV
# Names and ports of its own, database in memory, and no restart: it must not outlive the drill.
cat > docker-compose.override.yml <<YAML
services:
  postgres:
    container_name: criptenv-drill-postgres
    restart: "no"
    ports: !override ["127.0.0.1:18111:5432"]
    volumes: !override ["./postgres-config/postgresql.conf:/etc/postgresql/postgresql.conf:ro"]
    tmpfs: [/var/lib/postgresql/data]
  redis: { restart: "no", healthcheck: { interval: 2s } }
  api: { restart: "no", healthcheck: { interval: 2s } }
YAML
# An old local image would not know the newest migrations of the backup.
docker compose pull -q postgres redis api >/dev/null 2>&1 || echo "WARNING: could not pull the images; using the local ones." >&2

# What restore.sh says after "The API is up" is for a real recovery, not for a drill.
./restore.sh "$dump" "$identity" 2>&1 | grep -vE '^ (Container|Network|Volume|Image)' | sed '/^The API is up/,$d'

if [[ -z "$project" ]]; then
  echo "WARNING: no secret was read. Give a project and an environment to prove that they decrypt." >&2
  exit 0
fi
read_secrets() {  # prints "<count> <fingerprint>": the values stop here
  local secrets
  secrets="$(CRIPTENV_API_KEY="$CRIPTENV_API_KEY" CRIPTENV_VAULT_PASSWORD="$CRIPTENV_VAULT_PASSWORD" \
    criptenv export -p "$project" -e "$environment" --format json)" || return 1
  printf '%s' "$secrets" | python3 -c \
    'import hashlib,json,sys; d = json.load(sys.stdin); print(len(d), hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest())'
}
restored="$(CRIPTENV_API_URL="http://127.0.0.1:$port" read_secrets)" || fail "The restored instance did not deliver the secrets."
[[ "${restored%% *}" != 0 ]] || fail "The environment '$environment' is empty: nothing was proved. Choose another."
echo "Restored: ${restored%% *} secret(s) decrypted"
if ! live="$(read_secrets)"; then
  echo "WARNING: could not read from the live server, so nothing was compared." >&2
elif [[ "$restored" == "$live" ]]; then
  echo "Live:     ${live%% *} secret(s), identical values"
else
  fail "The live server has different values. Expected only if this environment changed after the backup."
fi
