# BOOKPILE Server operations and security boundary

For new host preparation use the [inactive component installer](SERVER_PRODUCTION_RUNBOOK.md#inactive-host-components).
The manual procedures below describe individual integrations and existing
installations. Keep the generated checkout paths and environment-specific
UTC schedules when comparing them. The 02:17 backup and 04:05 deep check
are staging times. Check production monitoring against the rendered timers
before activation. Installation alone does not authorize service changes. For prepared hosts use
[controlled activation](SERVER_PRODUCTION_RUNBOOK.md#controlled-host-activation)
after deployment. Leave existing hosts on their reviewed configuration until
separate adoption approval. The foundation prepares the console group and
boot directory. The manual group procedure below applies to legacy setups.

## Server framework review 2026-12-27

The private candidate from `a042bcd` was published and its three scan
reports and inventories verified against the manifest. This records a
publication rehearsal only. Keep the reports private. PRs #247 and #248
updated multipart parsing and frontend tooling through `0830e3b`.

Server now pins FastAPI 0.169.0 and Starlette 1.11.2 together. The former
FastAPI constraint excluded the Starlette correction for file downloads.
Local retains its own dependencies. No database or API change is intended.
The local comparison with `0830e3b` matched all 119 route entries by path,
method set and name. Authorization, CSRF and rate-limit inventory tests
use effective route contexts to include nested routers and their prefixes.
Request logs resolve registered templates with the same prefixes and
fall back to `unmatched` without logging raw paths. Stream tests keep
the client connected while simulating cancellation and lease loss.
Verify downloads and uploads in the Server suite and inspect the next
private scan before making a release decision. Updating source pins does
not change the published images or establish staging acceptance.

## Dependency review 2026-12-23

**Staging acceptance at `55ae7bd` (#229).** The operator confirmed a
successful deployment and normal display of the catalogue and library map.
The Dependabot change updated only `frontend/package-lock.json`. These
visual checks provide no evidence about Python image processing.

**Pillow assessment at the same revision.** Three Dependabot entries refer
to [CVE-2026-137940](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9).
Server and Local pin Pillow 13.0.0. Local development includes the Local
requirements. The advisory lists this version as affected and reports no
patched release at review time. The [upstream fix](https://github.com/python-pillow/Pillow/pull/10641)
has merged. Affected integer arithmetic in `ImageMath` can terminate the
processing application.

Static inspection found no calls to the affected operations in tracked
Python code. Server cover processing in `cover_images.py` checks JPEG, PNG,
WebP or HEIF before orientation, resizing and conversion. Both Server ZIP
importers use image verification. Local cover handling and restore in
`backend/app/main.py` and `backend/app/restore.py` also showed no affected
arithmetic. The inspected laptop Pillow 13.0.0 and pillow-heif Python
sources referenced ImageMath only in Pillow's own ImageMath module.

No affected path was identified in these workflows. This is a source review,
not a runtime audit of deployed environments. Reassess if image processing
changes and check both editions when a patched release becomes available.

## Automated jobs

The production Compose `operations` profile exposes two non-public commands:

- `bookpile-maintenance run` finalizes elapsed library/account deletion windows,
  expires import staging, and prunes old rate buckets, sessions, action tokens,
  invitations, delivered outbox payloads and security events.
- `bookpile-maintenance check [--deep]` returns aggregate JSON and a non-zero
  status for failed/overdue email, overdue deletion cleanup or private-object
  inventory differences. Deep mode reads and hashes all objects and therefore
  runs daily, not every five minutes.

Retention is deliberate: rate buckets 2 days; expired or revoked sessions 7
days; delivered/cancelled email 7 days; failed email and action/invitation
material 30 days; security events 180 days. Library audit history is not
globally pruned because it belongs to each active library and requires a
separate product retention decision.

### Abandoned private-object recovery

Private-object cleanup is independent from normal deletion cleanup and defaults
to `off`. Its three modes are:

- `off`: scheduled maintenance does not inventory or delete abandoned objects;
- `observe`: hourly maintenance reports eligible candidates but never deletes;
- `enforce`: hourly maintenance deletes at most the configured batch limit.

An object is eligible only when no cover/profile metadata references its exact
key, its provider `LastModified` is at least the configured grace age, and no
active import/export lease or `READY`/`IMPORTING` import job exists. Unknown
ages fail closed. Apply mode repeats the database, active-work, age, size,
checksum and modification-time checks immediately before each exact-key delete,
then verifies absence. PostgreSQL holds the metadata, lease and import-job
tables against concurrent writes across the final checks and external delete.
A failed database, lease or storage decision stops the run. Authorization and
completion events retain only a keyed HMAC, byte count and deployment revision;
commands never print raw object keys.

The defaults are a 24-hour grace and at most 25 deletions per run. Inspect a
read-only plan regardless of the scheduled mode:

```bash
docker compose --env-file server/.env.staging \
  -f server/compose.production.yaml --profile operations run --rm maintenance \
  bookpile-private-objects recover-orphans
```

Manual apply requires both `BOOKPILE_SERVER_PRIVATE_OBJECT_ORPHAN_CLEANUP_MODE`
set to `enforce` and an explicit confirmation:

```bash
docker compose --env-file server/.env.staging \
  -f server/compose.production.yaml --profile operations run --rm maintenance \
  bookpile-private-objects recover-orphans --apply \
  --confirm DELETE-ABANDONED-PRIVATE-OBJECTS
```

For the controlled staging acceptance only, create one 32-byte disposable
orphan with an audited, staging-restricted command. It returns only the HMAC
needed to correlate the later dry-run and deletion. Wait until the configured
grace has elapsed before expecting it to become eligible:

```bash
docker compose --env-file server/.env.staging \
  -f server/compose.production.yaml --profile operations run --rm maintenance \
  bookpile-private-objects inject-orphan-rehearsal \
  --confirm STAGING-ORPHAN-REHEARSAL
```

Rollback is immediate: set the independent mode to `off`; subsequent one-shot
maintenance containers will not run orphan recovery. The daily deep check
remains the non-zero-backlog alert and must return exact inventory after an
accepted cleanup. Never reduce the production grace to accelerate a rehearsal.

### Defensive HTTP observation

Caddy 2.11.7 writes a minimized access log to `/data/access.log` in its private
persistent volume. It records client address, method, status, duration and
size, but deletes request and response headers and the complete URI including
its query string. Browser requests retain their original path; API and health
paths are reduced to `/api/*` and `/health*` so edge-generated 413/502 responses
remain visible without retaining private identifiers. Known scanner probes are
labelled `scanner_probe`. The active file rolls every day at 00:00 UTC or at
10 MiB, whichever occurs first. Caddy keeps at most 14 rolled files and removes
rolls older than 14 days, so low traffic cannot keep the active file alive
beyond the temporal boundary. Before the first 2.11 deployment, the staging
deployment runs the bounded `migrate-caddy-access-log-rolls` command against
the existing `caddy-data` volume. It renames only exact Caddy 2.10 Lumberjack
rolls from `access-<timestamp>.log[.gz]` to the reason-suffixed form parsed by
2.11 Timberjack, refuses to overwrite a target and refuses more than 100
matches. The command is idempotent; once renamed, Timberjack applies the same
age and count expiry instead of leaving legacy rolls outside retention.

API request events contain route templates rather than raw identifiers, a
keyed client pseudonym rather than the raw IP, and no bodies, queries, cookies
or authorization material. Core service stdout/stderr uses Docker's `journald`
driver. The committed host policy limits the persistent journal to 14 days,
512 MiB and at least 1 GiB free space. Access to either source requires host
authority; do not export these logs into tickets or routine chat. The complete
field, purpose, deletion and access contract is
`docs/LOG_RETENTION_AND_INVESTIGATION_POLICY.md`.

### D6 dedicated defensive event log

Caddy writes a second, fail-closed event stream to
`/var/log/bookpile/defensive-events.log`. It contains only Caddy's unavoidable
log metadata, the effective client IP needed for a future host firewall
decision, the deployed revision, one of the fixed `live`, `ready` or `other`
health classes and the fixed `observed` decision. It contains no URI, query,
port, method, status, duration, size, header, cookie, body, authenticated user
or application identifier. The exact schema is enforced by
`server/deploy/validate-caddy-defensive-log.py`; an unknown field, class,
decision, logger, revision or malformed IPv4/IPv6 address fails validation.

The host directory is deliberately not a Docker volume and is not mounted into
the API or any browser-served path. Before the first deployment containing D6,
create it once with the runtime Caddy UID/GID and no group/other access:

```bash
sudo install -d -o 10001 -g 10001 -m 0700 /var/log/bookpile
sudo stat -c '%u:%g %a %n' /var/log/bookpile
```

The expected result is `10001:10001 700 /var/log/bookpile`. Root may read it
for the future host defence service; the ordinary operator account must not be
granted direct read access. Caddy rolls the file daily or at 10 MiB and keeps
at most 14 rolls for no more than 14 days, matching the edge evidence policy.

Rehearse the deployed image without opening a host port or touching live logs:

```bash
BOOKPILE_CADDY_IMAGE="$(docker inspect \
  --format '{{.Config.Image}}' bookpile-production-web-1)" \
  sh server/scripts/rehearse-caddy-health-classification.sh
```

The result must report `caddy_config_valid`, `classes_mutually_exclusive`,
`internal_probe_bypasses_caddy`, `private_request_fields_absent` and
`unexpected_labels_rejected` as `true`. The fixture sends exact live and ready
paths plus ordinary traffic with secret query markers; each must produce one
and only one class and none of those markers may survive. This rehearsal does
not install, simulate or enable any ban.

Docker's internal readiness check continues to call
`http://127.0.0.1:8100/health/ready` inside the API container. It therefore
does not traverse Caddy, does not enter the public D6 log and cannot be blocked
by a future public health policy.

### Bound host edge phase

Use the reviewed checkout on an independently verified, foundation-bound
Ubuntu host. Complete SSH and provider firewall checks first, including the
absence of public IPv6 and AAAA exposure. Keep initial access restricted.
Wait for Caddy to produce a non-empty, valid defensive log. Do not copy
another environment's log or marker. No SSH jail or additional firewall
manager is installed by this phase.

Example prerequisite check for a new staging host:

```bash
sudo bash server/deploy/provision-ubuntu-host.sh --phase edge --target staging --operator "$(id -un)" --edge-action install-observe --plan
```

Use the actual target and trusted operator. Inspection (default) and plan
check prerequisites only. Installer-specific checks still apply at execution.
For each separately authorized action, replace `--plan` with `--apply` and
confirm the displayed target-specific token in a terminal. Never chain actions.
The wrapper checks again before dispatch and verifies the result afterwards.
A failed check after dispatch can mean partial changes. Inspect local status
before retrying. Never paste raw logs or client addresses into evidence.

1. On a clean host use `install-observe` for live and ready observation.
   Existing Fail2ban installations or configuration require separate review.
2. Use `install-disabled` to stage the enforcement files with blocking off.
   Verify the disabled state and absence of the BOOKPILE policy table.
3. Enable scanner and volume observation separately with
   `enable-scanner-observe` and `enable-volume-observe`. Review the D6
   evidence below for each channel, including normal traffic and false
   positives. Staging-only rehearsal tools stay on staging.
4. Only after approval for the individual channel use `enable-live`,
   `enable-ready`, `enable-scanner-enforcement` or
   `enable-volume-enforcement`. The wrapper checks current policy and
   requires `OBSERVED` before the environment confirmation. This is operator
   attestation, not automatic evidence analysis. Check service availability,
   jail status and the inventory after each change. Retain the existing
   thresholds, emergency procedures and independent authorization gates.

The low-level examples below describe staging. Install, repair and enable
actions now require the protected host marker even when invoked directly.
Production uses the corresponding `PRODUCTION-D6-` prefix instead of
`STAGING-D6-`. Use the wrapper for planned changes. Existing unbound
hosts need separate adoption review before changes or re-enabling. Checks
and all emergency disable modes remain independent of marker availability.
Repair and legacy migration actions retain their individual D6 prerequisites.
Local testing covers simulated dispatch and refusals only. Neither host has
been verified through this new phase.

### D6 public-health policy dry-run

The first D6 policy gate observes the dedicated event log and makes no firewall
change. It uses a fixed 60-second window per canonical client address. Exact
threshold values remain allowed; request 121 for `live` or request 31 for
`ready` produces only the aggregate decision `would_temporarily_ban`. The
evaluator never emits the address used to reach that decision.

Exercise both independent boundaries against the same Caddy image that is
deployed on the host:

```bash
BOOKPILE_CADDY_IMAGE="$(
  docker inspect --format '{{.Config.Image}}' bookpile-production-web-1
)" sh server/scripts/rehearse-d6-health-policy-dry-run.sh
```

The result must report `classes_independent`, `dry_run_only`,
`exact_thresholds_allow`, `internal_probe_bypasses_caddy` and
`raw_client_addresses_absent` as true. The fixture sends 121 `live` plus 30
`ready` requests in its first isolated window, then 120 `live` plus 31 `ready`
requests in its second. One class must produce `would_temporarily_ban` while
the other remains `allow` in each case. No Fail2ban, nftables or iptables
command exists in this rehearsal.

After deploying the accepted evaluator, perform the equivalent public staging
rehearsal from one operator client. Wait at least 61 seconds before each phase
and do not issue other health requests from that client during the phase:

```bash
sudo install -d -o root -g root -m 0755 /usr/local/libexec/bookpile
sudo install -o root -g root -m 0755 \
  server/deploy/validate-caddy-defensive-log.py \
  /usr/local/libexec/bookpile/validate-caddy-defensive-log.py
sudo install -o root -g root -m 0755 \
  server/deploy/evaluate-d6-health-observation.py \
  /usr/local/libexec/bookpile/evaluate-d6-health-observation.py

sleep 61
seq 1 121 | xargs -P 10 -I{} \
  curl --silent --output /dev/null https://staging.bookpile.gal/health/live
seq 1 30 | xargs -P 10 -I{} \
  curl --silent --output /dev/null https://staging.bookpile.gal/health/ready
sudo /usr/local/libexec/bookpile/evaluate-d6-health-observation.py \
  /var/log/bookpile/defensive-events.log

sleep 61
seq 1 120 | xargs -P 10 -I{} \
  curl --silent --output /dev/null https://staging.bookpile.gal/health/live
seq 1 31 | xargs -P 10 -I{} \
  curl --silent --output /dev/null https://staging.bookpile.gal/health/ready
sudo /usr/local/libexec/bookpile/evaluate-d6-health-observation.py \
  /var/log/bookpile/defensive-events.log
```

The evaluator automatically reads the active defensive log together with every
matching plain or gzip-compressed roll. It deduplicates repeated path arguments
and aborts the phase if the file set or active inode changes while it reads, so
a midnight/size rotation can neither discard nor double-count evidence. The
counting cutoff stays fixed; ordinary events appended while retained rolls are
being read are validated against the live wall clock and left for the next run.
first aggregate output must attribute a crossing only to `live`; the second
only to `ready`. A failed/missing/malformed defensive log aborts collection.
External monitors use their own client address and remain independent, but all
configured monitors must stay green throughout the rehearsal. Confirm normal
authenticated use and the deep maintenance check afterward. These results
complete only the dry-run gate: an `ENABLE` decision and any real temporary ban
require a separate reviewed host change, expiry/restart evidence and explicit
operator authorization.

### D6 persistent host observation foundation

The reviewed host foundation runs two independent Fail2ban observation jails:
`bookpile-health-live-observe` at attempt 121 in 60 seconds and
`bookpile-health-ready-observe` at attempt 31. Exact accepted thresholds remain
allowed. The jails read only the minimized defensive log, keep their state in
`/var/lib/fail2ban/fail2ban.sqlite3`, and write aggregate
`would_temporarily_ban`/`observation_released` notices to the host journal. A
release means only that Fail2ban stopped tracking the observation, either
because its ten-minute lifetime elapsed or because the jail/service stopped;
it must not be interpreted as proof of natural expiry. The
observation action contains neither a client address nor any nftables or
iptables command. Fail2ban itself runs at `ERROR` log level so its ordinary
address-bearing `Ban`/`Unban` NOTICE messages cannot enter journald; genuine
daemon errors remain visible. Its ten-minute `bantime` is therefore an
observation-state expiry, not a real network ban.

Installation is intentionally outside application deployment. On staging,
first verify there is no globally scoped IPv6 address, then install only after
reviewing the script and supplying its exact confirmation:

```bash
ip -6 -brief address show scope global
sudo bash server/deploy/install-bookpile-edge-defence.sh \
  --install-observe \
  --confirm STAGING-D6-OBSERVE-INSTALL

sudo bash server/deploy/install-bookpile-edge-defence.sh --check
sudo fail2ban-client status bookpile-health-live-observe
sudo fail2ban-client status bookpile-health-ready-observe
sudo journalctl -t bookpile-d6-observe --since '30 minutes ago' --no-pager
sudo nft list table inet bookpile
```

The final `nft` command must fail with “No such file or directory” in this
phase: observation must not create a firewall table. The installer also aborts
on an unsupported OS, missing/malformed defensive log or global IPv6 address.
Public IPv6 remains disabled until equivalent rules are implemented and
proved.

For the IPv4-only beta this is a recorded `REJECT`, not a dormant enablement:
the staging host must have no globally scoped IPv6 address and the public DNS
origin must have no `AAAA` record. The installer continues to fail closed if a
global IPv6 address appears. Public IPv6 may be reconsidered only after
equivalent IPv6 sets and rules have their own review and external ban,
expiration, persistence and emergency-disable rehearsal.

Authentication failures and ambiguous application `401`, route-safe `404` and
validation `422` outcomes are deliberately alert-only. They may contribute to
the aggregate D5 metrics, but must not be consumed by a D6 Fail2ban jail or
nftables action. These outcomes include ordinary mistakes and intentionally
indistinguishable authorization denials, and one public address can represent
several legitimate users. The immutable Owner/Viewer acceptance matrix is
`docs/OWNER_VIEWER_AUTHORIZATION_MATRIX.json`; it ties each authorization claim
to the exact regression and accepting revision and records no unresolved
authorization defects.

On a host where Fail2ban is already installed, the installer aborts rather
than overwrite an existing authorized policy. On a fresh host it masks the
service while installing the package, explicitly disables the distribution's
packaged SSH jail, proves that exactly the two BOOKPILE observation jails are
enabled, and compares the complete stateless nftables policy before and after
startup. Volatile packet counters are excluded, while rules and actions remain
covered. Any extra jail or firewall mutation aborts acceptance. SSH remains
outside D6.

An already accepted v1 observation host must migrate the action semantics with
the confirmed upgrade mode before using the disable/re-enable lifecycle below:

```bash
sudo bash server/deploy/install-bookpile-edge-defence.sh \
  --upgrade-observe \
  --confirm STAGING-D6-OBSERVE-INSTALL
```

Upgrade accepts only either the current reviewed action or the exact archived
v1 action, while every other managed file must already match. It verifies the
configured and running jail sets before and after reload and proves that the
stateless firewall policy did not change. Arbitrary historical content is not
treated as a migration source.

The independent fail-open switch stops only these observation jails and
removes their enable override; it preserves configuration, journal evidence
and the persistent Fail2ban database. It also proves that no jail remains
enabled and that the stateless firewall policy is byte-for-byte unchanged:

```bash
sudo bash server/deploy/install-bookpile-edge-defence.sh --disable-observe
curl --fail --show-error https://staging.bookpile.gal/health/live
curl --fail --show-error https://staging.bookpile.gal/health/ready
sudo ss -lntp | grep -E ':(22|80|443) '
```

Emergency shutdown is armed before host, log or policy validation. If a
missing/malformed log, global IPv6, configuration drift or another acceptance
check fails, the command still stops and disables Fail2ban and removes the
enable override when the configuration directories are safe real directories.
It deliberately returns non-zero and reports that emergency cleanup was used;
this means “fail-open shutdown attempted,” not “all acceptance checks passed.”
If the configuration directory itself is unsafe or shutdown cannot be
verified, the error explicitly requires host inspection before any restart.

Re-enabling after that clean disable is a distinct, confirmed operation. It
accepts only the exact reviewed files, zero configured jails, zero active jails
when the service is already running, no unreviewed override and an unchanged
firewall policy. It may also recover from an earlier failed re-enable that
safely stopped the service:

```bash
sudo bash server/deploy/install-bookpile-edge-defence.sh \
  --enable-observe \
  --confirm STAGING-D6-OBSERVE-INSTALL
sudo bash server/deploy/install-bookpile-edge-defence.sh --check
```

`--resume-observe` is not an alias for this operation: it is reserved for a
failed first installation that left the service inactive. Neither
`deploy-staging.sh` nor a normal application rollout enables, disables or
changes this host defence. Real nftables enforcement remains a later,
separately reviewed and explicitly authorized change.

Staging accepted this lifecycle on 2026-11-04 at repository revision
`4a4fd244036f70bccd1c92df64eb543a90467875`. The exact v1 action migrated
successfully; normal disable produced zero jails and re-enable restored exactly
the two approved jails. A controlled action-file drift then made disable return
status `1`, while its already-armed emergency cleanup still stopped and
disabled Fail2ban and removed the enable override. Restoring the reviewed file
and running confirmed re-enable recovered from the inactive service. The
`inet bookpile` nftables table remained absent, both public health endpoints
remained healthy and the application continued on revision
`c99668550dd17fdf0ca7ac880b32418c4388c381`.

This was a host-policy deployment, not an application deployment: the
repository was updated and reviewed files were installed under
`/etc/fail2ban`, but no application image, database migration or application
data changed. Consequently `deploy-staging.sh` and its pre-deployment
database/private-object backup were intentionally not run. A host-policy
change that also mutates application state must use the normal backup gate.

If a first installation is safely rolled back because the Fail2ban socket did
not become ready in time, resume only with the reviewed recovery mode:

```bash
sudo bash server/deploy/install-bookpile-edge-defence.sh \
  --resume-observe \
  --confirm STAGING-D6-OBSERVE-INSTALL
```

Resume refuses an active service and compares every managed host file byte for
byte with the repository before doing anything. It also rejects every
unreviewed `.local` file and component override. Every remaining jail
configuration must be owned by the official Fail2ban package, whose installed
files must pass `dpkg --verify`. Ownership is checked by literal equality
against the package's complete `dpkg-query -L` manifest, never by a pattern
search; wildcard characters in an extra filename cannot impersonate a package
file. The same provenance check covers global `fail2ban.d` configuration, and
component `<name>.d` drop-in directories for BOOKPILE actions and filters are
forbidden entirely. The configuration root and its action/filter/jail/global
subdirectories must be real `root:root 0755` directories, and every symlink in
the configuration tree is rejected rather than followed. Any extra
configuration is rejected as a whole instead of trying to approximate
Fail2ban's section parser. It waits up to 30 seconds for the server socket both
after startup and reload. A mismatch or timeout disables the service again;
arbitrary pre-existing Fail2ban policy is never adopted.

### D6 reviewed enforcement policy (disabled by default)

The repository contains the next enforcement layer, but ordinary deployment
does not install or enable it. It defines only `table inet bookpile`, with one
`forward` base chain and two IPv4 timeout sets: one for public `live` traffic
and one for public `ready` traffic. Each address expires after ten minutes.
Rules match TCP traffic whose original public destination is port 80 or 443;
they do not attach to `input` or `output`, never match SSH port 22, and cannot
see the container's direct `127.0.0.1:8100` healthcheck.

The reviewed installer is idempotent and separates four operations: install
the dormant files, enable `live`, enable `ready`, and disable either or both.
Each endpoint replaces only its own observation jail. Every operation checks
the exact reviewed files, ownership, permissions, Fail2ban configuration and
the resolved jail set. The nftables validator accepts exactly two sets, two
drop rules and the dedicated chain; an extra rule, hook, port or set makes the
operation fail. Global IPv6 remains a hard stop. A failed enable removes the
new switch, and a failed disable falls open by disabling Fail2ban and deleting
the BOOKPILE table.

Installing the policy files while keeping enforcement dormant requires an
explicit confirmation and an already accepted observation installation:

```bash
sudo bash server/deploy/install-bookpile-edge-enforcement.sh \
  --install-disabled \
  --confirm STAGING-D6-ENFORCEMENT-POLICY
sudo bash server/deploy/install-bookpile-edge-enforcement.sh --check-disabled
sudo nft list table inet bookpile
```

The final command must fail because the table must not exist. Installation
does not make an `ENABLE` decision. The following lifecycle is documented for
the later, separately authorized staging acceptance; do not run it as part of
the dormant installation:

```bash
sudo bash server/deploy/install-bookpile-edge-enforcement.sh \
  --enable-live --confirm STAGING-D6-ENFORCEMENT-ENABLE
sudo bash server/deploy/install-bookpile-edge-enforcement.sh \
  --enable-ready --confirm STAGING-D6-ENFORCEMENT-ENABLE
sudo bash server/deploy/install-bookpile-edge-enforcement.sh --check

sudo bash server/deploy/install-bookpile-edge-enforcement.sh --disable-live
sudo bash server/deploy/install-bookpile-edge-enforcement.sh --disable-ready
sudo bash server/deploy/install-bookpile-edge-enforcement.sh --disable-all
```

The enable commands are repeatable: a second invocation validates the active
policy and succeeds without changing it. Disable is independent per endpoint;
when the last policy is disabled, the dedicated table is deleted. No generic
firewall table, packaged SSH jail, application image, database object or
application deployment script is modified by this layer.

### D6 public-health enforcement acceptance (staging, 2026-11-06)

Repository revision `28db0b01c4b212116729dd6f6bad75a49df5d9e2` was installed
as host policy while the running application remained at revision
`6b6a85a4637de7e10aec1706b70bdc1f37eb33b3`. This was not an application
deployment and did not change the database or private-object store. The
dormant installation first proved `firewall=absent`, `live=observe`,
`ready=observe` and `ssh_port_matched=false`.

The two policies were then accepted independently from a controlled external
IPv4 client. A clean 60-second window of 121 public `/health/live` requests
produced one real `health_live` temporary ban; `ready` remained observation
only. A separate clean window of 31 public `/health/ready` requests produced
one real `health_ready` temporary ban; `live` remained observation only. The
request after each crossing timed out, while the existing SSH session and
direct VPS requests to both health endpoints continued to work. Each ban
survived `systemctl restart fail2ban.service`, remained effective from the
external client, expired after ten minutes and restored HTTP `200`. The host
journal contained only aggregate policy names and lifecycle events, not the
client address.

The emergency path was tested during a fresh real `ready` ban. Running
`--disable-all` immediately restored both observation jails, deleted
`table inet bookpile` and restored the blocked external request to HTTP `200`
without waiting for expiry. Final confirmed activation produced exactly these
two jails:

```text
bookpile-health-live-enforce
bookpile-health-ready-enforce
```

`--check` reported `firewall=active`, `live=enforce`, `ready=enforce` and
`ssh_port_matched=false`; the firewall validator passed, both public health
endpoints remained healthy, Healthchecks stayed green, normal authenticated
web use passed and deep maintenance reported 433 expected and 433 stored
private objects with no discrepancy. The formal staging decisions are
therefore `ENABLE` for both public-health policies with a ten-minute ban.

The independent emergency recovery remains:

```bash
sudo bash server/deploy/install-bookpile-edge-enforcement.sh --disable-all
sudo bash server/deploy/install-bookpile-edge-enforcement.sh --check-disabled
```

Acceptance requires both observation jails, no `inet bookpile` table and
continued public health. Re-enable only with the documented confirmation token
after resolving the reason for emergency disable.

### D6 high-confidence scanner observation

Scanner observation is a separate, non-blocking policy. Caddy copies only the
fixed `scanner_probe` event and policy labels into the minimized defensive log;
it does not copy the matched path or query. Fail2ban groups those events by its
validated client address and emits one aggregate
`would_temporarily_ban policy=bookpile-scanner-observe` lifecycle event at 60
matches in 60 seconds. The observation action never calls nftables. The
existing D5 aggregate scanner metric remains independent and may emit an
expected controlled warning or critical alert during the threshold rehearsal.

After deploying the reviewed Caddy image, enable the scanner observation jail
explicitly:

```bash
sudo bash server/deploy/install-bookpile-edge-enforcement.sh \
  --enable-scanner-observe \
  --confirm STAGING-D6-SCANNER-OBSERVE
sudo bash server/deploy/install-bookpile-edge-enforcement.sh --check
sudo fail2ban-client status
```

Acceptance requires `scanner=observe`, the existing health enforcement modes
unchanged, exactly one additional `bookpile-scanner-observe` jail and an
unchanged stateless nftables policy. From one controlled external client, wait
61 seconds for a clean window and issue exactly 60 high-confidence scanner
requests in less than 60 seconds. All responses remain the normal scanner
`404`; a subsequent request must also remain `404`. The jail must report one
observation and the privacy-safe journal must contain exactly the fixed policy
event without an address:

```bash
sudo fail2ban-client status bookpile-scanner-observe
sudo journalctl \
  -t bookpile-d6-observe \
  --since '5 minutes ago' \
  --no-pager -o cat
sudo bash server/deploy/install-bookpile-edge-enforcement.sh --check
```

Validate the live defensive file without printing it:

```bash
sudo python3 server/deploy/validate-caddy-defensive-log.py \
  /var/log/bookpile/defensive-events.log
```

The validator must report at least 60 scanner probes and reject every variable
request field. Begin the mandatory 24-hour observation window only after this
rehearsal passes. During that window retain the start/end UTC timestamps,
aggregate observation count, D5 scanner totals, false-positive assessment,
Healthchecks continuity and normal authenticated web evidence. Do not enable a
scanner ban before that evidence is reviewed.

The staging observation accepted on 2026-11-07 ran from
2026-11-06 19:28:11 UTC through 2026-11-07 20:16:55 UTC. The controlled fixture
had already proved one non-blocking threshold crossing. During the subsequent
real window, 99 scheduled D5 evaluations recorded zero scanner probes and zero
temporary bans, and the exact-window privacy-safe lifecycle journal contained
no threshold crossing. Healthchecks remained green, authenticated use passed,
`live` and `ready` enforcement remained active, nftables acquired no scanner
set, and deep reconciliation remained healthy at 433 expected and 433 stored
private objects. This accepts the observation gate with zero false positives;
it does not enable or approve the separate scanner-ban policy.

### D6 high-confidence scanner enforcement policy

The reviewed scanner-enforcement policy is shipped disabled. It reuses the
validated scanner filter, replaces the observation jail while enabled and adds
an IPv4 address to the dedicated `scanner_high_confidence_ipv4` nftables set
for ten minutes after 60 matches in 60 seconds. Its rule is restricted to
forwarded public TCP ports 80 and 443; it cannot match SSH, the host-originated
internal healthcheck or outbound traffic. Lifecycle events contain only the
fixed `scanner_high_confidence` policy label and never the address.

The scanner policy expands the exact nftables shape from two to three empty,
bounded sets. Migrating an existing host therefore requires an explicit,
fail-open maintenance sequence. The migration accepts only the exact reviewed
digest of the preceding health-only policy and must run with all enforcement
disabled and the BOOKPILE table absent:

```bash
sudo bash server/deploy/install-bookpile-edge-enforcement.sh --disable-all
sudo bash server/deploy/install-bookpile-edge-enforcement.sh \
  --install-scanner-enforcement-disabled \
  --confirm STAGING-D6-SCANNER-ENFORCEMENT-POLICY
sudo bash server/deploy/install-bookpile-edge-enforcement.sh \
  --enable-live --confirm STAGING-D6-ENFORCEMENT-ENABLE
sudo bash server/deploy/install-bookpile-edge-enforcement.sh \
  --enable-ready --confirm STAGING-D6-ENFORCEMENT-ENABLE
sudo bash server/deploy/install-bookpile-edge-enforcement.sh --check
```

At this point the scanner set and drop rule are present but inert because the
set is empty and the scanner remains in observation mode. Enable enforcement
only in a separately authorized staging rehearsal with console recovery ready:

```bash
sudo bash server/deploy/install-bookpile-edge-enforcement.sh \
  --enable-scanner-enforcement \
  --confirm STAGING-D6-SCANNER-ENFORCEMENT-ENABLE
```

The independent fail-open switch removes every scanner address and returns the
scanner to observation without changing `live` or `ready`:

```bash
sudo bash server/deploy/install-bookpile-edge-enforcement.sh \
  --disable-scanner-enforcement
```

`--disable-all` also removes scanner enforcement, destroys the complete
BOOKPILE nftables table and leaves the non-blocking scanner observer available
after Fail2ban reload. Acceptance requires an external controlled ban,
ten-minute expiry, persistence across Fail2ban restart, independent disable,
console recovery evidence, green Healthchecks and normal authenticated use.

Staging accepted this policy on 2026-11-07 at application revision
`8974b9ef96be837abb89b2f1220d96c9a8d7eea4` and host-policy revision
`9583219da40e512dac1b7f2975464e9e705800a0`. Exactly 60 controlled probes
returned `404` and produced one real scanner ban; the next public request timed
out. The ban survived a Fail2ban restart, expired after ten minutes and restored
HTTP `200`. D5 emitted one aggregate critical alert and its recovery. A second
ban was removed first with the independent scanner switch and then, after
re-enablement restored its persistent state, through the out-of-band IONOS
console. Both recoveries preserved `live` and `ready` enforcement and restored
public access immediately. Final state was all three policies in `enforce`, an
empty scanner set, no SSH match, healthy public endpoints, healthy deep
reconciliation at 433 expected and 433 stored objects, and successful normal
authenticated use. The staging decision is **ENABLE**.

Scanner observation can be disabled independently without altering either
health policy or nftables:

```bash
sudo bash server/deploy/install-bookpile-edge-enforcement.sh \
  --disable-scanner-observe
sudo bash server/deploy/install-bookpile-edge-enforcement.sh --check
```

### D6 edge-volume observation

The edge-volume policy counts every schema-valid public D6 event by Fail2ban's
validated client address. It deliberately ignores original paths, queries,
headers, cookies, bodies and application identities. At exactly 1,200 requests
from one address inside 60 seconds it enters a ten-minute deduplication state
and emits only
`would_temporarily_ban policy=bookpile-edge-volume-observe`. Its action is the
same observation-only action used by the accepted scanner dry-run: it never
calls nftables and never writes the address to the operational journal. The
internal Docker healthcheck bypasses Caddy and is not counted.

Install and enable this fourth jail only through its independent confirmed
switch. Existing `live`, `ready` and scanner enforcement must remain unchanged,
and the stateless nftables snapshot must be identical before and after:

```bash
sudo bash server/deploy/install-bookpile-edge-enforcement.sh \
  --enable-volume-observe \
  --confirm STAGING-D6-VOLUME-OBSERVE
sudo bash server/deploy/install-bookpile-edge-enforcement.sh --check
sudo fail2ban-client status bookpile-edge-volume-observe
```

From the external Windows checkout, run the bounded rehearsal as one command.
It is hard-coded to the staging root, requires an exact confirmation, sends
exactly 1,200 ordinary requests concurrently and reports only aggregate
status counts:

```powershell
py server/scripts/rehearse-edge-volume-client.py --confirm STAGING-D6-VOLUME-OBSERVE-REHEARSAL
```

Acceptance requires 1,200 HTTP `200` responses in less than 60 seconds, one
privacy-safe lifecycle event, a subsequent normal HTTP `200`, unchanged
nftables, green Healthchecks, healthy deep reconciliation and normal
authenticated use:

```bash
sudo fail2ban-client status bookpile-edge-volume-observe
sudo journalctl -t bookpile-d6-observe --since '5 minutes ago' --no-pager -o cat
sudo bash server/deploy/install-bookpile-edge-enforcement.sh --check
```

Fail2ban may describe the ten-minute deduplication state as `banned` in its own
status even though this jail has no firewall action; public traffic must remain
available. After the rehearsal, record the UTC start of a real seven-day
window. Retain threshold-crossing counts from the privacy-safe lifecycle
journal, host load/capacity evidence, Healthchecks continuity, false-positive
assessment and normal-use evidence. A real ten-minute ban may be designed only
after that evidence produces an explicit `ENABLE` or `REJECT` decision.

The observation switch is independently reversible and does not alter the
three active enforcement policies:

```bash
sudo bash server/deploy/install-bookpile-edge-enforcement.sh \
  --disable-volume-observe
sudo bash server/deploy/install-bookpile-edge-enforcement.sh --check
```

### D6 edge-volume enforcement policy

The seven-day staging window ran from 2026-11-08 10:39:46 UTC through
2026-11-15 18:29:22 UTC. One client crossed the volume threshold once: 1,512
public requests in 48.495 seconds, including 61 high-confidence scanner
probes. No normal client crossed it. The staging decision is `ENABLE` for the
same ten-minute timeout, subject to the controlled acceptance below.

The reviewed policy is disabled by default. It adds only the
`edge_volume_ipv4` timeout set and its forwarded-public-80/443 rule; it cannot
match SSH or the direct Docker healthcheck. Install it only while all four
enforcement switches are disabled. This migration retains the volume observer
and rolls back automatically if provenance, Fail2ban or nftables validation
fails:

```bash
sudo bash server/deploy/install-bookpile-edge-enforcement.sh --disable-all
sudo bash server/deploy/install-bookpile-edge-enforcement.sh \
  --install-volume-enforcement-disabled \
  --confirm STAGING-D6-VOLUME-ENFORCEMENT-POLICY
sudo bash server/deploy/install-bookpile-edge-enforcement.sh \
  --enable-live --confirm STAGING-D6-ENFORCEMENT-ENABLE
sudo bash server/deploy/install-bookpile-edge-enforcement.sh \
  --enable-ready --confirm STAGING-D6-ENFORCEMENT-ENABLE
sudo bash server/deploy/install-bookpile-edge-enforcement.sh \
  --enable-scanner-enforcement \
  --confirm STAGING-D6-SCANNER-ENFORCEMENT-ENABLE
sudo bash server/deploy/install-bookpile-edge-enforcement.sh --check
```

Expected pre-activation state: `live=enforce`, `ready=enforce`,
`scanner=enforce`, `volume=observe`, `ssh_port_matched=false`. Keep an SSH
session open and the IONOS console ready, then enable only volume enforcement:

```bash
sudo bash server/deploy/install-bookpile-edge-enforcement.sh \
  --enable-volume-enforcement \
  --confirm STAGING-D6-VOLUME-ENFORCEMENT-ENABLE
sudo bash server/deploy/install-bookpile-edge-enforcement.sh --check
sudo fail2ban-client status bookpile-edge-volume-enforce
sudo nft list set inet bookpile edge_volume_ipv4
```

From a separate external PowerShell session, wait 61 seconds and run the
bounded staging generator. Then make one request with short timeouts; the
generator must report 1,200 HTTP `200` responses and the subsequent request
must time out while SSH remains connected:

```powershell
Start-Sleep -Seconds 61; py .\server\scripts\rehearse-edge-volume-client.py --confirm STAGING-D6-VOLUME-OBSERVE-REHEARSAL
curl.exe --silent --show-error --connect-timeout 5 --max-time 8 --output NUL --write-out "after volume ban -> %{http_code}`n" "https://staging.bookpile.gal/?d6_volume_enforce_after=1"
```

On the host, require exactly the volume jail to show one current ban, the
fixed privacy-safe lifecycle event, no SSH match, and healthy requests from the
VPS. Restart Fail2ban and prove the external request remains blocked; after 620
seconds it must return HTTP `200` and the release event must exist:

```bash
sudo fail2ban-client status bookpile-edge-volume-enforce
sudo journalctl -t bookpile-d6-enforce --since '15 minutes ago' --no-pager -o cat
sudo bash server/deploy/install-bookpile-edge-enforcement.sh --check
sudo systemctl restart fail2ban.service
for attempt in $(seq 1 30); do sudo fail2ban-client ping >/dev/null 2>&1 && break; sleep 1; done
```

Finally create a second controlled ban and exercise the independent fail-open
switch. It must immediately clear the volume set and restore the observation
jail without changing `live`, `ready` or scanner enforcement:

```bash
sudo bash server/deploy/install-bookpile-edge-enforcement.sh \
  --disable-volume-enforcement
sudo bash server/deploy/install-bookpile-edge-enforcement.sh --check
sudo fail2ban-client status
sudo nft list set inet bookpile edge_volume_ipv4
```

Acceptance also requires green Healthchecks, healthy `live` and `ready`, deep
reconciliation, normal authenticated use and a final re-enable with an empty
volume set. If any acceptance fails, leave volume in `observe`; do not weaken
the threshold or activate the jail manually.

#### Accepted staging result — 2026-11-19/20

Host-policy revision `5faa9f0868f4bca1283e7ec0233c48940e7e37e5` passed the
complete procedure while application revision
`8681becd72a70be69f96a781e442d06ff324434f` remained unchanged. The first
fixture returned 1,200 HTTP `200` responses in 57.36 seconds and the following
request timed out. The resulting ban survived a Fail2ban restart, continued to
exclude SSH and direct VPS health requests, expired after ten minutes and
restored HTTP `200`. The journal contained only fixed `edge_volume` ban and
release labels; replaying the same persisted ban during restart produced a
second fixed ban entry without exposing the address.

A second 1,200-request fixture completed in 56.0 seconds. The independent
volume disable switch immediately changed the controlled external result from
timeout to HTTP `200`, emptied `edge_volume_ipv4`, restored volume observation
and preserved `live`, `ready` and scanner enforcement. After persistent expiry,
final re-enablement left all four jails in enforcement and the volume set
empty. Healthchecks remained green, both public health endpoints were healthy,
deep reconciliation reported 433 expected and 433 stored private objects with
zero anomalies, systemd had no failed units, and normal authenticated catalogue
use passed. Staging therefore accepts `ENABLE` for this ten-minute policy.

PostgreSQL writes only terse operational errors: failing SQL statements,
parameter values and `DETAIL`/`HINT`/`QUERY`/`CONTEXT` fields are disabled so a
constraint failure cannot place an email address or catalogue value in the
host journal. Do not relax those settings for routine diagnosis.

Install the journald policy before recreating services on a host:

```bash
sudo install -o root -g root -m 0644 \
  server/deploy/journald/60-bookpile-retention.conf.example \
  /etc/systemd/journald.conf.d/60-bookpile-retention.conf
sudo systemd-analyze cat-config systemd/journald.conf
sudo journalctl --disk-usage
sudo systemctl restart systemd-journald.service
sudo journalctl --rotate
sudo journalctl --vacuum-time=14d --vacuum-size=512M
sudo journalctl --disk-usage
```

Record the effective `Storage`, `SystemMaxUse`, `SystemKeepFree`,
`SystemMaxFileSize`, `MaxRetentionSec` and `MaxFileSec` values before and after
the controlled restart. A journal restart does not restart BOOKPILE containers,
but public health and `bookpile-maintenance check --deep` must pass afterwards.

After recreating the long-lived containers, prove the minimized application
request logger is connected to the host journal rather than merely configured
in Python. Generate one controlled route without private identifiers and query
only its normalized event class:

```bash
curl --fail --silent --show-error \
  https://staging.bookpile.gal/health/live >/dev/null
sudo journalctl --since "2 minutes ago" \
  -t 'bookpile/bookpile-production-api-1' -o cat \
  | grep -F '"event":"http_request"' \
  | tail -n 5
```

At least one row must contain the route template `/health/live`, a keyed
`client_key` and the deployed revision. It must not contain a raw address,
query, header or body. An empty result fails D3-L acceptance even when the
Python redaction tests pass.

After deploying the accepted Caddy image, exercise its real temporal writer in
an isolated, networkless disposable container:

```bash
BOOKPILE_CADDY_IMAGE="$(docker inspect \
  --format '{{.Config.Image}}' bookpile-production-web-1)" \
  sh server/scripts/rehearse-caddy-log-retention.sh
```

The command must return `caddy_time_rotation`, `legacy_roll_migration`,
`old_fixture_absent` and `new_fixture_readable` as `true`. The fixture includes
expired and current files in both the old Lumberjack and new Timberjack naming
formats. Its container explicitly uses the host operator's UID/GID so the
non-root deployed image can read and write the mode-0700 temporary directory.
It never opens a host port or touches the live access-log volume. Retain the
JSON result and deployed image digest with the D3-L staging evidence.

Exercise PostgreSQL's retained-error boundary in a second disposable container:

```bash
BOOKPILE_POSTGRES_IMAGE="$(docker inspect \
  --format '{{.Config.Image}}' bookpile-production-db-1)" \
  sh server/scripts/rehearse-postgresql-log-redaction.sh
```

It must retain the synthetic constraint error while returning
`private_value_absent` and `statement_absent` as `true`. The fixture uses its
own temporary database container and never connects to BOOKPILE data.

### Staging D3-L acceptance — 2026-10-26

Revision `a40add206581940bf3b386d4e2ae7a41a040873a` installed the effective
journald policy at 14 days, 512 MiB, 1 GiB free, 64 MiB per file and one day
per file. Controlled restart, rotation and vacuum reduced journal use from
575.7 MiB to 188.0 MiB; database, API, email worker and web all reported the
`journald` logging driver. The deployed-image Caddy rehearsal returned
`caddy_time_rotation`, `legacy_roll_migration`, `new_fixture_readable` and
`old_fixture_absent` as true. The PostgreSQL rehearsal returned
`postgres_error_retained`, `private_value_absent` and `statement_absent` as
true. Deep reconciliation remained healthy at 440 expected and 440 stored
private objects.

The first live journal query correctly failed acceptance because no
`http_request` row was emitted: the minimized logger had no process output
handler. Revision `af10471343da73687cf7e4fd9b1139cd634f93d8` corrected that
gap and a fresh public probe produced real `/health/live` and `/health/ready`
events with route templates, status, duration, revision and keyed 16-hex client
pseudonyms. The retained rows contained no raw address, query, header, body or
private catalogue value. Together with the exhaustive synthetic-secret tests,
this accepts Caddy expiry, bounded journald and retained-event redaction. It did
not at that time accept raw-evidence access or the future console-mediated IP
reveal.

The host-side half of that gate is defined by
`server/deploy/bookpile-raw-evidence-access.py` and the detailed procedure in
`docs/LOG_RETENTION_AND_INVESTIGATION_POLICY.md`. The command requires the A3
root-owned immutable-audit recorder before reading a log, allows only a
15-minute interval and 20 normalized results, and reveals at most one retained
IP selected by its keyed opaque event ID. A missing or rejecting recorder means
no log read and no disclosure; journald or a local append-only file is not an
acceptable replacement. The host path was installed and accepted with A3 on
2026-11-24.

#### Review normalized security incidents in the Server console

The case view is off by default. After a reviewed staging deployment with a
verified backup and the existing D3-L and A3 host prerequisites, install the
reviewed `bookpile-raw-evidence-access.py` over the existing command and the
root-owned, non-writable `bookpile-console-evidence.py` in
`/usr/local/libexec/bookpile/`. Before starting the socket, check whether the
host can resolve group ID 10001 with `getent group 10001`. The group inside the
API container does not register that ID on the host. If the ID is unused on
the host, create the dedicated group:

```bash
sudo groupadd --gid 10001 bookpile-console-evidence
```

Leave the group without host members and check that no host account has 10001
as its primary group. If an existing host assignment grants the ID to another
workload or user, stop and resolve the conflict before enabling the socket.
An unresolved group causes systemd to reject socket startup with
`status=216/GROUP`. Install the two
`bookpile-console-evidence` systemd units from the reviewed revision without
the `.example` suffix. Start the socket and check that its owner is root,
its group ID is 10001 (the API container group), its mode is 0660, and only
the API mounts its dedicated directory. Preserve the existing D6 log, HMAC
key, validator, A3 socket and audit bridge permissions.

When explicitly authorized, set `BOOKPILE_SERVER_ADMIN_SECURITY_CASES_ENABLED=true`
in the API runtime settings and recreate the API. In `/admin-access`, sign
in with a passkey, select **View incidents** under **Security incidents**, and open a case using the
past interval under investigation (up to 15 minutes). Refresh or filter
cases by state. **Review events** returns at most 20 normalized events for
an open case. It also shows the panel-wide count of rejected administrative
step-up proofs over the entire stored window, including its start and excluding
its end. This count has no event links or address reveal and is independent
of the 20-event limit. If the window contains more events, close the case and open
one with a narrower interval. Closing records the transition and stops
evidence access for that case.

To disable the capability, turn off the setting, recreate the API and stop
the dedicated socket. The existing host-only command and A3 services remain
available. Use synthetic evidence for an initial rehearsal and keep only
redacted results.

#### Reveal one client IP for an open incident

The individual reveal requires
`BOOKPILE_SERVER_ADMIN_SECURITY_IP_REVEAL_ENABLED=true` as a separate,
explicitly approved API setting in addition to the case view. The installed
host scripts must match the deployed revision. The dedicated socket accepts
requests only from the trusted Server API. It does not expose a general
command, the raw source, the audit socket or the identifier key to the API.

Open an incident, review the normalized events, select **Reveal client IP**
on one event, select a reason and verify with the passkey. The verification
is valid for up to five minutes and consumed for one request to the host.
The host resolves the one event in the case window and responds only after
the A3 recorder has accepted both the attempt and the result. A closed
incident, an event from another incident, expired evidence, an unavailable
recorder or an unsuccessful verification cannot return an address.

The panel hides the address after 30 seconds or when dismissed, when the
tab is hidden, when the case view closes or when the admin session ends.
For staging acceptance use a synthetic event in a disposable incident and
record only the outcome. Verify the scoped attempt and result and run the
chain verifier. For an audit failure rehearsal, use an isolated recorder
fixture rather than disrupting the active staging ledger.

### A3 immutable administration audit

The repository contains the A3 implementation, but merging it does not change
an existing host. Do not enable it during an ordinary deployment. Production
still uses the compatibility database identity until its own reviewed rollout;
staging moved API and worker together to the separate `bookpile_app` LOGIN and
accepted the immutable boundary on 2026-11-24.

The ledger lives in the private `admin_audit` schema. `append_entry` obtains a
row lock, allocates a contiguous sequence, uses database UTC time, hashes a
canonical payload with the preceding hash and commits the row plus chain state
atomically. The NOLOGIN roles are deliberately disjoint:

- `bookpile_runtime` operates ordinary application tables and has no audit
  schema access;
- `bookpile_admin_audit_writer` executes only `append_entry`;
- `bookpile_admin_audit_reader` selects normalized rows for future A4;
- `bookpile_admin_audit_backup` supplies all three ledger tables only to the
  existing encrypted-backup LOGIN;
- `bookpile_admin_audit_verifier` executes only `verify_chain`;
- `bookpile_admin_audit_retention` executes only fixed 365-day prefix expiry.

“Immutable” here is the reviewed application boundary: the API, worker,
writer, reader, verifier and retention identities cannot rewrite accepted
rows, and a broken chain is detected. A PostgreSQL superuser or root operator
remains a documented break-glass trust root and could defeat an in-database
ledger; A3 does not claim external WORM storage or protection from a fully
compromised host. Restricted migrator credentials, verifier alerts and
off-host encrypted backups provide the corresponding operational evidence.

`admin-audit` is an isolated non-root container with only the writer LOGIN. It
serves a mode-0600 Unix socket under `/run/bookpile-admin-audit`; the API and web
containers do not mount that socket. The installed root-owned
`/usr/local/sbin/bookpile-admin-audit` bridge accepts only
`append-host-evidence-access`, which is the fixed dependency used by D3-L.
Verifier and retention jobs use independent env files and one-shot containers.

#### Reviewed host transition procedure

Before running these steps, create and verify an off-site backup, retain IONOS
console access, and prepare rollback snapshots. Generate independent, URL-safe
random passwords for application, writer, verifier and retention. Never paste
them into chat or command-line arguments.

1. Copy the four new `.env.*.example` files to their non-example names, owned
   by the non-root deployment operator (`bookpileadmin` on staging) with mode
   `0600`; fill the writer/verifier/retention URLs and the role-provisioning
   secrets. Docker Compose reads these files before asking the daemon to create
   a container, so `root:root 0600` would make the documented non-root
   deployment fail. Root-run verifier and retention units can still read the
   operator-owned files. The real secret files and sanitized runtime files are
   explicitly ignored by Git and must never be force-added.
2. Add distinct `BOOKPILE_SERVER_APP_DATABASE_URL` and
   `BOOKPILE_SERVER_MIGRATOR_DATABASE_URL` values to `.env.staging`. Prepare
   `.env.staging.runtime` as a mode-`0600`, non-symlink copy of the application
   settings whose `BOOKPILE_SERVER_DATABASE_URL` is the app URL. It must omit
   `BOOKPILE_POSTGRES_PASSWORD`, both APP/MIGRATOR aliases, every database-role
   password and `BOOKPILE_RUNTIME_ENV_FILE`. Keep
   `BOOKPILE_A3_DATABASE_ROLES_ENABLED=false` until every file is validated;
   merely staging the two URLs must not switch the running application.
3. Pre-create `/run/bookpile-admin-audit` as UID/GID 10001 mode `0700` and
   install `server/deploy/tmpfiles.d/bookpile-admin-audit.conf` as
   `/etc/tmpfiles.d/bookpile-admin-audit.conf` (`root:root`, mode `0644`). Run
   `systemd-tmpfiles --create /etc/tmpfiles.d/bookpile-admin-audit.conf` and
   install the reviewed bridge as `root:root` mode `0755`. The tmpfiles rule
   recreates this volatile socket directory with the same ownership after each
   boot.
   Install the reviewed maintenance, operations-check and deep-check units with
   their explicit `BOOKPILE_RUNTIME_ENV_FILE` setting; staging substitutes the
   corresponding absolute `.env.staging.runtime` path.
4. Set the A3 switch to `true` and run the normal deployment. Its order is
   sanitized-runtime validation, migration, fixed LOGIN provisioning, an
   automatic least-privilege identity check, then application recreation. The
   migration preserves the existing `bookpile_backup` login's read access to
   the new ledger before this optional switch is enabled, so pre-deployment and
   scheduled full-database backups remain available during the transition. The
   deployment wrapper alone exports `BOOKPILE_RUNTIME_ENV_FILE`; API, worker
   and maintenance therefore never receive the PostgreSQL bootstrap password
   or migrator URL. If validation, provisioning or the identity check fails,
   application recreation does not begin.
   Disaster-recovery restores re-create the NOLOGIN groups, ownership and ACL
   contract after `pg_restore`, because portable per-database dumps deliberately
   omit cluster roles and privileges.
5. Re-run `check-bookpile-database-roles.py` inside the API and worker images
   as post-deployment evidence.
   Acceptance requires `superuser=false`, `runtime_member=true` and
   `admin_audit_access=false` for both.
6. Start only the `admin-audit` service under the `administration` profile;
   verify socket owner UID 10001 and mode `0600`. Install the verifier and
   retention units/timers plus the dedicated Healthchecks curl files.
7. Append synthetic attempted/succeeded/failed entries, run the verifier,
   prove writer and runtime LOGIN identities cannot select/update/delete or
   truncate, and confirm an encrypted backup includes the audit schema.
8. Run one bounded D3-L fixture and then one retained-event rehearsal. Confirm
   that audit rows contain no IP, secret or private catalogue content.
9. Confirm Healthchecks recovery, application health, deep reconciliation and
   normal human use before recording A3 acceptance.

The verifier runs every 15 minutes at `09,24,39,54` UTC, staggered from the
other quarter-hour checks and the daily encrypted backup. It emits only health,
row count and final sequence; hashes and database errors remain local. Any
malformed output, missing sequence, changed row/link/state, unavailable database
or failed external signal fails the oneshot and sends the dedicated critical
failure signal. Retention runs daily and first verifies the whole chain; it cannot take
an operator-supplied cutoff or delete a non-contiguous subset.

#### Staging A3 acceptance — 2026-11-24

Revision `55953a7e4eb12ddee0a8569960a7bae5f92dec44` enabled the reviewed
credential split. API and email worker both ran as `bookpile_app`, were members
of `bookpile_runtime`, were not superusers and had no `admin_audit` schema
access. The isolated writer socket was UID/GID 10001 mode `0600`; its LOGIN had
only schema usage and execution of `append_entry`, with no SELECT, UPDATE,
DELETE or TRUNCATE privilege. The runtime LOGIN could not enter the schema.

Three synthetic attempted/succeeded/failed entries produced a healthy chain.
The installed D3-L command then listed one retained event without an IP and
revealed exactly that event by its 64-hex keyed identifier; the address was
validated but omitted from the transcript. A later operator-facing repeat
confirmed that a root administrator can deliberately see the selected address;
the value was again not copied into the acceptance record. The immutable audit
therefore controls and records disclosure rather than pretending to constrain
the host's root account. The first rehearsal finished at sequence 7, all seven
rows verified and an aggregate inspection found zero forbidden privacy-field
names.

Encrypted backup `2ae2a384-56d4-4be8-8f02-e6ad4539dadb` verified 433 private
objects and an authenticated manifest containing three ledger rows plus one
chain-state and one retention-checkpoint row. The dedicated critical
Healthchecks signal passed one controlled failure and recovery. Verifier and
retention timers were enabled, retention deleted zero current rows, deep
reconciliation reported 433 expected and stored objects, all D6 policies
remained enforced, systemd reported no failed units and normal authenticated
use passed.

After the normal deployment wrote its successful target marker, the printed
multi-command recovery recipe was plausibly pasted back into the shell with the
deployment transcript, restoring the previous release. No deployment defect
was established and no further causal investigation is required. Operators
independently validated the new image and `bookpile_app` credential, realigned
only the non-secret release references and performed one controlled recreation.

The deployment output now retains the snapshot paths but exposes only one
rollback entry point:

```bash
bash server/deploy/rollback-staging.sh
```

The assistant accepts no path or revision arguments. It reads the protected
latest-deployment marker, validates that the live environment still matches
that marker and that both snapshots are regular mode-`0600` files inside the
deployment directory, then displays the current and restore revisions. It does
nothing until the operator types `ROLLBACK` exactly. It recreates only API,
email worker and web, verifies revision-linked public health and the deep check,
and never downgrades migrations or restores data. If any confirmed rollback
step fails, it restores the saved forward environment and recreates the forward
application.

Inspect recent scanner evidence on the host without copying the full file:

```bash
docker compose --env-file server/.env.staging \
  -f server/compose.production.yaml \
  exec -T web sh -c 'grep -F scanner_probe /data/access.log | tail -n 20'
```

Example systemd units and timers live in `server/deploy/systemd`: backup daily,
maintenance hourly, lightweight checks every 15 minutes, defensive metric
collection every 15 minutes, backup freshness every 15 minutes and full
private-object reconciliation daily.

Install copies without the `.example` suffix, correct `WorkingDirectory`, run
`systemctl daemon-reload`, enable the timers, and connect unit failure to the
chosen paging route. Monitoring evaluates exit status; a verified backup older
than 25 hours is unhealthy.

#### Staging rollback and forward deployment on 2026-11-25

The operator recorded the following results on BOOKPILE Server staging.

1. **Initial deployment.** Staging started at
   `55953a7e4eb12ddee0a8569960a7bae5f92dec44`. The operator deployed
   `5f0fe5c7b704c9c8ec648c74650e48db757810ca` with `deploy-staging.sh`.
   The script created and verified pre-deployment backup
   `99b14654-0f13-4333-872d-bd86f027072c`. Public liveness, readiness and
   the deep check passed. Reconciliation found all 433 expected private objects.
2. **Confirmed rollback.** The operator ran `bash server/deploy/rollback-staging.sh`.
   The assistant displayed `5f0fe5c` as current and `55953a7` as the restore
   target. The operator typed exactly `ROLLBACK`. The assistant restored API,
   email-worker and web without restoring the database or downgrading migrations.
   The restored A3 identity reported `application_role=bookpile_app`,
   `healthy=true`, `runtime_member=true`, `superuser=false` and
   `admin_audit_access=false`. Both `/health/live` and `/health/ready` reported
   `55953a7`. The deep check passed with 433 expected and 433 stored private
   objects, zero missing, zero mismatched and zero orphaned.
3. **Forward deployment.** Preflight identified `55953a7` as current and
   `5f0fe5c` as the target. The second deployment created and verified
   pre-deployment backup `3b425ff8-9df9-4aef-9350-3ca43aa8b3af` and
   returned staging to `5f0fe5c`.
4. **Checks after redeployment.** The D7 baseline reported `healthy=true` on
   `5f0fe5c`. All eight scenarios passed (deployment identity and health,
   public navigation, application containers, deep reconciliation, edge
   enforcement, defensive metrics, host services and privacy sources).
   D6 live, ready, scanner and volume policies remained in `enforce` mode.
   The operator signed in, browsed the catalogue and made a normal edit.

### External backup dead-man switch (staging)

The external check `BOOKPILE staging - backup diario` expects the daily
02:17 UTC backup with one hour of grace and sends email to the independent
operator mailbox. The Healthchecks ping URL is a bearer secret: keep it only
in `/etc/bookpile/healthchecks-backup.curl`, root-owned, mode `600`; never put
it in a unit, command argument, Git, logs or chat. The reproducible templates
are `server/deploy/healthchecks-backup.curl.example` and
`server/deploy/systemd/bookpile-backup-healthchecks.conf.example`.

Install the curl config and the latter as a systemd drop-in named
`/etc/systemd/system/bookpile-backup.service.d/10-healthchecks.conf`, then
`systemctl daemon-reload` and `systemd-analyze verify bookpile-backup.service`.
The drop-in sends an empty HTTPS GET only after a successful backup. Its
`ExecStartPost=-` deliberately ignores a ping/network failure so a verified
snapshot is not reclassified as failed. A missing ping, failed job, stopped
timer or lost host causes Healthchecks to alert after grace. Test first with
the protected curl configuration, then with a real oneshot; prove an external
email notification using a disposable check or Healthchecks' notification test
without corrupting a real backup. This is not website-uptime monitoring.

### External hourly-maintenance dead-man switch (staging)

The external check `BOOKPILE staging - mantenimiento horario` follows the
staging `*-*-* *:11:00` systemd timer in UTC. Configure it as an hourly cron
check with 30 minutes of grace. A run taking longer than that is itself
operationally abnormal even though systemd retains a one-hour hard timeout.
Keep its distinct bearer URL only in
`/etc/bookpile/healthchecks-maintenance.curl`, root-owned and mode `600`.
Reproducible examples are
`server/deploy/healthchecks-maintenance.curl.example` and
`server/deploy/systemd/bookpile-maintenance-healthchecks.conf.example`.
Install the latter as
`/etc/systemd/system/bookpile-maintenance.service.d/10-healthchecks.conf`.

The drop-in sends success only after the complete maintenance command exits
zero. A cleanup coordination failure, object-provider failure, stopped timer
or lost host therefore produces no ping and becomes externally visible before
the next hourly run can mask it. `ExecStartPost=-` keeps a Healthchecks outage
from changing an otherwise successful maintenance result. Validate the unit
with `systemd-analyze verify`, exercise a successful oneshot, and prove the
operator email route with Healthchecks' notification test; never manufacture
a failure against live private objects.

### View operational health in the Server console

Open **View operational health** in `/admin-access` after opening the admin
session with a passkey. **Refresh results** reads the latest available results.
It runs only the same lightweight dependency probes as `/health/ready`.
The other sections display results from the existing scheduled checks:

- **Backup freshness** shows the result and the age at the time of the
  freshness check.
- **Email queue** shows failed and overdue outbox counts. It measures the
  queue's health. External delivery monitoring remains separate.
- **Deep reconciliation** shows aggregate expected, stored, missing, orphaned
  and mismatched private-object counts.
- **D5 indicators** show the eight totals from the existing 15-minute
  collector and the fixed readiness `503` breakdown across revisions. HTTP
  `503` responses also contribute to the HTTP `5xx` total.

Each section shows its check time when available. Backup, email and D5 reports
expire after 35 minutes. Deep reports expire after 27 hours. An absent or
invalid report displays **No data**. An expired report displays **Out of date**
with its timestamp and without its totals.

For an explicitly authorized rollout, install
`server/src/bookpile_server/console_health.py` as the root-owned
`/usr/local/libexec/bookpile-console-health.py` before updating any units.
Create the dedicated root-owned directory `/var/lib/bookpile/console-health`
with mode `0755`. The API mounts only that directory, read-only. Report files
contain allowlisted fields and are replaced atomically. The wrapper preserves
the underlying command's stdout and exit status, including the input to the
D5 alert evaluator. If publication fails, the last published report ages out
and the existing alerts continue to use their normal signals.

Update the installed backup-check, operations-check, deep-check and
defensive-metrics units to invoke the helper, preserving the environment,
working directory, schedule, drop-ins and monitor destinations already
approved for that host. Verify the unit definitions before reloading systemd.
During acceptance, compare the console with the existing check results, verify
the report mount is read-only and confirm the timers and external signals
still work. The admin view exposes aggregate results only. The API needs no
access to Journald, Docker, the backup repository or the A3 audit schema.

### External lightweight-operations dead-man switch (staging)

The external check `BOOKPILE staging - operaciones` follows the staging
`*:0/15` systemd timer in UTC with ten minutes of grace and uses the same
verified operator-email integration. Keep its distinct bearer URL only in
`/etc/bookpile/healthchecks-operations.curl`, root-owned and mode `600`.
Reproducible examples are
`server/deploy/healthchecks-operations.curl.example` and
`server/deploy/systemd/bookpile-operations-check-healthchecks.conf.example`.
Install the latter as
`/etc/systemd/system/bookpile-operations-check.service.d/10-healthchecks.conf`.

The drop-in sends success only after `bookpile-maintenance check` exits zero.
An unhealthy database, overdue deletion cleanup, overdue/failed email, stopped
timer or lost host therefore produces no ping and becomes externally visible
after the grace period. As with backup monitoring, `ExecStartPost=-` prevents
a Healthchecks outage from changing BOOKPILE's own check result. Validate every
manual edit with `systemd-analyze verify` before relying on the monitor.
Deletion cleanup is considered overdue only 75 minutes after its recovery
window closes. This gives the hourly maintenance job one complete interval plus
scheduling headroom; a pending deletion inside that grace period is expected,
not an operational failure.

The daily deep reconciliation has a separate check named
`BOOKPILE staging - reconciliación privada diaria`. It follows
`*-*-* 04:05:00` UTC with two hours and fifteen minutes of grace, allowing the
two-hour unit timeout as the private inventory grows. Its protected config is
`/etc/bookpile/healthchecks-deep-check.curl`; install
`bookpile-deep-check-healthchecks.conf.example` as the service's
`10-healthchecks.conf` drop-in. It reports success only after database/outbox/
deletion checks and the complete private-object count/hash reconciliation pass.

### Host capacity thresholds

Install `server/deploy/check-host-capacity.sh` as
`/usr/local/sbin/bookpile-host-capacity-check` mode `755`, and install the
matching service/timer examples without the `.example` suffix. The lightweight
host check runs at minutes 7, 22, 37 and 52 so it does not overlap the aggregate
application check. It fails when root-disk or inode use reaches 85%, available
memory falls below 512 MiB, or 15-minute load exceeds twice the online CPU
count. Environment overrides exist for every threshold. Output is aggregate
JSON only; it contains no paths below `/`, process names or user data.

The external `BOOKPILE staging - capacidad del VPS` Healthchecks check uses the
same `*:7/15` UTC schedule with ten minutes of grace. Keep its bearer URL in
`/etc/bookpile/healthchecks-capacity.curl`, root-owned and mode `600`, and
install `bookpile-host-capacity-healthchecks.conf.example` as the capacity
service's `10-healthchecks.conf` drop-in. Disk includes Docker layers/build
cache because Docker is stored on the root filesystem. Zero swap is reported
as evidence but is not itself unhealthy; decide swap separately from alerting.

### Privacy-safe defensive metrics

For the eight-metric contract, coordinate the API image, host collector,
alert evaluator, console health wrapper and D7 harness in one authorized
release. The image adds a sibling field to the existing lease response.
The previous collector ignores it and continues seven-metric monitoring.
Upgrade the image first, then update the host tools together between runs.
On authorized rollback return the host tools to the matching version first.
A new collector with an old image or mismatched collector and evaluator
must fail without signalling recovery. An old health snapshot cannot supply
the new total. Verify a fresh eight-metric report before claiming coverage.
Historical step-up rejections without revisions invalidate collection until
they leave the window. Investigate missed pings and verify the next run.

For a step-up alert, use the email UTC time to identify the preceding
collection window manually. Check the latest D5 total in Service Health.
Select the corresponding local interval in Security incidents and review
the rejection count alongside health and probe events. Allow for mail delay
when comparing the manually selected interval with the collection window.
A rejected proof alone does not establish who attempted verification.
Acknowledge warnings within four hours and critical alerts within 30 minutes.

Install the D5 host collector and its 15-minute systemd schedule:

```bash
sudo install -o root -g root -m 0755 \
  server/deploy/collect-defensive-metrics.py \
  /usr/local/sbin/bookpile-defensive-metrics
sudo install -o root -g root -m 0644 \
  server/deploy/systemd/bookpile-defensive-metrics.service.example \
  /etc/systemd/system/bookpile-defensive-metrics.service
sudo install -o root -g root -m 0644 \
  server/deploy/systemd/bookpile-defensive-metrics.timer.example \
  /etc/systemd/system/bookpile-defensive-metrics.timer
sudo systemctl daemon-reload
sudo systemd-analyze verify \
  bookpile-defensive-metrics.service bookpile-defensive-metrics.timer
sudo systemctl enable --now bookpile-defensive-metrics.timer
sudo systemctl start bookpile-defensive-metrics.service
sudo systemctl status bookpile-defensive-metrics.service --no-pager -l
```

The root-owned collector reads the minimized API journal, the Caddy `/data`
volume and an application-generated aggregate of recent lease events. It emits
one aggregate-only JSON record and exits non-zero if any source cannot be read
or validated. Inspect only that normalized output:

```bash
sudo journalctl -u bookpile-defensive-metrics.service \
  --since "20 minutes ago" -o cat --no-pager | tail -n 5
```

Confirm all eight names in `docs/DEFENSIVE_METRIC_CATALOGUE.md` are present,
including zero-valued families. Reject the rehearsal if output contains an IP,
`client_key`, request URL/query, identifier or private value.

The binding warning/critical table and response ownership are in
`docs/DEFENSIVE_METRIC_CATALOGUE.md`. Configure two Healthchecks checks named
`BOOKPILE staging - D5 warning` and `BOOKPILE staging - D5 critical`, both with
cron `4,19,34,49 * * * *`, UTC, ten minutes of grace and the verified
operator-email integration. This mirrors the systemd schedule and also alerts
when collection itself stops. Healthchecks deduplicates repeated failure pings
because email is emitted on status transition, not on every ping.

Install the evaluator beside the collector:

```bash
sudo install -o root -g root -m 0755 \
  server/deploy/evaluate-defensive-alerts.py \
  /usr/local/sbin/bookpile-defensive-alerts
```

For each check, copy the matching `warning` or `critical` open/recovery curl
examples from `server/deploy/`, replace only the UUID, and install the resulting
four files in `/etc/bookpile` with owner `root:root` and mode `600`. The open
configuration uses the check's `/fail` URL; recovery uses the same UUID without
`/fail`. Never paste these bearer URLs into source, logs or chat.

Reinstall `bookpile-defensive-metrics.service.example`, run `daemon-reload` and
verify the unit. Its pipeline now records the normalized metric document and a
second aggregate alert-evaluation document. A notification failure fails the
oneshot; the missed scheduled ping then remains externally visible.

Before acceptance, use disposable fixture totals to prove exactly one warning,
one critical alert, no duplicate mail on a second identical evaluation and
recovery of both channels. Confirm the warning and critical email receipts and
their recovery receipts contain only aggregate metric names and counts. Restore
healthy state and remove all fixture input afterward.

### Staging D5 metric-source acceptance — 2026-10-28

Revision `3aa18f68be231be8530a1a81bad8c9c1202338ad` installed the root-owned
collector and its `*:4/15` timer after verified backup
`df837c4d-3eeb-43c7-9872-5e3b659ef4af`. Unit verification was silent and both
manual collections completed with `0/SUCCESS`. The initial output contained
all seven aggregate metric families with zero totals. A single controlled
`/.env` request returned `404`; the following collection contained one
`scanner_probes` event attributed to fixed scope `scanner_probe` and the exact
deployed revision.

An independent parser accepted the exact metric-name set, the 15-minute window,
the five-failure validation threshold and `privacy=aggregate_only`, and rejected
the presence of client keys, raw addresses, authorization/cookie/query fields
or user/library/object identifiers. Deep reconciliation remained healthy at
438 expected and 438 stored objects. This accepts the D5 metric source only;
the alert layer is accepted separately below. `temporary_bans=0` is the
expected pre-D6 state, not evidence of an enabled edge ban.

### Staging D5 alert acceptance — 2026-10-29

Revision `b7d46d577c387e237151d1a06792369be2e56e2d` installed the fail-closed
evaluator and two scheduled Healthchecks channels. A healthy manual collection
completed with `0/SUCCESS`, retained the seven-family metric document in
journald and sent success to warning and critical. The disposable aggregate
fixture then proved one warning email, no duplicate after an identical warning,
one critical email, no duplicate after an identical critical and receipt of
both recovery notifications. Both external checks were green at the end.

The privacy inspection found no client key, address, authorization, cookie,
query, user, library or object field. Deep reconciliation remained healthy and
the operator confirmed normal authenticated catalogue use. The fixture used
only aggregate evaluator input and created no application rows, security events
or traffic. This accepts D5 alert delivery, provider-level deduplication and
recovery in staging; the future `SYSTEM_ADMIN` presentation remains separate.

Readiness `503` diagnostics are deliberately bounded. The minimized
`http_request` event may add `failed_check` only for `/health/ready` status
`503`, with value `database`, `private_objects` or
`database_private_objects`. The host collector maps that value to the matching
`readiness_*` aggregate scope and rejects a missing, unknown or out-of-context
label. Operators may use the scope to identify the failed dependency, but must
not add exception messages, database details, storage endpoints or credentials
to the request journal.

The request log identifies the new contract as `schema_version=2`. The host
collector accepts an unversioned historical readiness `503` only as
`readiness_legacy_unknown` so a 15-minute collection window spanning deployment
does not fail. It rejects a missing label from schema v2 and every unknown
schema version. This compatibility scope is evidence from the previous image,
not an allowed output for a new request.

### Staging readiness-diagnostic acceptance — 2026-11-05

Revision `6b6a85a4637de7e10aec1706b70bdc1f37eb33b3` was deployed after verified
backup `a153e9d6-db32-497f-9706-586bdf839395`. The root-owned collector was
reinstalled from that revision, its unit verification was silent and a normal
manual collection completed with `0/SUCCESS`, healthy warning/critical signals
and the 15-minute timer active.

An ephemeral container using the deployed API image injected database-only,
private-object-only and combined dependency failures without disconnecting the
real services. Each returned a synthetic readiness `503` carrying schema v2 and
only its bounded `failed_check` value. The installed collector evaluated the
three events separately and emitted exactly `readiness_database`,
`readiness_private_objects` and `readiness_database_private_objects`, all on the
deployed revision. Output inspection rejected client/request identifiers,
failure labels, exception text, endpoints and credentials. The rehearsal did
not invoke the alert evaluator, create application data or retain its temporary
files. Public liveness/readiness, a 433/433 deep private-object reconciliation
and normal authenticated use passed afterward.

### External server error reporting

BOOKPILE uses a separate Sentry project in the EU region for unexpected API
and email-worker exceptions. Configure only
`BOOKPILE_SERVER_ERROR_REPORTING_DSN`; keep the DSN in the protected runtime
environment and never commit or paste it into logs or chat. The integration is
deliberately manual: Sentry's default and auto-enabled integrations, tracing,
breadcrumbs, request bodies, local variables and default PII collection are
disabled. Source-code context is also disabled so stack frames cannot transmit
nearby source literals.

Every event passes through an application-owned final scrubber. It removes the
request, user, breadcrumbs, contexts, extras, log message, hostname and thread
fields; replaces exception messages with `[redacted]`; and discards every tag
except the `bookpile.*` correlation, component and deployment-revision tags.
The technical exception type and stack frames remain. This prevents library
names, object keys, email addresses, URLs, queries, cookies, tokens and database
values from becoming observability data.

After deploying a configured image, send one controlled event without causing
a public failure:

```sh
docker compose --env-file server/.env.staging \
  -f server/compose.production.yaml run --rm --no-deps api \
  bookpile-error-reporting
```

The command must return `configured: true`, `sent: true` and an event ID. In
Sentry, confirm the matching event uses the expected environment/release and
contains only redacted exception text plus the three allowed BOOKPILE tags.
Exercise the email notification route from that project as well. Browser-side
telemetry is intentionally outside this server operations boundary; adding it
later requires a separate CSP, source-map, consent and privacy review.

Staging acceptance passed on 2026-09-17 at revision `bc1ac4b`. The controlled
probe reached the EU project and the operator mailbox. Inspection showed the
expected redacted exception, environment/release and three `bookpile.*` tags;
it contained no source context, user, request, breadcrumb or private data.

### External public availability

The Sentry uptime monitor `BOOKPILE staging - disponibilidad pública` actively
requests `https://staging.bookpile.gal/health/ready` from outside the VPS. The
operator confirmed it active on 2026-09-17. A successful response proves the
public DNS/TLS/Caddy path, API process, PostgreSQL connection and private-object
store together. Its JSON response contains only aggregate readiness and the
deployment revision. This complements the server-originated Healthchecks
dead-man switches, which cannot by themselves prove public reachability.

Operational JSON contains only aggregate counts, UUIDs for queued mail/backups,
revisions and states. It must not contain usernames, email addresses, object
keys, library names, request queries, tokens or decrypted payloads. Caddy access
logging remains disabled until a tested redaction format can remove query data.

## Edge and host

Caddy is the sole public process and automatically provisions HTTPS. The checked
configuration caps request bodies at 110 MB, removes server identity, applies a
strict same-origin CSP and browser isolation headers, and bounds upstream dial
time. A 15-minute response-header allowance remains temporarily necessary for
synchronous 100 MiB import inspection; background processing could lower it.

For new hosts follow the [SSH and provider firewall procedure](SERVER_PRODUCTION_RUNBOOK.md#ssh-and-provider-firewall).
Keep the provider console and independent key-only sessions available through
verification. The existing D6 controls remain separate from SSH.

The staging IPv4 address has an active IONOS external firewall policy: only
incoming TCP 22, 80 and 443 remain allowed after removing unused 8443/8447
rules on 2026-09-16. Public readiness and a fresh SSH connection passed after
the change. UFW remains inactive; Docker-published ports can bypass UFW, so do
not treat it as a substitute for the external policy. No public 5432/8100
listeners or allow rules were observed. The operator elected to keep TCP 22
reachable from different devices. Effective `sshd -T` output on 2026-09-16
showed public-key authentication enabled and both password and keyboard-
interactive authentication disabled. No global IPv6 address was configured;
the beta will not use IPv6 or an `AAAA` record. Preserve key-only SSH,
provider MFA, unattended OS security updates with controlled reboot
notification, and separate staging and production hosts/secrets. Recheck the
IPv6 firewall if a public IPv6 address is ever assigned.

### Staging host maintenance acceptance — 2026-10-20

The controlled UTC maintenance window installed 35 pending Ubuntu/Docker
updates with no removals or held packages and rebooted staging from kernel
`6.8.0-139-generic` into Ubuntu 24.04.5 kernel `6.8.0-147-generic`. A fresh
verified backup (`bd4cabcb-edac-47a0-ab2c-c64fdbc7e595`) preceded the update.
Docker 29.9.1, containerd 2.4.2 and Compose 5.6.0 recovered all application
services automatically. Package audit, boot errors and failed systemd units
were empty; all six BOOKPILE timers survived. Public health, Healthchecks,
Sentry uptime and a 435-object deep reconciliation passed after reboot.

One redacted Sentry `OperationalError` from the email worker occurred at 19:10
UTC while Docker restarted and PostgreSQL was temporarily unavailable. It had
one event, no post-reboot recurrence and healthy worker/outbox checks, so it is
recorded as expected bounded maintenance impact rather than an application
defect.

The effective unattended policy refreshes package lists and applies the
configured Ubuntu base/security origins daily. `noble-updates`, automatic
distribution upgrades and automatic reboots remain disabled. A required reboot
is instead announced and performed manually only after a fresh verified backup,
simulated package plan, healthy pre-check and confirmation of console/SSH
recovery access; repeat the I1 post-reboot checks before closing the window.

Post-reboot listener and independent workstation evidence confirmed only TCP
22, 80 and 443 reachable. TCP 5432 and 8100 were closed/filtered, no global
IPv6 address was assigned, and key-only SSH remained effective. Public IPv6
must remain disabled until its firewall acceptance is completed.

### Staging host maintenance acceptance — 2026-11-21

The controlled UTC maintenance window started from application revision
`8681becd72a70be69f96a781e442d06ff324434f` and verified backup
`25d0803a-c2c4-424a-8a03-03820b624c7f`. The backup contained all 433 private
objects and a 263,670-byte database dump. APT reported no held packages; its
simulation and execution upgraded 24 packages, installed six new kernel
packages and removed none. Eleven `systemd`/`udev` packages remained deferred
by Ubuntu phasing and were not forced.

Docker 29.10.0, containerd 2.4.2 and Compose 5.8.0 recovered all application
containers before the controlled reboot. Rebooting at 10:35 UTC activated
kernel `6.8.0-151-generic`; the reboot-required marker cleared and no systemd
unit failed. The database, API, email worker and web container recovered
automatically. Public live/readiness, Healthchecks, normal login and mutation,
and deep reconciliation of all 433 private objects passed. All seven BOOKPILE
timers retained a next run. Fail2ban restored exactly the live, ready, scanner
and edge-volume enforcement jails, and the dedicated nftables table restored
the corresponding four ten-minute sets and public-web drop rules without
matching SSH.

Sentry captured two handled, privacy-redacted email-worker database connection
failures: one while Docker restarted at 10:30:51 UTC and one when the host
reboot began at 10:35:14 UTC. Both coincide with intentional PostgreSQL
unavailability, the durable outbox and worker recovered, and no event recurred
after the new boot. They are accepted as bounded maintenance effects rather
than application defects.

### External readiness incident — 2026-11-25

During provider-reported DNS maintenance, Sentry uptime recorded a public
readiness timeout before any HTTP status, TCP connection or TLS handshake was
available. Independently, BOOKPILE's privacy-safe 15-minute metrics recorded
only `/health/ready` `503` responses with scope `readiness_private_objects`;
there was no database-readiness group. Affected windows contained between 3
and 82 responses and returned to zero without an application deployment.

The evidence proves temporary private-object readiness loss and a coincident
external reachability failure. It is compatible with a shared DNS cause but
does not establish one conclusively. Public readiness, external monitoring and
normal authenticated use recovered. Treat a recurrence by comparing the
bounded readiness scope with provider status and public DNS/TCP/TLS evidence;
do not infer a database fault from the generic `5xx` view, which includes the
same `503` events.

Authentication limits are atomic PostgreSQL counters, so API workers share
them. Stock Caddy has no distributed rate-limit module; do not silently replace
this with per-process edge counters. Additional volumetric protection may be
selected with the hosting provider in 9F.

### Costly-operation limit rehearsal

Inspect the privacy-safe aggregate state of import/export limits and leases:

```sh
docker compose --env-file server/.env.staging \
  -f server/compose.production.yaml exec -T api \
  bookpile-defensive-limits status
```

After an ordinary import/export smoke test, one controlled rehearsal may cross
every costly-operation user and library threshold:

```sh
docker compose --env-file server/.env.staging \
  -f server/compose.production.yaml exec -T api \
  bookpile-defensive-limits rehearse --confirm STAGING-LIMIT-REHEARSAL
```

The rehearsal refuses production, `off` mode and missing confirmation. It uses
fresh random identifiers and creates only hashed limit buckets and aggregate
security events: no account, library, archive or object is created. In
`observe`, all requests proceed and each of the six scopes must emit
`rate_limit_observed`; in `enforce`, the final request for each synthetic user
and library must be rejected and emit `rate_limit_blocked`. Re-run `status` and
retain both JSON outputs with the deployment revision as acceptance evidence.

The general `/api/*` client-IP ceiling has a separate rollout switch:
`BOOKPILE_SERVER_GENERAL_API_LIMIT_MODE`. Keep it `off` on first deployment,
then select `observe` in staging without changing the already accepted costly-
operation mode. `bookpile-defensive-limits status` reports its
`general_api_ip` bucket/event evidence and the configured 600/minute threshold.
Only exact `/api/*` traffic is counted; public health and frontend/static paths
remain independent. Move this policy to `enforce` only after a bounded public-
path burst produces one revision-labelled observation event and normal
navigation remains healthy.

Specific interactive-operation controls have independent rollout switches:
`BOOKPILE_SERVER_BIBLIOGRAPHIC_LOOKUP_LIMIT_MODE`,
`BOOKPILE_SERVER_COVER_UPLOAD_LIBRARY_LIMIT_MODE` and
`BOOKPILE_SERVER_REARRANGEMENT_LIMIT_MODE`. Deploy them as `off`, move all
three to `observe` for the first staging rehearsal, and run:

```sh
docker compose --env-file server/.env.staging \
  -f server/compose.production.yaml exec -T api \
  bookpile-defensive-limits rehearse-specific \
  --confirm STAGING-SPECIFIC-LIMIT-REHEARSAL
```

The command uses fresh synthetic keys, never calls an external bibliographic
provider and never writes catalogue, object or physical-library data. Retain
its correlation ID, revision and five observed events. Bibliographic IP/library
and cover-library controls may then move to `enforce` and must each produce one
correlated blocked event in a second rehearsal. Keep rearrangement in `observe`
until automated normal preview/apply interaction remains below 30/user/minute
and 60/library/minute (25% of its thresholds). Roll back only the affected mode
to `observe` or `off`, recreate the API, and verify live/ready plus the relevant
normal workflow; do not delete shared counters.

### D7 defensive regression harness

The CI profile consolidates the previously separate defensive regressions into
eight named scenarios and emits one aggregate JSON result tied to the full Git
revision. Run it from the repository root with the Server development
dependencies installed:

```sh
python server/scripts/run-d7-defensive-harness.py \
  --revision "$(git rev-parse HEAD)" \
  --output .bookpile-runtime/d7-ci-report.json
```

The profile covers ordinary navigation and API bursts, scanner and health
separation, forged forwarding headers, native IPv6 and IPv4-mapped IPv6,
fixed-window expiry, lease loss and disconnected exports, multiple users behind
one client, multiple Owners sharing a library limit, valid foreign identifiers
and secret/private-value redaction. It continues after an individual failure so
the report identifies every failed scenario, then exits nonzero if any scenario
failed. The report is deliberately aggregate-only: it contains scenario names,
status, target counts, durations and revision, but no test output, address,
identifier, path, token or private value.

The dedicated GitHub Actions job prints and validates the JSON in its
revision-linked job log. The separately confirmed staging profile below supplies
the host-side evidence required around enforcement changes.

The staging profile is passive: it does not generate scanner, health or volume
bursts and it does not change a jail or firewall rule. It verifies the deployed
revision and public health, the public root, the four application containers, a
deep reconciliation, the exact expected Fail2ban and nftables policy, the seven
defensive aggregates, required host units and the minimized Caddy log. Run it as
root because it reads protected host evidence and stores the aggregate report in
`/var/lib/bookpile/d7-evidence`, a root-owned `0700` directory whose report files
are `0600`:

```sh
deployed_revision="$(
  curl -fsS https://staging.bookpile.gal/health/live |
  python3 -c 'import json,sys; print(json.load(sys.stdin)["revision"])'
)"

sudo python3 server/scripts/run-d7-staging-harness.py \
  --phase baseline \
  --expected-revision "$deployed_revision"
```

The allowed phases are `baseline`, `before_enforcement_change` and
`after_enforcement_change`. Defaults describe the accepted staging policy in
which live, ready, scanner and volume are all `enforce`; when rehearsing a
different reviewed state, pass the corresponding `--expected-live`,
`--expected-ready`, `--expected-scanner` or `--expected-volume` value. A mismatch
fails closed rather than silently recording the observed state as accepted.

The script executes every scenario even if one fails, writes the complete
aggregate result, and exits nonzero if any scenario failed. A successful report
does not replace the short authenticated human check: login, ordinary catalogue
navigation and one normal mutation must still be confirmed after a deployment
or enforcement change. Traffic-generating threshold rehearsals remain separate
and retain their own explicit confirmation phrases.

The first complete staging rehearsal was accepted on 2026-11-23. Harness
revision `2df848c5cd498b339599b37ff2e62305add2736f` checked deployed revision
`ed20b1b3a8d59a1022e3353bcc3dd4e1685f4aca` at baseline and before and after
both sides of an edge-volume `enforce -> observe -> enforce` transition. All five
reports passed all eight scenarios. The final state had the four reviewed jails
and all four policies in `enforce`; public health, Healthchecks, private-object
reconciliation and the authenticated human workflow were healthy. The evidence
directory was verified as `root:root 0700` and every report as `root:root 0600`.
This closes the initial D7 acceptance. Future enforcement-mode changes must
continue producing their own before/after reports and human confirmation.

Dependabot checks pinned npm, pip, GitHub Actions and Docker dependencies weekly.
No update is auto-merged: CI, migration compatibility and release review remain
mandatory. Registry-backed vulnerability scans require explicit authorization
because they disclose the dependency graph to that registry.

## Platform administration and break glass

`SYSTEM_ADMIN` is a separate platform role, not a library membership. Its
restricted web console is required before production under
`docs/adr/0017-system-admin-console.md`. It may
manage account invitations, account state, abuse controls and aggregate service
health. It must not implicitly read catalogues, maps, loans, readings, covers,
profiles or library audit contents. Owners remain the only ordinary principals
with private library authority.

Until that console passes acceptance, host-side commands remain authenticated
by OS/SSH access and production invitations are not authorized. The console is
available only to an explicitly enrolled operator, never by matching a username
or owning a library. It requires WebAuthn/FIDO2, an independent short admin
session, current step-up for sensitive actions, immutable operator audit and a
narrow backend command catalogue. It exposes normalized security/operational
events, not arbitrary raw logs, shell, Docker, SQL, environment secrets, tokens,
email content or user-private library data. Exact controls and acceptance
evidence are tracked only in `docs/BOOKPILE_MASTER_WORK_PLAN.md`.

### Offline platform role changes

Run this procedure only in an authorized host session, using the reviewed
compose project and installed API image for the selected environment. Migration
`0026_platform_roles` and the A3 role transition must already be in place. The
one-shot `platform-admin` service uses the existing host-only migrator trust root
for a single transaction that changes the assignment and appends the A3 event.
It leaves the D3-L writer bridge and API/worker database grants separate.

Provision `server/.env.platform-admin` as a mode-`0600` operator-only file from
[`.env.platform-admin.example`](../../server/.env.platform-admin.example). Put
the independent operator mailbox and authenticated TLS SMTP settings there.
Use a mailbox distinct from the target account's email. Keep the file outside
all application and audit-worker environment files. The Compose deployment
environment supplies the environment label and the existing explicit migrator
credential. Verify the project, target account UUID and destination environment
through the authorized host procedure before starting. Assignments are keyed by
the account UUID, and an existing Owner keeps ordinary library permissions.

From the reviewed deployment checkout, run this as the authenticated host
operator, substituting the normal deployment env-file path and the approved
opaque identifiers.

```bash
BOOKPILE_PLATFORM_ADMIN_ENV_FILE=.env.platform-admin docker compose --env-file "$BOOKPILE_DEPLOY_ENV" -f server/compose.production.yaml run --rm --no-deps --pull never platform-admin enrol "$TARGET_ACCOUNT_UUID" --operator "$OPERATOR_ID" --reason bootstrap
```

Enrolment requires an active, verified account. Type `ENROL <account UUID>`
exactly in the terminal, then enter the code sent to the operator mailbox. The
code is hidden at the prompt, is valid for ten minutes and permits one attempt.
Use the same form for revocation with `revoke`, the appropriate reason and
`REVOKE <account UUID>`. Revocation also accepts suspended accounts. The other
reason codes are `operator-change`, `access-retirement` and `incident-response`.
Keep the returned correlation reference and verify the result in A3. An
unconfirmed request or one that would leave the role unchanged records a failed
result after the typed confirmation. The assignment is committed only if the
success audit append commits.

The public account registration endpoint rejects reserved usernames in every
Server environment, including case and whitespace variants. Platform enrolment
works with an existing, active, verified account UUID and leaves its library
memberships in place.

### First platform passkey and admin session

Migration `0028_admin_webauthn_step_up` must be installed before enabling
`BOOKPILE_SERVER_ADMIN_WEBAUTHN_ENABLED=true` in the approved API runtime
configuration. Use the environment's canonical HTTPS origin in
`BOOKPILE_SERVER_PUBLIC_BASE_URL`. The passkey is scoped to that exact hostname
and origin, so staging and production use separate enrolments. Keep the
feature disabled during application rollback or while reconciling platform
assignments and credentials after a database recovery. Apply `0028` before
starting the new API. Its downgrade drops reverification state. Downgrading
through `0027_platform_admin_access` refuses to discard populated admin access
data. A restored snapshot preserves registered keys and discards pending
confirmations, challenges, sessions and reverifications.

Migration `0034_admin_recovery_storage` adds an initially empty, host-only
recovery-code digest table. It grants no access to the web runtime and enables
no issuance or recovery command. Revoking a platform assignment removes its
recovery records. The restore procedure deletes all records from this table,
including those unused when the backup was made, and reapplies the runtime
denial before returning. Do not retain restored codes for later use. A downgrade
through `0034` refuses to discard a nonempty table; an application rollback is
not permission to erase recovery records or downgrade the schema. Recovery
issuance and emergency procedures require separate operational acceptance.
For snapshots from before `0034`, restore verification compares the tables in
the restored schema with the encrypted manifest; it does not require the new
table to exist before the restored database is subsequently migrated.

Migration `0035_admin_recovery_state` adds host-only issuance and recovery state.
Restore removes that state and denies runtime access before service resumes;
downgrade refuses to discard it while populated.

For offline recovery issuance, the administrator must already have a registered
passkey and an active platform session. Start the `platform-admin` service with
entrypoint `bookpile-platform-recovery` and the `issue` action, using a unique
container name. Confirm the exact operation on the host. Enter a chosen file
passphrase privately; the command prints only the encrypted file path and a
non-secret reference. The file lives in an operator-only tmpfs and expires after
30 minutes; it is also removed when the container exits. No plaintext codes are
written on the host.

With the previously selected environment, account and opaque operator variables,
start the named interactive container on the host:

```bash
BOOKPILE_PLATFORM_ADMIN_ENV_FILE=.env.platform-admin docker compose --env-file "$BOOKPILE_DEPLOY_ENV" -f server/compose.production.yaml run --rm --name bookpile-recovery-transfer --no-deps --pull never --entrypoint bookpile-platform-recovery platform-admin issue "$TARGET_ACCOUNT_UUID" --operator "$OPERATOR_ID" --reason bootstrap
```

While that command waits, use a separate connection to stream the ciphertext from
the running container with `docker exec` and `cat` over SSH into an exclusively
created file on the operator's computer. Docker does not support `docker cp`
from a tmpfs mount. Verify the transferred file opens with an independent, trusted
Windows `age` executable, then make the identical paper copy privately. Do not
paste codes or the passphrase into evidence. In the admin panel select the
recovery-code passkey verification, then confirm both copies using the displayed
reference and enter the independent-email code in the host prompt. The command
activates the new set only if the passkey verification and email remain valid.
If the connection drops after activation, the audited `status` action reports
the active issuance reference without revealing codes. An unconfirmed file is
not an active set.

For example, from Windows with Python and SSH available, substitute the SSH
configuration alias, displayed reference and an existing private local directory
in this one-line command. It writes exclusively to a new local file; if SSH fails,
remove the incomplete local file before retrying. It never writes plaintext on
the server:

```powershell
python -c "import subprocess; f=open(r'C:\PRIVATE-DIRECTORY\recovery.age','xb'); p=subprocess.run(['ssh','STAGING-SSH-ALIAS','docker','exec','bookpile-recovery-transfer','cat','/run/bookpile-recovery/bookpile-recovery-REFERENCE.age'],stdout=f); f.close(); raise SystemExit(p.returncode)"
```

Open the file locally with the independently installed official `age` tool and
the chosen passphrase. Its decrypted contents are sensitive: use a private screen
and do not capture its output in logs or chat. The reference inside must match
the host prompt. After confirming the file and paper copies, verify the passkey
in the panel and type the displayed `SAVED <reference>` confirmation in the host
terminal. Complete the independent-email confirmation before it expires.

The host `recover` action checks the independent email before requesting one
recovery code. The same email code is required again when registering the new
passkey in the browser. Five incorrect recovery-code attempts cause a 15-minute
pause; five incorrect host email confirmations independently cause the same
pause. Blocked attempts do not extend either pause. `reissue` requires the reference of the incomplete
recovery and sends a fresh email without consuming another recovery code.
`emergency` is a separate explicit host action for loss of both passkey and
codes; it uses the independent email and invalidates every old recovery code.
Each action requires its exact typed confirmation, an active verified account,
the explicit platform assignment and immutable audit. These actions must be
rehearsed with synthetic identities and separately authorized before live use.

Sign into the target account normally and open `/admin-access` on the approved
origin in a current browser. If already signed in, first reload the ordinary
app to obtain the page cookie from the current-account request. Caddy checks
the current account, session and platform assignment before serving the page.
An ineligible request or a disabled feature receives a generic HTTP 404.
The page response is private and non-cacheable. Its Secure, HttpOnly cookie
is scoped to `/admin-access` and cannot authorize API requests.

From the authorized host session and with the same
configuration as [offline platform role changes](#offline-platform-role-changes),
prepare the first credential for its existing `SYSTEM_ADMIN` assignment.

```bash
BOOKPILE_PLATFORM_ADMIN_ENV_FILE=.env.platform-admin docker compose --env-file "$BOOKPILE_DEPLOY_ENV" -f server/compose.production.yaml run --rm --no-deps --pull never platform-admin prepare-passkey "$TARGET_ACCOUNT_UUID" --operator "$OPERATOR_ID" --reason bootstrap
```

Type `PREPARE-PASSKEY <account UUID>` exactly. The host records the result in
A3 and sends a confirmation to the independent operator mailbox. Enter the code
only on the approved `/admin-access` page within ten minutes. Complete the
authenticator's PIN or biometric verification. After registration, use the key
again to open the admin session. Keep the returned host correlation reference
for audit verification.

Only the first credential can be registered. A new preparation can be issued
after an unused code expires. Loss or compromise of the registered key requires
the authorized role revocation procedure, which removes the registered key,
challenge and session. A subsequent role enrolment requires a new preparation
and passkey registration. Ending the admin session leaves the normal account
session open. Checking the admin session extends the idle window to 15 minutes
within the fixed 30-minute maximum. A new admin sign-in replaces the previous
admin session for that account.

The Server API issues reverification options at `POST /api/v1/admin/access/step-up/options`
and accepts the signed assertion as `credential` at `POST /api/v1/admin/access/step-up/verify`.
Both requests require the canonical origin, ordinary and admin sessions, both
CSRF tokens and the current platform assignment. Each challenge is specific to
the admin session, expires after two minutes, and can be used for one assertion
attempt. Verification uses the registered key and requires authenticator PIN
or biometric verification. The server measures five minutes from successful
verification and rejects it at the five-minute boundary or when the admin
session expires. Starting another reverification invalidates the previous grant
immediately; cancellation or rejection requires a new successful assertion.
Checking the session does not refresh reverification.

Use the `AdminStepUp` dependency on each applicable platform action and keep
the action in the transaction that holds the admin access row lock. Each route
also enforces its own authorization, scope, audit and confirmation requirements.

### Consult the account directory

After signing in with the registered key, select **View accounts** in
`/admin-access`. The alphabetical list shows usernames, account states and
platform administrator assignments. Select a username to see the most recent
retained successful sign-in and the account's storage usage and quota. The
sign-in history is subject to the existing 180-day event cleanup. A missing
sign-in record or storage entitlement is shown as **No data**. Inactivity
alone does not identify a test account.

Usage includes the account's logical profile storage and its allocated shares
of active libraries. For a shared library, the directory uses only the share
charged to that account. Read-only library membership has no storage charge.
The directory exposes no email addresses, library details, book counts or
underlying security event records.

Both read-only queries require the current platform assignment, ordinary and
admin sessions, the approved origin and both CSRF tokens. Account identifiers
needed to request a detail stay in the request body. Successful query responses
are not cacheable. The queries leave the administrative expiry deadline intact.

### View platform storage quotas

Open **View storage quotas** in `/admin-access` after opening the admin session
with a passkey. The panel shows the sum of assigned account quotas, the bytes
already charged to those quotas, and the remaining logical quota across the
platform. **Refresh quotas** reads the latest figures.

The calculation uses the same logical account-data sizes and allocated shares
of active libraries as the existing account detail. Each allocated share contributes
once, including when a library has multiple Owners. Accounts without a stored
entitlement do not enter these totals. The remaining quota is the aggregate
accounting margin. Provider capacity and the space available to individual
accounts are measured separately.

The query requires the current platform role, ordinary and admin sessions,
the approved origin and both CSRF tokens. The response contains only the three
aggregate byte values and is served with `Cache-Control: no-store`. The query
does not extend the administrative session.

### Suspend, reactivate or sign out a Server account

Apply migration `0031_admin_account_actions` before using the actions in the
account detail. To expose suspension and reactivation, set
`BOOKPILE_SERVER_ADMIN_OPERATOR_EMAIL` in the approved API runtime configuration
to the separate operator mailbox. Use the existing authenticated TLS SMTP
configuration. The capability is unavailable if the mailbox is absent,
invalid or matches the acting administrator's ordinary account address.
Keep the offline platform-administration file and its migrator credential
outside the API runtime configuration.

Apply migration `0032_account_suspension_notice` and set
`BOOKPILE_SERVER_ACCOUNT_REVIEW_EMAIL` to a monitored support mailbox before
using suspension. This address is shared with the affected account and must
differ from the private operator-confirmation mailbox. Deploy the API and
email worker together. The suspension transaction queues the localized notice
with the user-facing reason and a reply address. Reactivation queues a separate
notice with a sign-in link. The worker cancels pending notices that no longer
match the account's status and suspension episode. On schema downgrade,
existing application and audit state is preserved and both types of notice
are removed from the queue.

The password-reset page continues to show its generic response for every
address. It queues the same notice for an existing verified suspended account,
at most once per hour per suspension, without generating a reset link. If the
original reason is unavailable for a legacy suspension, the notice invites
the recipient to contact the review mailbox for details. Keep addresses,
message bodies and replies outside test evidence and operator transcripts.

Open the intended account in **View accounts** and choose the action and a
reason. Use a disposable account for staging. The console permits these
actions on verified ordinary accounts. Platform administrators remain under
the offline platform-role procedure. Suspension closes all existing sessions
and prevents new sign-ins. Reactivation allows a fresh sign-in and keeps the
old sessions closed. **Sign out on all devices** closes existing sessions
while leaving the account active.

For suspension or reactivation, send the confirmation code and enter it from
the operator mailbox within ten minutes. Match the reference in the console
with the reference in the subject and body of the message. Requesting a new
code replaces the previous one. The code is bound to the current admin
session, target account, action and reason. A successful action consumes it.
All three actions prompt for the registered passkey before submitting the
change. A successful action consumes that reverification. Closing sessions
alone does not require the mailbox code.

The immutable audit entry records the operator, opaque target, action, reason
and result. A failure to commit the audit entry rolls back the account and
session changes. Restoring a backup clears outstanding confirmations. Removing
the feature through an application rollback does not revert account state or
revive old sessions.

### Create an account invitation from the console

Apply migration `0030_admin_invitation_creation` before exposing creation.
Open `/admin-access` with an active platform assignment and sign in with the
registered passkey. Under **Invitation management**, choose **Manage invitations**
and then **Create an account invitation**. Creation requires
a current administrative session. The additional passkey check applies to
revocation.

After success, copy the link and share it privately with the intended recipient.
The link is shown on this screen after creation and BOOKPILE stores only a
cryptographic digest of its registration secret. If clipboard access is blocked,
select and copy the displayed link manually. The console fills the invitation ID
in the revocation field. Keep that ID separately if you need to revoke the
invitation later. Anyone with the link can use it to open the normal registration
form. The first successful registration consumes it and starts the usual email
verification. An unused link expires after seven days.

The database commits the invitation and the `account_invitation.create` entry
in the immutable audit ledger together. The entry records the operator, the
invitation ID and the successful outcome. If the ledger rejects the entry,
creation fails and the console receives no link. Keep links out of operator
transcripts, screenshots and evidence.

### Revoke an account invitation from the console

Apply migration `0029_admin_invitation_revocation` before exposing invitation
revocation. Open the administrative session and **Manage invitations**. Enter the account invitation ID
shown by the host's invitation creation command, and select the button to
verify with the key and revoke the invitation. The console takes the ID printed
separately by that command. The registration URL contains the invitation token
and should only go to the invitation recipient.

The API accepts the ID in the body of `POST /api/v1/admin/account-invitations/revoke`.
The database locks the invitation, checks the reverification deadline again
and commits the revocation and immutable audit entry together. Repeating a
successful request returns success without another audit entry. Unknown,
consumed and expired invitations are unavailable. The application database
role can execute the dedicated operation and cannot access the audit schema.
Database recovery re-establishes these permissions. Downgrading `0029` removes
the console operation and preserves invitation and audit rows.

Break-glass access is an off-host custodied operator credential used only when
normal deployment access is unavailable. It requires provider MFA, a second
person where feasible, a time-bounded incident record, immediate credential
rotation and post-incident review. It grants recovery capability, not permission
to browse user content.
