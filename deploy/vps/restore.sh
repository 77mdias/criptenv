#!/usr/bin/env bash
# Rebuild the instance from an encrypted backup, on a clean machine.
#
#   1. Copy deploy/vps to the new machine and enter it.
#   2. age -d -i chave.txt criptenv-<date>.config.age | tar -xp       (brings .env back)
#   3. ./restore.sh criptenv-<date>.dump.age chave.txt
#   4. Check it (login, projects, one secret), then `docker compose up -d` to go public.
#
# Starts only the database, Redis and the API, on 127.0.0.1. The tunnel and the scheduler stay down
# on purpose: with the old machine still alive, two instances would answer for the same address and
# both would send alerts and charges.
set -euo pipefail
dump="$(realpath -e "${1:?usage: ./restore.sh <backup.dump.age> <age private key file>}")"
identity="$(realpath -e "${2:?usage: ./restore.sh <backup.dump.age> <age private key file>}")"
cd "$(dirname "$0")"
. ./lib.sh

[[ -f .env ]] || fail "Missing .env. Recover it first: age -d -i <key> <backup>.config.age | tar -xp"
command -v age >/dev/null || fail "age is not installed (apt install age)."
db_user="$(read_env_var DB_USER)"; db_user="${db_user:-criptenv}"
db_name="$(api_database)"
sql() { docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U "$db_user" -d "$db_name" -Atc "$1"; }

docker compose up -d --wait postgres
tables="$(sql "select count(*) from information_schema.tables where table_schema = 'public'")"
[[ "$tables" == 0 ]] || fail "The database already has $tables tables. This script only restores into an empty one."

echo "Restoring..."
# No owners or grants: a role created by hand on the old machine does not exist here.
# One transaction: a wrong key or a damaged file leaves the database empty, ready for another try.
age -d -i "$identity" "$dump" | docker compose exec -T postgres \
  pg_restore -U "$db_user" -d "$db_name" --no-owner --no-privileges --exit-on-error --single-transaction

echo "Applying newer migrations, if any..."
docker compose run --rm --no-deps -T --entrypoint python api scripts/migrate.py
docker compose up -d --wait redis api

echo "Restored:"
sql "select '  users         ' || count(*) from users
     union all select '  projects      ' || count(*) from projects
     union all select '  environments  ' || count(*) from environments
     union all select '  secrets       ' || count(*) from vault_blobs"
port="$(read_env_var API_LOCAL_PORT)"
cat <<MSG

The API is up on http://127.0.0.1:${port:-8000}, not public yet. Check it with a real read:
  CRIPTENV_API_URL=http://127.0.0.1:${port:-8000} criptenv run -e <env> -p <project-id> -- true
Then, with the old machine off, run: docker compose up -d
And delete the private key from this machine: shred -u "$identity"
MSG
