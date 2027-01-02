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
GNU stat on eleven fixed Healthchecks files (five operational, two audit
and four defensive) and the evidence key. Check regular files without following the final
symlink, owner and group root, mode 0600. Normal sudo authentication and audit records
may result. Do not grant passwordless access. No privileged Docker fallback,
provider calls, job execution, secret file reads or configuration writes.
Share only the inventory summary and fixed check rows. Never paste raw
command output or credentials. Production requires separate authorization.

| Area | Provisioning source and comparison boundary |
|---|---|
| Base | `provision-ubuntu-host.sh` requires Ubuntu 24.04, system Python and an existing trusted operator. See [host preparation](#one-time-host-preparation) for planning and first-install behavior. Verify SSH separately. |
| Application | Compose supplies PostgreSQL, API, mail worker, Caddy/web and the separate administration profile. Check running services and published bindings. Migration, maintenance, backup, verifier and role provisioning are jobs. They need no permanent running container. Python application dependencies, PostgreSQL backup clients and the frontend build belong in images. |
| Host integration | Compare operator-owned private files, root-installed helpers, monitoring files, audit runtime directory and tmpfiles rule, console socket, console health directory, journal policy file and UID 10001 Caddy logs against the [operations runbook](SERVER_OPERATIONS_AND_SECURITY.md). Use the separate [bound host edge phase](SERVER_OPERATIONS_AND_SECURITY.md#bound-host-edge-phase) for Fail2ban and nftables after deployment generates defensive events. Timer activation does not enable blocking. |
| Scheduling | Compare all nine timer templates under `server/deploy/systemd` with effective loaded timers, calendar, persistence, service target, checkout and direct Compose environment arguments where applicable. Use the rendered units for the target. Staging also accepts the original local-time calendars on a UTC host. |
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
apt-daily-upgrade scheduled around 06:57 UTC on 2026-12-24. The dry
run established selection only.

### Staging follow-up 2026-12-24

The operator advanced only the staging checkout to `7aa4a4b` (#239).
The application remained at `55ae7bd`. No provisioning or deployment ran.

The privileged inventory returned 102 OK and zero REVIEW, MISSING, UNKNOWN
or PENDING. All nine timers matched their schedules and their services
reported recent success after boot. All five protected monitoring files
passed metadata checks. Both APT timers passed and there were zero failed
BOOKPILE units. No restart was requested. File checks do not establish
delivery to external monitors.

The unattended upgrade log recorded selection at 06:57:54 UTC and successful
installation at 06:58:04 UTC. The automatic service exited with status 0.
The package database confirmed `liberror-perl` at `0.17029-2ubuntu0.1` and
`libheif1`, `libheif-plugin-aomdec` and `libheif-plugin-aomenc` at
`1.17.6-1ubuntu4.12`.

Sentry showed one handled email worker database connection error in the
30-day issue view, at 17:14:14 UTC on December 23, with no recurrence
at review on December 24. Timing is consistent with the authorized restart.
The worker was running with zero reported restarts and a start time of
17:14:38 UTC on December 23. The December 24 outbox report at 17:15:17 UTC
showed ready with zero failed and zero overdue messages. The 17:30:07 UTC
check also succeeded with both counters at zero, verified one minute later
against the host clock. The operator authorized resolution and Sentry
confirmed the issue was resolved.

## One-time host preparation

Use one reviewed installer for both environments. Before any real use, inspect
the VPS independently, confirm the SSH destination and provider recovery
access, and obtain explicit authorization for that host and operation.
Use a trusted, verified copy of the approved revision including the Python
helpers, inventory, tmpfiles policy and tracked example files. Keep it separate from an
empty destination on first install. Never run privileged code from an
untrusted or shared writable checkout. The installer does not fetch the
repository or install Ubuntu. It requires Noble, system Python 3, sudo,
a working package database and a trusted existing Linux login with a
standard home. The Linux operator is independent of application accounts.

The following staging examples use the current trusted login. Run each
step separately. Use the explicit target `production` only on a separately
authorized production host. Omitting the mode selects inspection. Inspection
and planning perform local read-only checks without updating APT or
contacting providers. A blocking difference stops the scan at the first
discrepancy. Resolve it separately before repeating.

```bash
sudo bash server/deploy/provision-ubuntu-host.sh --target staging --operator "$(id -un)" --inspect
```

```bash
sudo bash server/deploy/provision-ubuntu-host.sh --target staging --operator "$(id -un)" --plan
```

| Resource | First-install behavior |
|---|---|
| Identity | Create root-only `/etc/bookpile/host-environment` (0600) after confirming the independently verified hostname and typing `PROVISION STAGING` or `PROVISION PRODUCTION`. A conflicting marker or opposite checkout blocks the plan. |
| Checkout | Preserve staging at the operator's `~/b`. Use `/opt/bookpile` for production. Create missing directories as the operator (0750). Existing checkout and home must be owned by the operator without group or other write access. |
| Private settings | Create root-only `/etc/bookpile` and `templates` (0700), with target-specific and shared example files (0600). Existing live settings remain untouched. Generate no credentials. |
| Host integration | Prepare Caddy logs and audit runtime directories as 10001:10001 (0700), the audit tmpfiles rule and root-owned console health directory. Reserve the empty console group at GID 10001 and create the root-owned console runtime directory (0755) and boot policy before Docker mounts it. Socket activation, timer installation, SSH changes, firewall and alert configuration are separate. |
| Packages | Install missing certificates, curl, Git, GnuPG and unattended upgrades. For a fresh Docker installation add the official Ubuntu key and signed APT source, Engine, CLI, containerd, Buildx and Compose. Enable newly installed services. Grant root-equivalent Docker access only to the explicitly selected trusted operator on fresh installation. |

Review the listed actions before authorized application. On an existing
host, partial or conflicting Docker packages, inactive required services,
missing Docker access or unsafe permissions require independent review.
Do not grant extra privileges or overwrite files merely to pass inspection.
The plan lists requested packages. Exact dependencies depend on repository
state during application. Package installation can start services. The
installer simulates APT transactions before installing and rejects planned
removals and upgrades of installed packages.

```bash
sudo bash server/deploy/provision-ubuntu-host.sh --target staging --operator "$(id -un)" --apply
```

Application rechecks the plan after interactive confirmation. Existing
matching resources are kept. Installation is not atomic. After interruption,
inspect again and review any partial state before separately authorizing
correction. Never remove a marker to bypass a mismatch. After a successful
change the installer rechecks the foundation and Docker commands. Reconnect
for new group membership and run the [inventory](#targeted-host-inventory).
An empty host will still lack application services and secrets.

Keep monitoring and encrypted daily backups in both environments with
independent credentials and checks. Reserve the external availability
monitor for production as specified in [ADR 0019](../adr/0019-server-private-beta-architecture.md).

### SSH and provider firewall

Use the same trusted Linux operator name with independent keys and local
aliases `bookpile-staging` and `bookpile-produccion`. Keep private keys off
the VPS and GitHub. Verify the destination and host key independently and
label the shell with the environment. The Linux operator is independent
of the reserved application administrator. Never infer access from a
matching login name.

#### Manual IONOS checks

1. Confirm the selected VPS and attached firewall policy, provider MFA
   and working recovery console. Review the existing rules before obtaining
   separate authorization for any provider change. Use a dedicated policy
   so staging is unaffected.
2. Keep TCP 22 reachable for roaming operators. Limit incoming web traffic
   to TCP 80 and 443 when needed. Deny other inbound traffic, including
   direct database and internal API ports. Serve the login page directly
   over HTTPS. Verify anonymous denial of private data and administrative
   access from an independent browser. Do not rely on UFW to
   filter Docker publications.
3. Check provider IPv6 allocation, host global IPv6 addresses and DNS
   separately. The beta has no public IPv6 or AAAA record. Stop for review
   on a mismatch. The sanitized inventory checks global addresses and TCP
   listeners. It cannot certify external filtering or DNS.
4. Keep a working session open. After any authorized change, verify a
   separate SSH login and intended web access from outside the VPS.
   Record only target, revision, date and aggregate results. Never paste
   addresses, keys, provider screenshots or raw SSH diagnostics.

#### Operator-confirmed SSH phase

Use the reviewed installer with `provision_ssh.py` after foundation binding.
Do not bind a legacy host for this phase. Keep the existing session open.
Test provider console access and open a **second independent connection**
using the target's key, without multiplexing or password fallback. Verify
`sudo` there and keep that session open too. Stop if either check fails.
The installer relies on the operator to attest these checks.

After separate authorization, from the trusted installer tree on the
verified host, select the exact environment. This example uses staging
syntax for a newly bound host. Never apply it to an existing installation
as an adoption shortcut.

```bash
sudo bash server/deploy/provision-ubuntu-host.sh --phase ssh --target staging --operator "$(id -un)" --inspect
```

Use `--plan` to repeat the read-only preview. Expect an active standard
Ubuntu `ssh.service`, port 22, existing public-key support and the default
first Include. Conditional rules, nested includes, custom authentication
chains, earlier snippets and conflicting managed files require review.
The preview checks syntax and effective options with `sshd -t` and
`sshd -T`. It never displays configuration contents. The existing operator
must invoke sudo directly.

Only after approval for this specific host, replace `--inspect` with
`--apply`. Confirm `CONSOLE`, `KEY SUDO` and `SSH STAGING` or
`SSH PRODUCTION` only after completing the independent checks above.
The installer rechecks the plan and publishes a complete root-owned
`/etc/ssh/sshd_config.d/00-bookpile.conf` exclusively (0644). It requires
public-key authentication and disallows password, keyboard-interactive and
direct root login. Existing keys, other snippets, SSH port, provider rules,
UFW and Fail2ban are left alone. Review the
[Ubuntu OpenSSH guidance](https://ubuntu.com/server/docs/how-to/security/openssh-server/)
for configuration precedence.

The on-disk configuration is checked again before reloading `ssh.service`.
After a successful reload and recheck, the installer records completion in
`/etc/bookpile/ssh-reloaded` (0600). A matching policy or record does not
prove remote login. Confirm another fresh key-only login and sudo before
closing either original session. Record this separately from simulation.

If interrupted or verification fails, preserve both sessions. The snippet
may already be on disk and affect a later service start even if reload was
withheld. Inspect the active service and disk state independently. Use the
verified console if needed. A matching managed snippet without a completion
record requires fresh approval and confirmations for a retry. Never restart,
remove access or automatically revert files as a recovery shortcut.

### Inactive host components

Use the same trusted, reviewed source tree as the foundation, including
`server/deploy/` and `server/src/bookpile_server/console_health.py`.
The default phase remains `foundation`. The separate `components` phase
requires the matching permanent marker, checkout and foundation layout.
Never bind an existing host just to compare it. For an unbound staging host,
use the [read-only inventory](#targeted-host-inventory) first. Compare
existing files independently before authorizing any changes.

After host-specific approval, inspect and preview from the trusted tree.
These examples target staging. For production select `--target production`
only after independently verifying the destination.

```bash
sudo bash server/deploy/provision-ubuntu-host.sh --phase components --target staging --operator "$(id -un)" --inspect
```

```bash
sudo bash server/deploy/provision-ubuntu-host.sh --phase components --target staging --operator "$(id -un)" --plan
```

For a separately authorized installation, replace `--plan` with `--apply`
and type `COMPONENTS STAGING` or `COMPONENTS PRODUCTION` at the terminal.
The installer rechecks the plan before writing. It creates missing files
exclusively and retains exact matches. A conflicting file, unsafe parent,
unexpected unit-specific override or active/enabled BOOKPILE installation
requiring changes stops the installation for review. Do not disable running
jobs or remove custom settings to make the plan pass. Installation is not
atomic. After interruption inspect again, preserve partial files and review
differences before any authorized retry.

| Root-owned files | Installation |
|---|---|
| 9 helpers, 0755 | Audit bridge and verifier, defensive collector and alerts, capacity check, health publisher, evidence handler, bounded access command and validator under `/usr/local`. |
| 20 units, 0644 | Nine service/timer pairs and the console evidence socket and service template under `/etc/systemd/system`. |
| 5 drop-ins, 0644 | Success signals for backup creation, maintenance, operations, deep checks and capacity. |
| 1 journal policy, 0644 | Retention settings under `/etc/systemd/journald.conf.d`. A later journal start or restart can pick up the policy. |

The installer leaves service activation, daemon reloads, package changes,
group creation, firewall rules and secrets alone. It does not start Docker
jobs or contact monitors. A successful file check does not establish service
readiness. Compare the inventory with the intended phase. Inactive timers,
missing private files and an absent socket are expected before activation.

| Daily timer (UTC) | Staging | Production |
|---|---|---|
| Backup | 02:17 | 07:17 |
| Audit retention | 03:37 | 08:37 |
| Deep check | 04:05 | 09:05 |

Production shifts the daily start times by five hours, preserving the
relative spacing and existing jitter. This reduces simultaneous load but
does not guarantee that long jobs finish before the next start. Keep the
hourly and quarter-hourly frequencies. Match external schedules and grace
periods to each environment before activation.

The staging checkout uses the selected operator's home plus `/b`, with
`.env.staging`, `.env.staging.runtime` and `.env.staging.backup` under
`server/`. Production uses `/opt/bookpile`, `.env.production`,
`.env.production.runtime` and `.env.backup`. Configure the separate audit
files and isolated provider credentials through the existing private setup.

Before separately authorized group activation, verify the approved checkout,
Compose images, database, private settings, audit writer, dedicated socket
group 10001, evidence key, monitor configuration and provider quotas.
Follow the [operations procedures](SERVER_OPERATIONS_AND_SECURITY.md)
and [evidence access policy](../LOG_RETENTION_AND_INVESTIGATION_POLICY.md).
Do not enable timers as an installation test. Persistent timers may run
missed jobs immediately. Use the separate [activation phase](#controlled-host-activation) only after deployment.

### Controlled host activation

**Order:** prepare the foundation and inactive components, configure secrets,
deploy the approved application separately, then inspect activation. A host
with an existing server checkout or BOOKPILE units and no environment marker
requires a separate adoption review. Keep using the read-only inventory on
such hosts. Do not copy markers, activation records or secrets between hosts.

The foundation reserves the dedicated empty `bookpile-console-evidence`
group (GID 10001) only when free. It rejects conflicting groups, members
and host accounts using UID or primary GID 10001. The socket directory
`/run/bookpile-console-evidence` must exist before the first deployment.
The tmpfiles rule recreates it on boot. The API mounts that directory
read-only. Socket activation leaves the application feature setting alone.

Use the reviewed installer source, including `activate_host.py` and
`host-inventory.py`. The examples show staging syntax for a newly prepared
host. Use the independently verified target and obtain separate operator
authorization for each real operation.

```bash
sudo bash server/deploy/provision-ubuntu-host.sh --phase activation --target staging --operator "$(id -un)" --inspect
```

```bash
sudo bash server/deploy/provision-ubuntu-host.sh --phase activation --target staging --operator "$(id -un)" --plan
```

Both modes check the existing foundation, exact component files and loaded
systemd definitions, including service overrides and timer calendars.
The complete set of private files is mandatory. The installer checks metadata
and nonzero sizes, including eleven monitoring configurations and a minimum
32-byte evidence key. Compose resolves configuration as the operator for
local image inspection. No private contents or image references are printed.
Check provider permissions, quotas, destinations and delivery separately.

The five permanent containers must match the checkout. The installer checks
the audit socket, API bind mount and Docker health, including the configured
API readiness probe for database and private objects. This uses the latest
Docker health state. It does not force a backup, send a test message, fetch
an image or exercise external monitors. A fresh deployment may need time
before all checks pass.

**Activation has immediate operational consequences.** With explicit
authorization replace `--plan` with `--apply`. Review the listed operations
and type `ACTIVATE STAGING` or `ACTIVATE PRODUCTION`. The installer rechecks
the plan, reloads systemd definitions and verifies the loaded state again.
This reload is host-wide. Avoid concurrent service changes. It records
the start under `/etc/bookpile/activation-started` (root-only, 0600), then
enables and starts the socket before the nine timers. Persistent timers
can trigger real maintenance, retention, backup or alerts immediately.
Only timers and the socket are targeted. No service is invoked directly.

On interruption, leave running units and the activation record intact.
Inspect again. If a unit failed, the environment changed or an unexpected
override exists, investigate before retrying. An enabled or running unit
without the matching record requires separate review. A new approved apply
and confirmation resume remaining work, including enabled but inactive
units. A matching active installation needs no changes. Never disable a
timer automatically or interrupt an in-flight job to undo partial activation.

Verify activation separately from job outcomes. Re-run the
[host inventory](#targeted-host-inventory) after the scheduled windows.
Record current-boot successes and review any failed, missing or overdue
results. Do not run all nine services as a smoke test.

### Separate application configuration

The private phase is an offline, first-install tool for a **new production**
host only. It never adopts staging or existing configuration. Finish the
foundation, verify the production marker and the reviewed operator checkout
at `/opt/bookpile`, and prepare the inactive components first. Run the same
reviewed installer revision throughout preparation. Use the trusted operator
login with sudo, a private interactive terminal and no session recording.
Never paste answers, environment files, resolved Compose output or hashes
into tickets, chat or logs.

From the reviewed checkout, inspect without entering any values:

```bash
sudo bash server/deploy/provision-ubuntu-host.sh --phase private --target production --operator "$(id -un)" --plan
```

The default inspection and plan verify completed blocks and list outstanding
files. A partial count is **not** readiness. No database, Docker or provider
operation runs. After explicit authorization to create private configuration,
replace `--plan` with `--apply` and confirm `CONFIGURE PRODUCTION`. The
assistant hides all values and refuses an echoing fallback. Cancel with Ctrl+C
if unsure. There is no overwrite, adoption, rotation or reset option.

Prepare the following inputs before applying:

- The approved full 40-character release SHA, bare final hostname and reviewed
  private IPv4 proxy network in CIDR notation. Never copy the example network.
- Production Sentry DSN, SMTP host, username, password and From address,
  operator and account-review addresses. The template uses STARTTLS on 587.
- Private S3 endpoint, region, bucket and application key pair. Have a
  **different** read-only key pair for backup reads and a separate B2 endpoint,
  region, locked bucket and backup credentials. If the provider cannot supply
  independent source credentials, stop for the ADR 0019 decision. No exception
  is implicit. Distinct strings do not prove permissions or isolation.
- TLS contact address for the final HTTPS origin.
  Supply values literally without surrounding quotes. Single quotes, backslashes,
  controls and leading or trailing whitespace are unsupported. Never modify
  credentials to make them fit.
- Eight production Healthchecks ping UUIDs without URLs. Check quota before
  provisioning. Backup, maintenance, operations, deep-check and capacity each
  use one file. Audit, warning and critical alerts each use the same check
  for opening and recovery, producing six more files.

The seven operator-owned files under `server/` separate role preparation,
audit writer/verifier/retention, application runtime, backup and Compose
deployment. The assistant generates independent internal passwords, rate
limiting and outbox secrets, the backup encryption secret and the evidence
key. The deployment file enables separated roles and selects
`.env.production.runtime` through both `BOOKPILE_A3_RUNTIME_ENV_FILE` for
controlled deployment and `BOOKPILE_ENV_FILE` for direct Compose resolution.
Only the deployment wrapper may export `BOOKPILE_RUNTIME_ENV_FILE`. Never
run the staging deployment wrapper on production. The application receives the restricted app URL.
Never override the selected runtime from the shell. Preserve existing
defensive template defaults pending the corresponding activation reviews.

The eleven curl files and evidence key are root-owned under `/etc/bookpile`.
All nineteen files require mode 0600. A separate root-only ordered digest
receipt (`private-configuration.sha256`) records completed files without
duplicating their values. Preserve the receipt. It is not a recovery kit.
Before relying on encrypted data, include the required secrets in the two
independent encrypted recovery kits under the delivery protocol.

After interruption, repeat inspection with the same revision. Resume only
a verified prefix. Unfinished prompt groups need re-entry. A crash during a
write may leave an unrecorded file or partial receipt. Stop for manual review
on any mismatch, missing recorded file or unsafe metadata. Never delete
the receipt or regenerate missing keys as a workaround. This phase ends at
initial preparation and refuses an activation marker. It is not a recurring
post-deployment check.

Require 19 of 19 on reinspection. This proves local configuration consistency
only. PostgreSQL role bootstrap (including backup), effective container
permissions, provider isolation and independent access-denial evidence remain
separate. **Do not run the historical build/start examples below as a fresh
production installation procedure.** Wait for the reviewed database sequence,
immutable release and explicit deployment approval. The existing staging
procedure remains independent.

### First production image selection

For a new production host only, after independently verifying the host
binding and the operator-approved release. Never run privileged code from
the writable checkout. Install reviewed copies of fetch-release.py and
verify-acceptance.py together under /usr/local/libexec/bookpile-release/
with the matching acceptance/<version>.json beneath that directory.
Use root-owned directories and files without group or other write access.
Check all copies against the current reviewed revision. The reviewed
database installer also needs both scripts beside provision_database.py.
Review withdrawn pins before selection. Keep the staging helper separate.

Provision /etc/bookpile/ghcr-production independently (root:root, 0600,
single-link regular file, same username:token format as staging, dedicated
read-only package credential). Never reuse staging or workstation tokens.
After separate approval, substitute the exact accepted version below:

```bash
sudo /usr/bin/python3 -I -B /usr/local/libexec/bookpile-release/fetch-release.py --target production --version VERSION --fetch
```

The helper checks the production binding and approved record, compares the
private evidence and all references, and verifies all three local images
before recording /etc/bookpile/production-release.json (root:root, 0600).
The file contains the pinned acceptance record, independent of secrets.
Partial pulls may remain cached. Repeating the same selection rechecks the
images. A conflicting selection requires review. Never remove the file to
force an update. This procedure never starts services or changes the host
access policy. Candidate three still requires the restricted web gate.

### First production database

For a new production host only, after foundation, inactive components and
19/19 verified private files. Independently confirm the authorized release,
local API and PostgreSQL image identities and Compose checkout before starting.
Complete first production image selection first. The database phase checks
the protected record against the trusted pin and the deployment, runtime
and backup revisions. It resolves the API by the exact accepted registry
digest and runs the installer using that local image ID. PostgreSQL remains
the independent Compose dependency. This phase never builds or pulls.
Keep invitations closed. Do not use this path for updates, staging,
existing databases, restores or credential changes.

From the approved checkout as the trusted operator:

```bash
sudo bash server/deploy/provision-ubuntu-host.sh --phase database --target production --operator "$(id -un)" --plan
```

Inspection and plan check host inputs, local images and project state without
starting a container or connecting to PostgreSQL. They do not prove SQL
readiness. Review discrepancies locally. Never share raw Compose configuration,
container inspection, database diagnostics or credentials.

With separate first-install approval use `--apply` instead of `--plan` and
confirm `DATABASE PRODUCTION`. The phase reserves a labelled volume for the
production Compose project and starts only PostgreSQL and a disposable installer
on its internal network. Only database credentials enter the installer via
standard input. No application, email, web, audit or scheduled job starts.

The first transaction creates the backup login and future read grants before
Alembic runs. It then provisions the app and audit logins and checks permissions.
A failure before commit leaves the transaction uncommitted. A matching comment
on the backup role identifies the committed transaction on retry. Actual
login tests use read-only sessions after commit. A failed login is a stop,
never permission to change a password. Preserve both root-only records
`database-started` and `database-verified` in `/etc/bookpile`. Reinspect
after an interruption. Only retry with the same files, images and labelled
volume and a new authorization. A missing volume after reservation, an unknown
cluster or a conflicting receipt requires manual investigation. Never delete
the volume or a receipt to force a retry. The final record forbids fresh SQL
initialization. Stop using the first-install phase once deployment begins.

Before separately authorized I3 application startup, confirm that the verified
record matches this release and that provider checks pass. Record sanitized
outcomes only. Check production and staging S3 scopes and denials in both
directions with disposable objects, backup source read-only access, independent
B2 retention and key scopes, SMTP sender separation and monitoring destinations.
Review grants and absence of production credentials in Local, tests and CI
without transferring production credentials there. Stop for explicit review
if independent backup source access is unavailable. Verify actual runtime roles
in API and worker after deployment, then check readiness before enabling host
jobs. First installation never creates a BOOKPILE user.

### First production startup

Only for a new production installation. Include the reviewed acceptance
directory, verify-acceptance.py, fetch-release.py, provision_startup.py,
activate_host.py and host-inventory.py in the protected installer alongside
the database and private phases. At acceptance, review and add the exact
direct-login web digest to PUBLIC_WEB. Only candidate four's web digest
is listed. Never add the third candidate. Generate private files for
that accepted revision so scheduled Compose jobs also use the pinned images.
Do not edit existing sealed files to change versions.

Confirm provider separation, inactive timers, DNS, edge policy, mount
permissions and the verified database above. Fetch and check clean main
as the operator. From the protected installer, use the same operator as
for database preparation:

```sh
sudo bash server/deploy/provision-ubuntu-host.sh --phase startup --target production --operator "$USER" --plan
```

The plan checks local receipts, Compose, images and database contents.
Only with separate launch approval replace --plan with --apply and enter
DEPLOY. Temporary containers check the application prefix and backup
destination before the first-start exception to the pre-deployment backup.
An existing installation always requires a verified pre-update backup and
the separate update procedure. No build, migration or pull is part of startup.

Expect internal services, API readiness and audit verification before web,
then an immediate verified off-site backup, anonymous HTTPS application
shell and revision probes, deep check and final service inspection. Confirm
the rendered login separately. No account creation, invitations, timer
activation or beta authorization follows from a successful start.

On failure or disconnect, first check whether the installer is still running.
Inspect root-only receipts in /etc/bookpile. Before startup-started, repeat
the plan after diagnosis. Once started, never replay the empty-install path.
Services may already be public. Compare live digests and health against the
selection, reconcile any uploaded backup with startup-backup, and inspect
startup-complete before activation. Stop and seek separate approval for
manual continuation from the first unverified step. Never remove receipts,
reset storage, roll back or restore automatically.

### Public production login

From the first authorized production startup, anonymous visitors to
`https://bookpile.gal` reach the BOOKPILE sign-in screen directly. Public
routes include account verification, password recovery and invitation
redemption. Registration requires a valid invitation. Keep invitations
closed until the separate opening decision. Use only disposable rehearsal
data before real use is approved.

Candidate three predates this policy and requires an extra password.
Do not select it for the first production installation. Candidate four
(`2027.01.01-8bde8d98da09`) passed [staging acceptance](SERVER_RELEASE_PUBLICATION.md#fourth-candidate-staging-acceptance).
Review residual risk and obtain separate production approval before
selection and again before startup. Keep the staging target on
its own origin. Never switch environments to bypass a startup check.

Check the host marker, DNS, final origin and HTTPS independently. Use the
image default command. A leftover BOOKPILE_REHEARSAL_HASH stops startup
for review. Do not supply an edge password. Check the login page and
health endpoints without HTTP credentials, denial of anonymous private
API and admin access, and rejection of registration without an invitation.
Check login, passkeys and logout on the final origin during acceptance.
Record only sanitized outcomes.

## Preflight and build (historical manual reference)

Run from the repository root:

```bash
docker compose --env-file server/.env.production \
  -f server/compose.production.yaml config --quiet
docker compose --env-file server/.env.production \
  -f server/compose.production.yaml build api web
```

Preflight must fail if a required value is absent. A later pipeline may select
immutable registry tags through `BOOKPILE_API_IMAGE` and `BOOKPILE_WEB_IMAGE`.

## Backup, migrate and start (historical manual reference)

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

For private releases use the [candidate procedure](SERVER_RELEASE_PUBLICATION.md#staging-candidate-deployment).
The following legacy commands build locally and do not establish promotion evidence.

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
