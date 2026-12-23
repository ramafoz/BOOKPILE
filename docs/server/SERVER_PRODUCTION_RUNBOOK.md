# BOOKPILE Server production rehearsal runbook

This is the provider-neutral procedure for rehearsals and the future staging
host. It is **not** permission to publish BOOKPILE yet: real-provider
acceptance, observability and the Spanish staging recovery drill remain gates.

## Package and boundaries

- `server/docker/api.Dockerfile` builds the API as unprivileged UID/GID 10001.
- `server/docker/web.Dockerfile` builds the Server SPA and runs Caddy without
  root privileges.
- `server/docker/Caddyfile` is the only public entry point: it terminates HTTPS,
  serves the SPA and proxies API/health traffic over a private network.
- `server/compose.production.yaml` connects PostgreSQL, one-shot migrations,
  API, email worker, web and an operations-profile backup job. PostgreSQL and
  FastAPI publish no host ports.
- `server/.env.production.example` names production settings but has no usable
  secrets. The accepted Phase 9F rehearsal instead uses
  `server/.env.staging.example` and `.env.staging.backup.example`, with isolated
  cookies, object prefixes and `https://staging.bookpile.gal`.

Application startup never migrates the schema implicitly. The separate
`migrate` service must succeed before the API starts.

## Targeted host inventory

Use the reviewed checkout on the host being surveyed, as the deployment
operator. This is a diagnostic procedure. It never approves a deployment.
The target selects expected paths only. Never infer host identity from
the Compose project name `bookpile-production`, shared by both environments.
Confirm the SSH destination independently. On staging, from the checkout root:

```bash
/usr/bin/python3 -I -B server/deploy/host-inventory.py --target staging
```

For the optional privileged pass, first authenticate with `sudo -v` in the
same terminal, then repeat with `--sudo`. Keep Python unprivileged. The
only elevated queries use non-interactive sudo for sshd -T, Fail2ban
status, nft list tables and, when unprivileged metadata is unavailable,
GNU stat on five fixed Healthchecks files (backup, maintenance, operations,
deep-check and capacity). Check regular files without following the final
symlink, owner and group root, mode 0600. Normal sudo authentication and audit records
may result. Do not grant passwordless access. No privileged Docker fallback,
provider calls, job execution, secret file reads or configuration writes.
Share only the inventory summary and fixed check rows. Never paste raw
command output or credentials. Production requires separate authorization.

| Area | Provisioning source and comparison boundary |
|---|---|
| Base | `provision-ubuntu-host.sh` expects Ubuntu 24.04 and an existing operator. It installs Git, curl, certificates, GnuPG, unattended upgrades and the Docker stack, enables Docker and unattended upgrades and grants Docker group access. Verify host Python, SSH and the operator separately. |
| Application | Compose supplies PostgreSQL, API, mail worker, Caddy/web and the separate administration profile. Check running services and published bindings. Migration, maintenance, backup, verifier and role provisioning are jobs. They need no permanent running container. Python application dependencies, PostgreSQL backup clients and the frontend build belong in images. |
| Host integration | Compare operator-owned private files, root-installed helpers, monitoring files, audit runtime directory and tmpfiles rule, console socket, console health directory, journal policy file and UID 10001 Caddy logs against the [operations runbook](SERVER_OPERATIONS_AND_SECURITY.md). Separate edge installers handle Fail2ban and nftables. |
| Scheduling | Compare all nine timer templates under `server/deploy/systemd` with effective loaded timers, calendar, persistence, service target, checkout and direct Compose environment arguments where applicable. Templates mix checkout paths and environment names. Review differences before reusing them. |
| Host services | Count failed `bookpile-*` units, including individual socket service instances, without printing identifiers. For both APT timers check enabled and active state, matching service and a scheduled next run. This does not establish package selection or installation. |

Use `OK` for the named check only. Package versions are abbreviated numeric
upstream versions, not patch attestations. `MISSING` means an expected path,
unit or running container was not found. `UNKNOWN` covers missing permission,
query failures or unavailable execution history. `REVIEW` flags a mismatch
or failed/stale job. `PENDING` means a matching active timer has yet to reach
its first scheduled slot since boot, with no current-boot trigger or result.
Exit codes are 0 for all OK, 1 for review or missing items, 2 for unknown
or pending checks without other findings and 3 for unsupported or incomplete execution.
Do not automatically repair differences. Record environment, approved
revision, date and redacted exceptions separately from template expectations.

Recent success uses the last available main-process exit on this boot
(35 minutes for quarter-hour jobs, 130 minutes for hourly, 26 hours for
daily). These are diagnostic allowances. A restart can clear history.
For an inactive job with zero exit timestamp, compare systemd's first
calendar slot after boot with the next slot now. If the first slot has
passed and no result is available, retain `UNKNOWN`, including during
randomized delay. Never run a job merely to clear an inventory status.
Service results cannot verify backup contents or external delivery.
Review SSH Match overrides, external firewall and reachability, actual
enforcement, effective retention, provider isolation, image digests and
restore evidence separately. A listed jail mode describes observed
configuration only. No package census or comparison of secret values.

### Staging inventory and restart 2026-12-23

Operator evidence from inventory revision `339b7bf` (#238), with the
application still serving `55ae7bd`. The checkout advanced independently.
These counts use the original 99 checks, before adding APT and failed units.

| Observation | OK | Review | Missing | Unknown |
|---|---:|---:|---:|---:|
| Before restart, unprivileged | 84 | 1 | 0 | 14 |
| Before restart, privileged | 93 | 1 | 0 | 5 |
| After restart, privileged | 87 | 0 | 0 | 12 |

Before restart, separate privileged metadata checks confirmed all five
Healthchecks files were regular, root:root, 0600. The remaining review
was Ubuntu's restart request. All nine timers had recent successes.
The daily backup service exited successfully at 02:24 UTC. Five failed
console evidence instances dated 2026-12-12 were followed by four
successful completions and no further failures in the queried journal
after 20:35 UTC that day. Their cause remains undetermined.

After the authorized restart, Ubuntu 24.04 booted kernel 6.8.0-155-generic
instead of 6.8.0-151-generic. SSH reconnected, no restart was requested
and systemd listed zero failed units. The five permanent containers
returned automatically. Database and API were healthy. The migration
container remained exited successfully. Public HTTPS liveness and readiness
reported the deployed revision, including ready database and private objects.
Audit directory and console socket metadata matched. SSH checks passed,
four Fail2ban jails reported enforce mode and the BOOKPILE nftables table
was present. This does not demonstrate external firewall behavior.

All nine timers remained enabled, active and on schedule. Backup status
and operations checks had recent success. The other seven lacked a recent
result at observation time (backup, deep check, maintenance, capacity,
defensive metrics, audit verifier and audit retention). The other five
unknowns were the protected monitoring files verified before restart only.

The unattended upgrade dry run selected liberror-perl, libheif1 and
libheif-plugin-aomdec/aomenc. Both APT timers listed next runs, with
apt-daily-upgrade scheduled around 06:57 UTC on 2026-12-24. This was
selection evidence only. For follow-up compare installed versions against
the selected liberror-perl 0.17029-2ubuntu0.1 and libheif packages
1.17.6-1ubuntu4.12 or later, check the automatic job outcome and repeat
the privileged inventory after scheduled runs. Keep deployment and
inventory revisions distinct when recording the result.

## One-time host preparation

Install Git and a current Docker Engine with its Compose plugin. On the accepted
Ubuntu 24.04 host, the reviewed idempotent installer adds Docker's official apt
repository and grants the invoking administrator access to the Docker socket:

```bash
sudo bash server/deploy/provision-ubuntu-host.sh
```

Reconnect after it completes so the new group membership takes effect. The
Docker group is root-equivalent and is limited to the trusted host operator.
Then check out the exact approved revision and create the private configuration:

```bash
cp server/.env.production.example server/.env.production
chmod 600 server/.env.production
```

Replace every example value. Separately copy `.env.backup.example` to
`.env.backup`, mode `600`; API services never receive those secrets. Set the deployment revision to the exact commit;
use the final HTTPS origin and bare allowed hostname; create independent random
secrets of at least 32 characters; and use one new PostgreSQL password in both
the Compose variable and encoded database URL. Never reuse development,
staging or test credentials. Keep API documentation disabled and secure cookies
enabled. `openssl rand -hex 32` creates URL-safe secrets. The real env file is
ignored by Git and must also be protected and backed up as a secret.

For Phase 9F use the staging pair instead:

```bash
cp server/.env.staging.example server/.env.staging
cp server/.env.staging.backup.example server/.env.staging.backup
chmod 600 server/.env.staging server/.env.staging.backup
```

The staging file selects both paths for Compose. In every command below replace
`server/.env.production` with `server/.env.staging`. Never copy staging secrets
into the later production files. The completed initial staging acceptance is
preserved in the historical
[`SERVER_STAGING_PROVISIONING_CHECKLIST.md`](../old/SERVER_STAGING_PROVISIONING_CHECKLIST.md);
use `SERVER_OPERATIONS_AND_SECURITY.md` and the master work plan for current
operations and gates.

Before certificate issuance, point DNS at the host and allow inbound TCP 80/443
only. Never publish 5432 or 8100.

Install and enable the reviewed timers under `server/deploy/systemd` after
following `SERVER_OPERATIONS_AND_SECURITY.md`. Connect failed units to the
selected alert route; timers without observed failures are not monitoring.

## Preflight and build

Run from the repository root:

```bash
docker compose --env-file server/.env.production \
  -f server/compose.production.yaml config --quiet
docker compose --env-file server/.env.production \
  -f server/compose.production.yaml build api web
```

Preflight must fail if a required value is absent. A later pipeline may select
immutable registry tags through `BOOKPILE_API_IMAGE` and `BOOKPILE_WEB_IMAGE`.

## Backup, migrate and start

For an existing environment, first create and verify the Phase 9D database and
object backup according to `SERVER_OPERATIONAL_BACKUP.md`.

```bash
docker compose --env-file server/.env.production \
  -f server/compose.production.yaml up -d db
docker compose --env-file server/.env.production \
  -f server/compose.production.yaml run --rm migrate
docker compose --env-file server/.env.production \
  -f server/compose.production.yaml up -d api email-worker web
```

Use the newly built or immutable release image for the explicit migration.
Do not restart a previously exited `migrate` container after retagging a mutable
image: it may contain an older migration graph. Recreate the one-shot container
or keep using `run --rm migrate`. When only an existing email worker needs an
operational restart, use `docker compose up -d --no-deps email-worker` (or
`docker start` for the exact stopped container) so Compose does not start the
one-shot migration dependency again.

The API remains unready until PostgreSQL and the configured private-object
adapter both answer. Caddy waits for API readiness.

### Optional SSH continuity improvements

These are non-blocking proposals. Neither authorizes a host change or
adds a private-beta release requirement.

**I2 — Detect lost connections.** On 2026-12-23 the operator reported a
staging disconnect while the server still showed an established TCP socket
for the authenticated session. The reset logged before authentication
belonged to a different connection. The cause remains unknown.

The travel laptop's staging alias includes a shared client configuration
on the operator's portable volume containing only `ServerAliveInterval 30`
and `ServerAliveCountMax 3`. Local `ssh -G bookpile-staging` verification
confirmed the effective settings without a connection. Each additional
device needs its own alias, identity and trusted host verification. Include
the protected file inside that alias only after verifying the mounted
volume and file contents. Keep TCP keepalives enabled.

For each host, evaluate `ClientAliveInterval 30` and
`ClientAliveCountMax 3` during reproducible provisioning. Check effective
settings before proposing any change. An unresponsive peer would normally
be detected in about 90 seconds. A responsive idle shell can stay open.
Client probes alone cannot retire a stale session at the server after
the client disappears.

**I3 — Survive a terminal disconnect.** Keepalives cannot guarantee that
the current foreground deployment survives loss of SSH. Evaluate running
the confirmed operation independently of the terminal, with a way to
reconnect and inspect sanitized progress and final status by revision.
Preserve interactive `DEPLOY` confirmation, single-deployment locking,
verified backup, health checks and existing recovery authorization rules.
If a connection drops, establish the operation's status before retrying.
Disconnection alone does not justify a rollback or data restoration.

### Guarded staging deployment

After the automation has itself reached `main` on the staging host, subsequent
fast-forward deployments can use the reviewed wrapper from the repository root:

```bash
bash server/deploy/deploy-staging.sh --check
bash server/deploy/deploy-staging.sh
```

The first command performs a non-deploying preflight. The second requires a
local `main` with no tracked or untracked files, fetches and fast-forwards it,
displays the current and target revisions, and requires the operator to type
`DEPLOY`. It then:

1. creates a verified off-site database-and-object backup;
2. builds API, web and backup images tagged with the exact Git commit;
3. records those immutable image names and the revision in the private staging
   environment files;
4. runs the one-shot migration explicitly;
5. recreates API, email worker and web without touching PostgreSQL volumes;
6. waits for liveness and readiness to return both the expected status and the
   exact target revision; and
7. requires the deep operational check to report healthy.

Public health verification makes 18 explicit attempts by default, five seconds
apart, with a ten-second timeout per request. Temporary connection errors and
unexpected payloads are numbered in the output. If the service never becomes
ready, the deployment fails and prints Compose service state plus the latest
API, email-worker and web logs. The limits can be adjusted for an exceptional
host with `BOOKPILE_DEPLOY_HEALTH_ATTEMPTS`,
`BOOKPILE_DEPLOY_HEALTH_RETRY_DELAY_SECONDS` and
`BOOKPILE_DEPLOY_HEALTH_REQUEST_TIMEOUT_SECONDS`.

Only a trusted interactive host operator should use `--yes`; it suppresses the
confirmation but none of the safety gates. The script uses `flock` to reject
concurrent deployments. If a failure happens after the private environment is
changed, it restores the previous image configuration and recreates the prior
application services. It deliberately never downgrades the database. A failed
migration or an application/schema incompatibility therefore still requires
operator review of the logs and the migration-specific recovery procedure.

After a successful deployment, the script records the previous revision, the
pre-deployment backup ID, immutable image tags and protected copies of both
previous environment files under `.bookpile-runtime/deployments`. It prints
the exact commands needed to restore that application configuration. Those
commands roll back images and settings only: they never reverse a migration.
Restoring the data backup remains a separate disaster-recovery operation.

For an exceptional staging change where a fresh recovery point is deliberately
unnecessary, the operator may run:

```bash
bash server/deploy/deploy-staging.sh --skip-backup
```

This keeps the clean-tree, immutable-image, migration, public-health and deep
health gates, but skips creation of the pre-deployment snapshot. The script
prints a prominent warning and records `pre_deployment_backup_id=SKIPPED`.
Interactive use requires the distinct confirmation `DEPLOY WITHOUT BACKUP`.
Application rollback remains available, but there is no point-in-time data
restore for that deployment. Do not use this option for production, schema
changes, destructive operations or any deployment whose data cannot be safely
recreated.

The script does not receive secrets as arguments, emit environment files, run
from arbitrary branches, accept a non-fast-forward history or deploy directly
from GitHub. Production remains a separate future workflow with independent
configuration, credentials, approval and monitoring.

The clean-worktree check explicitly enables recursive untracked-file reporting,
so host-level Git configuration cannot hide additions from the commit-addressed
build. Private `server/.env.*` files are also excluded from the Docker build
context; Compose reads them from the host only at configuration/runtime.

## Verification

```bash
curl --fail --silent https://books.example.com/health/live
curl --fail --silent https://books.example.com/health/ready
docker compose --env-file server/.env.production \
  -f server/compose.production.yaml ps
docker compose --env-file server/.env.production \
  -f server/compose.production.yaml logs --tail=100 api web
```

Replace the example host. Liveness proves the API process responds; readiness
also proves database and private-object access. Responses identify the deployed
revision. Request logs use generated IDs and route templates while omitting
queries, tokens, IP addresses and library data.

Then perform a staging smoke path: sign in, open a test-owned library, read a
private cover, make one reversible test write and confirm its audit event. Do
not use production member data for smoke tests.

On a new invitation-only installation, create the initial single-use account
invitation from the trusted host. The command prints the raw registration URL
once; do not put it in logs, issues or chat:

```bash
docker compose --env-file server/.env.staging \
  -f server/compose.production.yaml run --rm --no-deps \
  api bookpile-account-invitations create
```

Only a host operator with Docker access can run this bootstrap command. The
database stores only the token hash, and the resulting account owns no library
until it creates one through the normal UI.

## Rollback and stop

Application rollback selects the previous approved immutable API/web tags and
restarts those services. Do not downgrade the database merely to roll back an
application image. Schema downgrade is a separate decision requiring a verified
backup and migration-specific data-loss review.

```bash
docker compose --env-file server/.env.production \
  -f server/compose.production.yaml up -d api web
docker compose --env-file server/.env.production \
  -f server/compose.production.yaml stop
```

Never use `down -v`: named volumes contain the database, private objects and TLS
state. Total-host-loss recovery remains unproven until the Phase 9F off-site
restore drill.

## Phase 9A local evidence

- Hosted startup rejects unsafe secrets, cookies, origins, documentation,
  trusted hosts and databases.
- Health boundaries, defensive headers and redacted logs are tested.
- 133 Local and 176 Server isolated tests pass.
- The full migration/concurrency gate passes on disposable PostgreSQL 17.
- 11 Local and 30 Server frontend tests, lint and both builds pass.
- Compose and Caddy validate; both pinned images build and declare
  unprivileged runtime users.
