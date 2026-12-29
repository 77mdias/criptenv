#!/usr/bin/env bash
# Encrypted backup of this instance. Nothing is written in plaintext, not even for a moment:
#   criptenv-<date>.dump.age    pg_dump of the whole database
#   criptenv-<date>.config.age  tar with .env, docker-compose.yml and postgres-config/
# Both are encrypted to a public key (age). The private key must NOT be on this machine.
#
# Settings, all in .env:
#   BACKUP_AGE_RECIPIENT  public key, "age1..." (required; create the pair with age-keygen, elsewhere)
#   BACKUP_DIR            where to keep them here (./backups)
#   RETENTION_DAYS        how long to keep them, here and in the remote (14)
#   BACKUP_REMOTE         rclone destination in another provider, e.g. "r2:criptenv-backups"
#   BACKUP_PING_URL       called on success, and with /fail on failure (Healthchecks.io style)
set -euo pipefail
cd "$(dirname "$0")"
. ./lib.sh
umask 077

[[ -f .env ]] || fail "Missing deploy/vps/.env."
recipient="$(read_env_var BACKUP_AGE_RECIPIENT)"
dir="$(read_env_var BACKUP_DIR)"; dir="${dir:-./backups}"
retention="$(read_env_var RETENTION_DAYS)"; retention="${retention:-14}"
remote="$(read_env_var BACKUP_REMOTE)"
ping_url="$(read_env_var BACKUP_PING_URL)"
db_user="$(read_env_var DB_USER)"; db_user="${db_user:-criptenv}"

ping() {
  if [[ -n "$ping_url" ]]; then
    curl -fsS -m 10 --retry 3 -o /dev/null "$ping_url$1" || echo "WARNING: could not reach BACKUP_PING_URL." >&2
  fi
}

name="criptenv-$(date -u +%Y%m%dT%H%M%SZ)"
finish() {
  local status=$?
  rm -f "$dir/$name".*.partial
  if [[ $status -ne 0 ]]; then
    echo "Backup FAILED." >&2
    ping /fail
  fi
}
trap finish EXIT

[[ "$recipient" == age1* ]] || fail "BACKUP_AGE_RECIPIENT must be a public key (age1...) in .env."
[[ "$retention" =~ ^[1-9][0-9]*$ ]] || fail "RETENTION_DAYS must be a positive number."
command -v age >/dev/null || fail "age is not installed (apt install age)."
[[ -z "$remote" ]] || command -v rclone >/dev/null || fail "BACKUP_REMOTE is set but rclone is not installed."
db_name="$(api_database)"
mkdir -p "$dir"

# An empty dump is a valid file. Without this, backing up the wrong or a freshly recreated database
# would report success until the retention had deleted every good copy.
users="$(docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U "$db_user" -d "$db_name" -Atc "select count(*) from users")"
[[ "$users" =~ ^[1-9][0-9]*$ ]] || fail "The database '$db_name' has no users. This is not the instance to back up."

docker compose exec -T postgres pg_dump -U "$db_user" -d "$db_name" -Fc \
  | age -r "$recipient" > "$dir/$name.dump.age.partial"
tar -c .env docker-compose.yml postgres-config | age -r "$recipient" > "$dir/$name.config.age.partial"
# Only now they get their final name: a file without .partial is always complete.
mv "$dir/$name.dump.age.partial" "$dir/$name.dump.age"
mv "$dir/$name.config.age.partial" "$dir/$name.config.age"

if [[ -n "$remote" ]]; then
  # The leading slash keeps both out of subdirectories: only what this script wrote is deleted.
  rclone copy --include "/$name.*" "$dir" "$remote"
  rclone delete --include "/criptenv-*.age" --min-age "${retention}d" "$remote"
else
  echo "WARNING: BACKUP_REMOTE is empty. This copy is lost together with this machine." >&2
fi
# After the new one is safe, never before: a broken backup must not eat the old ones.
find "$dir/" -maxdepth 1 -name 'criptenv-*.age' -mtime "+$retention" -delete

echo "Backup done: $name, database '$db_name', $users user(s) ($(du -ch "$dir/$name".*.age | tail -n 1 | cut -f1))"
ping ""
