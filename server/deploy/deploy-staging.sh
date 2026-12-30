#!/usr/bin/env bash

set -Eeuo pipefail

usage() {
  cat <<'EOF'
Usage: bash server/deploy/deploy-staging.sh [--check] [--yes] [--skip-backup]
       bash server/deploy/deploy-staging.sh --candidate VERSION [--check]

Deploy the latest fast-forwardable origin/main revision to BOOKPILE staging.

  --check  Validate the host, repository and Compose configuration only.
  --yes    Do not ask for interactive confirmation.
  --skip-backup
           Deploy without creating a pre-deployment backup. This removes the
           data-restoration safety net and should be exceptional.
  --help   Show this help.

The script must run from a clean main branch on the staging host. Unless
explicitly skipped, it creates a verified off-site backup. It then builds
commit-addressed images, runs migrations, recreates the application services
and verifies public and deep health.
EOF
}

original_arguments=("$@")
check_only=false
assume_yes=false
skip_backup=false
candidate=""

while [[ "$#" -gt 0 ]]; do
  case "$1" in
    --candidate)
      [[ -z "$candidate" && "${2:-}" =~ ^[0-9]{4}\.[0-9]{2}\.[0-9]{2}-[0-9a-f]{12}$ ]] || exit 2
      candidate="$2"
      shift
      ;;
    --check)
      check_only=true
      ;;
    --yes)
      assume_yes=true
      ;;
    --skip-backup)
      skip_backup=true
      ;;
    --help|-h)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
  shift
done

if [[ -n "$candidate" && ( "$assume_yes" == true || "$skip_backup" == true ) ]]; then
  echo "Candidates require interactive DEPLOY and verified backup." >&2
  exit 2
fi
script_directory="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
repository_root="$(cd -- "${script_directory}/../.." && pwd)"
environment_file="${BOOKPILE_DEPLOY_ENV_FILE:-${repository_root}/server/.env.staging}"
backup_environment_file="${BOOKPILE_DEPLOY_BACKUP_ENV_FILE:-${repository_root}/server/.env.staging.backup}"
compose_file="${repository_root}/server/compose.production.yaml"
lock_file="${BOOKPILE_DEPLOY_LOCK_FILE:-/tmp/bookpile-staging-deploy.lock}"
health_attempts="${BOOKPILE_DEPLOY_HEALTH_ATTEMPTS:-18}"
health_retry_delay_seconds="${BOOKPILE_DEPLOY_HEALTH_RETRY_DELAY_SECONDS:-5}"
health_request_timeout_seconds="${BOOKPILE_DEPLOY_HEALTH_REQUEST_TIMEOUT_SECONDS:-10}"

cd "${repository_root}"

for command_name in awk curl docker flock git grep mktemp sed stat; do
  if ! command -v "${command_name}" >/dev/null 2>&1; then
    echo "Required command is unavailable: ${command_name}" >&2
    exit 1
  fi
done

exec 9>"${lock_file}"
if ! flock -n 9; then
  echo "Another staging deployment is already running (${lock_file})." >&2
  exit 1
fi

if [[ ! -r "${environment_file}" || ! -w "${environment_file}" ]]; then
  echo "Staging environment file must be readable and writable: ${environment_file}" >&2
  exit 1
fi
if [[ ! -r "${backup_environment_file}" || ! -w "${backup_environment_file}" ]]; then
  echo "Backup environment file must be readable and writable: ${backup_environment_file}" >&2
  exit 1
fi
if ! [[ "${health_attempts}" =~ ^[1-9][0-9]*$ ]]; then
  echo "BOOKPILE_DEPLOY_HEALTH_ATTEMPTS must be a positive integer." >&2
  exit 1
fi
if ! [[ "${health_retry_delay_seconds}" =~ ^[0-9]+$ ]]; then
  echo "BOOKPILE_DEPLOY_HEALTH_RETRY_DELAY_SECONDS must be a non-negative integer." >&2
  exit 1
fi
if ! [[ "${health_request_timeout_seconds}" =~ ^[1-9][0-9]*$ ]]; then
  echo "BOOKPILE_DEPLOY_HEALTH_REQUEST_TIMEOUT_SECONDS must be a positive integer." >&2
  exit 1
fi

current_branch="$(git branch --show-current)"
if [[ "${current_branch}" != "main" ]]; then
  echo "Refusing to deploy branch '${current_branch}'. Switch to main first." >&2
  exit 1
fi
working_tree_status="$(git status --porcelain=v1 --untracked-files=all)"
if [[ -n "${working_tree_status}" ]]; then
  echo "Refusing to deploy a repository with tracked or untracked changes." >&2
  git status --short --untracked-files=all >&2
  exit 1
fi

echo "Fetching origin/main..."
git fetch --quiet origin main
read -r local_only remote_only < <(git rev-list --left-right --count main...origin/main)
if [[ "${local_only}" -ne 0 ]]; then
  echo "Local main contains commits absent from origin/main; refusing to deploy." >&2
  exit 1
fi
if [[ "${remote_only}" -ne 0 ]]; then
  if [[ -n "$candidate" ]]; then
    echo "Update and review main before candidate deployment." >&2
    exit 1
  fi
  echo "Fast-forwarding main by ${remote_only} commit(s)..."
  git merge --ff-only --quiet origin/main
  if [[ "${BOOKPILE_DEPLOY_REEXECUTED:-false}" != "true" ]]; then
    exec env BOOKPILE_DEPLOY_REEXECUTED=true \
      bash "${repository_root}/server/deploy/deploy-staging.sh" "${original_arguments[@]}"
  fi
fi

target_revision="$(git rev-parse HEAD)"
short_revision="$(git rev-parse --short=12 HEAD)"
api_image="bookpile-api:git-${short_revision}"
web_image="bookpile-web:git-${short_revision}"
backup_image="bookpile-backup:git-${short_revision}"
read_env_value() {
  local file="$1"
  local key="$2"
  awk -v key="${key}" '
    index($0, key "=") == 1 {
      value = substr($0, length(key) + 2)
      sub(/\r$/, "", value)
      print value
      exit
    }
  ' "${file}"
}

resolve_environment_path() {
  local value="$1"
  if [[ "${value}" = /* ]]; then
    printf '%s\n' "${value}"
  else
    printf '%s\n' "${repository_root}/server/${value}"
  fi
}

a3_enabled="$(read_env_value "${environment_file}" BOOKPILE_A3_DATABASE_ROLES_ENABLED)"
if [[ -n "$(read_env_value "${environment_file}" BOOKPILE_RUNTIME_ENV_FILE)" ]]; then
  echo "BOOKPILE_RUNTIME_ENV_FILE is deployment-controlled; remove it from ${environment_file}." >&2
  exit 1
fi
unset BOOKPILE_RUNTIME_ENV_FILE
if [[ "${a3_enabled}" == "true" ]]; then
  a3_runtime_reference="$(
    read_env_value "${environment_file}" BOOKPILE_A3_RUNTIME_ENV_FILE
  )"
  app_database_url="$(
    read_env_value "${environment_file}" BOOKPILE_SERVER_APP_DATABASE_URL
  )"
  migrator_database_url="$(
    read_env_value "${environment_file}" BOOKPILE_SERVER_MIGRATOR_DATABASE_URL
  )"
  if [[ -z "${a3_runtime_reference}" || -z "${app_database_url}" \
    || -z "${migrator_database_url}" \
    || "${app_database_url}" == "${migrator_database_url}" ]]; then
    echo "A3 requires a runtime env file and distinct app/migrator URLs." >&2
    exit 1
  fi
  BOOKPILE_RUNTIME_ENV_FILE="$(resolve_environment_path "${a3_runtime_reference}")"
  export BOOKPILE_RUNTIME_ENV_FILE
  if [[ ! -f "${BOOKPILE_RUNTIME_ENV_FILE}" \
    || -L "${BOOKPILE_RUNTIME_ENV_FILE}" \
    || ! -r "${BOOKPILE_RUNTIME_ENV_FILE}" \
    || "$(stat -c '%a' "${BOOKPILE_RUNTIME_ENV_FILE}")" != "600" ]]; then
    echo "A3 runtime environment must be a readable regular file with mode 0600." >&2
    exit 1
  fi
  runtime_database_url="$(
    read_env_value "${BOOKPILE_RUNTIME_ENV_FILE}" BOOKPILE_SERVER_DATABASE_URL
  )"
  if [[ "${runtime_database_url}" != "${app_database_url}" ]]; then
    echo "A3 runtime environment does not contain the reviewed app database URL." >&2
    exit 1
  fi
  if grep -Eq '^(BOOKPILE_POSTGRES_PASSWORD|BOOKPILE_SERVER_APP_DATABASE_URL|BOOKPILE_SERVER_MIGRATOR_DATABASE_URL|BOOKPILE_DATABASE_MIGRATOR_URL|BOOKPILE_DATABASE_.*_PASSWORD|BOOKPILE_RUNTIME_ENV_FILE)=' \
    "${BOOKPILE_RUNTIME_ENV_FILE}"; then
    echo "A3 runtime environment contains a deployment or privileged database secret." >&2
    exit 1
  fi
elif [[ -n "${a3_enabled}" && "${a3_enabled}" != "false" ]]; then
  echo "BOOKPILE_A3_DATABASE_ROLES_ENABLED must be exactly true or false." >&2
  exit 1
fi

compose=(docker compose --env-file "${environment_file}" -f "${compose_file}")

public_base_url="$(read_env_value "${environment_file}" BOOKPILE_SERVER_PUBLIC_BASE_URL)"
previous_revision="$(read_env_value "${environment_file}" BOOKPILE_SERVER_DEPLOYMENT_REVISION)"
if [[ -z "${public_base_url}" || "${public_base_url}" != https://* ]]; then
  echo "BOOKPILE_SERVER_PUBLIC_BASE_URL must be an HTTPS URL." >&2
  exit 1
fi

echo "Validating Compose configuration..."
"${compose[@]}" --profile operations config --quiet

echo "Current revision: ${previous_revision:-unknown}"
audit=false
if [[ -n "$candidate" ]]; then
  helper=/usr/local/libexec/bookpile-fetch-release.py
  cmp -s "$script_directory/fetch-release.py" "$helper" || {
    echo "Install the reviewed fetch helper first." >&2
    exit 1
  }
  fetch=(sudo /usr/bin/python3 -I -B "$helper" --deployment --version "$candidate")
  plan="$("${fetch[@]}")"
  read -r target_revision evidence migration extra <<<"$plan"
  [[ "$target_revision" =~ ^[0-9a-f]{40}$ && "$evidence" =~ ^sha256:[0-9a-f]{64}$ && -n "$migration" && -z "$extra" ]] || exit 1
  short_revision="${target_revision:0:12}"
  [[ "$candidate" == *-"$short_revision" && "$previous_revision" =~ ^[0-9a-f]{40}$ ]] || exit 1
  git merge-base --is-ancestor "$target_revision" HEAD
  git diff --quiet "$target_revision" HEAD -- server/compose.production.yaml
  unset BOOKPILE_API_IMAGE BOOKPILE_BACKUP_IMAGE BOOKPILE_WEB_IMAGE BOOKPILE_SERVER_DEPLOYMENT_REVISION
  audit_container="$("${compose[@]}" --profile administration ps -aq admin-audit)"
  if [[ -n "$audit_container" ]]; then
    running_audit="$("${compose[@]}" --profile administration ps -q admin-audit)"
    [[ "$running_audit" == "$audit_container" ]] || {
      echo "Resolve stopped audit service before deployment." >&2
      exit 1
    }
    audit=true
    "${compose[@]}" --profile administration config --quiet
  fi
  echo "Staging candidate: $candidate | migration: $migration | audit: $audit"
  echo "Evidence: $evidence"
fi
echo "Target revision:  ${target_revision}"
echo "Public origin:    ${public_base_url}"
if [[ "${skip_backup}" == "true" ]]; then
  echo "Pre-deploy backup: SKIPPED (explicit override)" >&2
else
  echo "Pre-deploy backup: required"
fi

if [[ "${check_only}" == "true" ]]; then
  echo "Staging deployment preflight passed. No deployment changes were made."
  exit 0
fi
if [[ "${previous_revision}" == "${target_revision}" ]]; then
  if [[ -n "$candidate" ]]; then
    echo "Revision already declared. Verify deployment marker and health before proceeding." >&2
    exit 1
  fi
  echo "Staging already declares revision ${target_revision}; nothing to deploy."
  exit 0
fi

if [[ -n "$candidate" ]]; then
  receipt="$("${fetch[@]}" --fetch)"
  [[ "${receipt%%$'\n'*}" == "$plan" ]] || exit 1
  read -r api_image web_image backup_image extra <<<"${receipt##*$'\n'}"
  [[ -z "$extra" ]] || exit 1
  for ref in "$api_image" "$web_image" "$backup_image"; do
    [[ "$ref" =~ ^ghcr\.io/ramafoz/bookpile-server@sha256:[0-9a-f]{64}$ ]] || exit 1
  done
  docker image inspect "$api_image" "$web_image" "$backup_image" >/dev/null
  echo "Three candidate images verified. No automatic rollback."
fi
if [[ "${assume_yes}" != "true" ]]; then
  if [[ ! -t 0 ]]; then
    echo "Interactive confirmation is unavailable; rerun with --yes." >&2
    exit 1
  fi
  expected_confirmation="DEPLOY"
  if [[ "${skip_backup}" == "true" ]]; then
    expected_confirmation="DEPLOY WITHOUT BACKUP"
  fi
  read -r -p "Deploy this revision to staging? Type ${expected_confirmation}: " confirmation
  if [[ "${confirmation}" != "${expected_confirmation}" ]]; then
    echo "Deployment cancelled."
    exit 1
  fi
fi

runtime_directory="${repository_root}/.bookpile-runtime/deployments"
mkdir -p "${runtime_directory}"
backup_log="$(mktemp "${runtime_directory}/backup.XXXXXX")"
check_log="$(mktemp "${runtime_directory}/check.XXXXXX")"
health_error_log="$(mktemp "${runtime_directory}/health-error.XXXXXX")"
saved_environment="${runtime_directory}/rollback-${short_revision}.env"
saved_backup_environment="${runtime_directory}/rollback-${short_revision}.backup.env"
if [[ -n "$candidate" ]]; then
  saved_environment="$(mktemp "$runtime_directory/rollback-$short_revision.XXXXXX.env")"
  saved_backup_environment="${saved_environment%.env}.backup.env"
fi
chmod 600 "${backup_log}" "${check_log}" "${health_error_log}"
cp -p "${environment_file}" "${saved_environment}"
cp -p "${backup_environment_file}" "${saved_backup_environment}"
chmod 600 "${saved_environment}" "${saved_backup_environment}"

configuration_changed=false
deployment_succeeded=false
application_recreation_started=false

restore_previous_application() {
  echo "Restoring the previous application configuration..." >&2
  cp -p "${saved_environment}" "${environment_file}"
  cp -p "${saved_backup_environment}" "${backup_environment_file}"
  if [[ "${application_recreation_started}" == "true" ]]; then
    "${compose[@]}" up -d --no-deps --force-recreate api email-worker web >&2 || true
  else
    echo "Application recreation had not started; existing containers were left untouched." >&2
  fi
  echo "Database migrations were not downgraded. Inspect service health and logs." >&2
}

cleanup() {
  local status="$?"
  trap - EXIT
  if [[ "${status}" -ne 0 ]]; then
    echo "Deployment failed with status ${status}." >&2
    if [[ "${configuration_changed}" == "true" && "${deployment_succeeded}" != "true" ]]; then
      if [[ -n "$candidate" ]]; then
        echo "Candidate interrupted. Preserve snapshots and review migration compatibility before manual recovery." >&2
        echo "Previous configuration: $saved_environment and $saved_backup_environment" >&2
        return "$status"
      fi
      restore_previous_application
    fi
  fi
  rm -f "${backup_log}" "${check_log}" "${health_error_log}"
  exit "${status}"
}
trap cleanup EXIT

if [[ "${skip_backup}" == "true" ]]; then
  backup_id="SKIPPED"
  echo "WARNING: Pre-deployment backup explicitly skipped." >&2
  echo "No point-in-time data restore will be available for this deployment." >&2
else
  echo "Creating and verifying the pre-deployment backup..."
  "${compose[@]}" --profile operations run --rm backup create 2>&1 | tee "${backup_log}"
  if ! grep -Eq '"verified"[[:space:]]*:[[:space:]]*true' "${backup_log}"; then
    echo "Backup command did not report a verified snapshot; refusing to continue." >&2
    exit 1
  fi
  backup_id="$(awk '
    match($0, /"backup_id"[[:space:]]*:[[:space:]]*"[^"]+"/) {
      value = substr($0, RSTART, RLENGTH)
      sub(/^.*"backup_id"[[:space:]]*:[[:space:]]*"/, "", value)
      sub(/"$/, "", value)
      latest = value
    }
    END { print latest }
  ' "${backup_log}")"
  if [[ -z "${backup_id}" ]]; then
    echo "Backup command did not report a backup_id; refusing to continue." >&2
    exit 1
  fi
fi

if [[ -z "$candidate" ]]; then
  echo "Building immutable images for ${short_revision}..."
  BOOKPILE_API_IMAGE="${api_image}" \
  BOOKPILE_WEB_IMAGE="${web_image}" \
  BOOKPILE_BACKUP_IMAGE="${backup_image}" \
    "${compose[@]}" --profile operations build api web backup
fi
docker image inspect "${api_image}" "${web_image}" "${backup_image}" >/dev/null

set_env_value() {
  local file="$1"
  local key="$2"
  local value="$3"
  local temporary
  temporary="$(mktemp "${file}.deploy-XXXXXX")"
  chmod --reference="${file}" "${temporary}"
  awk -v key="${key}" -v value="${value}" '
    BEGIN { replaced = 0 }
    index($0, key "=") == 1 {
      if (!replaced) {
        print key "=" value
        replaced = 1
      }
      next
    }
    { print }
    END {
      if (!replaced) print key "=" value
    }
  ' "${file}" >"${temporary}"
  mv -f "${temporary}" "${file}"
}

if [[ -n "$candidate" ]]; then
  configuration_changed=true
  export BOOKPILE_API_IMAGE="$api_image" BOOKPILE_WEB_IMAGE="$web_image" BOOKPILE_BACKUP_IMAGE="$backup_image"
  export BOOKPILE_SERVER_DEPLOYMENT_REVISION="$target_revision"
fi
set_env_value "${environment_file}" BOOKPILE_SERVER_DEPLOYMENT_REVISION "${target_revision}"
set_env_value "${environment_file}" BOOKPILE_API_IMAGE "${api_image}"
set_env_value "${environment_file}" BOOKPILE_WEB_IMAGE "${web_image}"
set_env_value "${environment_file}" BOOKPILE_BACKUP_IMAGE "${backup_image}"
set_env_value "${backup_environment_file}" BOOKPILE_SERVER_DEPLOYMENT_REVISION "${target_revision}"
configuration_changed=true

echo "Validating the release configuration..."
"${compose[@]}" --profile operations config --quiet

echo "Running explicit database migrations..."
"${compose[@]}" run --rm migrate

if grep -qx 'BOOKPILE_A3_DATABASE_ROLES_ENABLED=true' "${environment_file}"; then
  echo "Provisioning separate A3 database login roles..."
  "${compose[@]}" --profile administration run --rm database-role-provisioner
  echo "Verifying the least-privilege A3 application identity..."
  "${compose[@]}" run --rm --no-deps \
    --entrypoint /usr/local/bin/bookpile-database-role-check api
fi

echo "Migrating legacy Caddy access-log rolls..."
"${compose[@]}" run --rm --no-deps \
  --entrypoint /usr/local/bin/migrate-caddy-access-log-rolls web

echo "Recreating application services..."
application_recreation_started=true
if [[ -n "$candidate" ]]; then
  apps=(api email-worker web)
  if [[ "$audit" == true ]]; then
    apps+=(admin-audit)
  fi
  "${compose[@]}" --profile administration up -d --no-deps --force-recreate --no-build --pull never "${apps[@]}"
  for app in "${apps[@]}"; do
    expected="$api_image"
    if [[ "$app" == web ]]; then expected="$web_image"; fi
    id="$("${compose[@]}" --profile administration ps -q "$app")"
    [[ -n "$id" ]] || exit 1
    actual="$(docker inspect --format '{{.Image}} {{.State.Running}}' "$id")"
    wanted="$(docker image inspect --format '{{.Id}}' "$expected")"
    [[ -n "$wanted" && "$actual" == "$wanted true" ]] || exit 1
  done
else
  "${compose[@]}" up -d --no-deps --force-recreate api email-worker web
fi

wait_for_public_health() {
  local endpoint="$1"
  local expected_status="$2"
  local attempt response
  for ((attempt = 1; attempt <= health_attempts; attempt += 1)); do
    : >"${health_error_log}"
    if response="$(curl --fail --silent --show-error \
      --connect-timeout "${health_request_timeout_seconds}" \
      --max-time "${health_request_timeout_seconds}" \
      "${public_base_url}${endpoint}" 2>"${health_error_log}")"; then
      if [[ "${response}" == *"\"status\":\"${expected_status}\""* \
        && "${response}" == *"\"revision\":\"${target_revision}\""* ]]; then
        printf '%s\n' "${response}"
        return 0
      fi
      printf 'Public %s attempt %d/%d returned an unexpected payload: %s\n' \
        "${endpoint}" "${attempt}" "${health_attempts}" "${response}" >&2
    else
      printf 'Public %s attempt %d/%d could not connect: %s\n' \
        "${endpoint}" "${attempt}" "${health_attempts}" \
        "$(<"${health_error_log}")" >&2
    fi
    if [[ "${attempt}" -lt "${health_attempts}" ]]; then
      sleep "${health_retry_delay_seconds}"
    fi
  done
  return 1
}

show_public_health_diagnostics() {
  echo "Public health verification failed. Current service state:" >&2
  "${compose[@]}" ps >&2 || true
  echo "Recent application logs:" >&2
  "${compose[@]}" logs --since=5m --tail=100 api email-worker web >&2 || true
}

echo "Verifying public liveness and readiness..."
if ! live_response="$(wait_for_public_health /health/live alive)"; then
  show_public_health_diagnostics
  exit 1
fi
if ! ready_response="$(wait_for_public_health /health/ready ready)"; then
  show_public_health_diagnostics
  exit 1
fi
echo "Public liveness confirmed: ${live_response}"
echo "Public readiness confirmed: ${ready_response}"

echo "Running the deep operational check..."
"${compose[@]}" --profile operations run --rm maintenance \
  bookpile-maintenance check --deep 2>&1 | tee "${check_log}"
if ! grep -Eq '"healthy"[[:space:]]*:[[:space:]]*true' "${check_log}"; then
  echo "Deep operational check did not report healthy=true." >&2
  exit 1
fi

marker="$(mktemp "$runtime_directory/current.XXXXXX")"
printf '%s\n' \
  "revision=${target_revision}" \
  "candidate=$candidate" \
  "evidence=${evidence:-}" \
  "audit_recreated=$audit" \
  "deployed_at=$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
  "api_image=${api_image}" \
  "web_image=${web_image}" \
  "backup_image=${backup_image}" \
  "previous_revision=${previous_revision:-unknown}" \
  "pre_deployment_backup_id=${backup_id}" \
  "rollback_environment=${saved_environment}" \
  "rollback_backup_environment=${saved_backup_environment}" \
  >"$marker"
mv -f "$marker" "${runtime_directory}/staging-current"
deployment_succeeded=true

echo "Staging deployment completed successfully at ${target_revision}."
printf '%s\n' \
  "Recovery information:" \
  "  Previous revision: ${previous_revision:-unknown}" \
  "  Pre-deployment backup: ${backup_id}" \
  "  Application rollback snapshots:" \
  "    ${saved_environment}" \
  "    ${saved_backup_environment}" \
  "  Confirmed application rollback (does not downgrade database migrations):" \
  "    bash server/deploy/rollback-staging.sh" \
  "    The assistant displays both revisions and requires typing ROLLBACK."
if [[ "${skip_backup}" == "true" ]]; then
  echo "  No pre-deployment backup was created; data restoration is unavailable for this deployment." >&2
else
  echo "  Restore backup ${backup_id} only under the documented disaster-recovery procedure."
fi

