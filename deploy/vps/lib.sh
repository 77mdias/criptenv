# Shared by the scripts in this directory. Source it, do not run it.

fail() {
  echo "ERROR: $*" >&2
  exit 1
}

# Read one value from .env without executing the file. Same reading as Docker Compose for what
# people really write: `export KEY=`, quotes, and a comment after the value.
read_env_var() {
  local key="$1"
  local line
  line="$(grep -E "^[[:space:]]*(export[[:space:]]+)?${key}=" .env | tail -n 1 || true)"
  line="${line#*=}"
  line="${line%$'\r'}"
  line="${line#"${line%%[![:space:]]*}"}"
  case "$line" in
    \"*) line="${line#\"}"; line="${line%%\"*}" ;;
    \'*) line="${line#\'}"; line="${line%%\'*}" ;;
    \#*) line="" ;;
    *)
      line="${line%%[[:space:]]#*}"
      line="${line%"${line##*[![:space:]]}"}"
      ;;
  esac
  printf '%s' "$line"
}

# The database the API really uses: DB_NAME only names the one the container creates, and an instance
# migrated from elsewhere can live in another.
api_database() {
  local rest
  rest="$(read_env_var DATABASE_URL)"
  rest="${rest##*@}"
  [[ "${rest%%[:/]*}" == postgres ]] || fail "DATABASE_URL does not point to the postgres service of this Compose."
  rest="${rest#*/}"
  rest="${rest%%\?*}"
  [[ -n "$rest" ]] || fail "DATABASE_URL has no database name."
  printf '%s' "$rest"
}
