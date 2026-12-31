# ADR 0019 — BOOKPILE Server private-beta architecture

Accepted by the operator on 2026-12-13 for an invitation-only service.
This decision describes the target design. The [master plan](../BOOKPILE_MASTER_WORK_PLAN.md)
alone records delivery and release gates. The [acceptance scope](../specifications/SERVER_PRIVATE_BETA_ACCEPTANCE.md)
defines the evidence and accepted trade-offs. No operational action is authorized
by this document. The staging baseline is `d638c55`, reviewed at `f12934c`.

## 1. Build once and promote by digest

GitHub Actions uses standard hosted Linux runners in the public repository.
Check pull requests without publication credentials. On approved main revisions,
build the API, web and backup images once for release, scan them, retain a
software bill of materials (SBOM) and publish privately to GitHub Container
Registry (GHCR). Keep test builds separate from release publication.

Record the commit, three immutable digests, scan and SBOM references,
migration revision and compatibility with the rollback release in one release
manifest. Staging pulls and verifies those digests. Record acceptance against
that manifest. Production pulls exactly that set on operator approval over SSH.
Reject changed digests and unaccepted manifests. A tag alone cannot identify
an approved release. Keep host scripts, workers, audit services and scheduled
jobs compatible with the selected release and its rollback.

Each host has separate pull-only access. Keep publication rights in CI and
SSH keys off GitHub. Keep secrets, databases, customer files and backups
out of builds. Retain 30 published releases initially, protecting deployed
and rollback sets for both hosts even outside that count. A registry outage
can delay a release. Local copies preserve operation and rollback.

## 2. Shared providers and separate authority

| Service | Boundary |
| --- | --- |
| IONOS | Separate Spanish VPSs. Staging has 4 vCPU, 4 GB RAM and 120 GB disk. Production has 4 vCPU, 8 GB RAM and 240 GB disk. Each runs its own PostgreSQL. |
| Dinahosting DNS | Keep staging on its subdomain. Serve the BOOKPILE login directly at the final HTTPS apex from first production startup. Registration requires a valid invitation. Caddy handles HTTPS separately. |
| Dinahosting S3 | Separate private accounts, buckets and keys within the 100 GB allocation. Staging has 1 GB. A 10 GB production allocation is a sizing estimate. Validate isolation and resolve backup read access before use. |
| Dinahosting mail | One operator inbox for contact and administrative confirmations. The existing account-appeal alias forwards there. Use independent sending credentials per environment. Direct replies to the central inbox. Sender names remain configurable. |
| Backblaze B2 EU | Separate locked backup buckets, restricted keys and independent encryption secrets under one provider account. Keep recovery access separate from application access. |
| Healthchecks | Shared account with distinct checks, ping credentials and environment labels. Never let a successful staging ping clear a production alert. |
| Sentry | Separate projects and ingestion credentials. Give production the external availability monitor. Retain internal checks and external job monitoring in staging. Apply the [log policy](../LOG_RETENTION_AND_INVESTIGATION_POLICY.md). |

A shared provider account can affect both environments if compromised or
suspended. Verify cross-environment denials and keep provider recovery access
outside the hosts. Local, tests and CI must have no production data credentials
or access. For S3, support previously reported no second read-only key for a
single bucket. Document the effective privileges and obtain approval for any
exception before production. See the [provider evidence](../server/SERVER_STAGING_PROVIDER_DECISION.md).

The operator inbox must differ from the ordinary address of the administrator.
Neither application should hold the inbox password. Staging historically used
the inbox for SMTP. Check and separate delivery credentials before relying on
that boundary. An alias provides no mailbox isolation. Losing the inbox can
interrupt appeals and recovery together. Protect it with independent credentials,
MFA where available and a tested recovery path. Never place codes in replies.

### Cost assumptions

Operator figures on 2026-12-13, assuming both VPSs are covered by EUR 10.89
per month, domain and mail cost EUR 69.49 per year and S3 costs EUR 1.30
per month, give EUR 215.77 per year (EUR 17.98 monthly equivalent).
The second VPS billing assumption awaits provider confirmation. Staging
reported 2.3 GB of retained backups and no B2 charge. No additional fees
are budgeted initially for CI, registry or monitoring. Verify actual plans,
taxes, quotas, storage growth and transfer costs before launch and quarterly.
These figures are estimates, not a price guarantee.

## 3. Reproducible production host

The operator supplies separate SSH identities using local aliases
`bookpile-staging` and `bookpile-produccion`. Label both terminal prompts.
Inspect existing contents first. A clean Ubuntu 24.04 LTS installation is
preferred only after inventory and explicit approval for any reinstall.
Keep independent SSH keys, local aliases and unmistakable environment prompts.
Verify the new operator login and provider console recovery before disabling
password and direct root SSH access. Restrict Docker access to trusted host
operators. Keep public exposure to approved SSH and web entry points.

Extend the [existing installer](../../server/deploy/provision-ubuntu-host.sh)
with repeatable inspection, setup and verification. Check host identity,
packages, security updates, firewall and listeners, permissions, networks,
private directories, log limits, service versions and timers. Explain material
differences from staging. Keep the setup reproducible from documented inputs.
Restrict the final production origin during trials, including API access.
Use synthetic accounts and separate enrolments. Never clone staging data.

## 4. Release, rollback and disaster recovery

A single operator command over SSH should show the environment, installed
and accepted versions, capacity, migration compatibility and rollback path.
Require explicit `DEPLOY`. A short maintenance window is acceptable. Keep production independent of
staging uptime. The single-host design accepts downtime during restarts
or host failure in exchange for low cost and simpler recovery.

1. Serialize release and cleanup. Fetch and verify images and prerequisites.
2. Require a verified off-site backup before updating production. Never use
   the staging backup override. Preserve the previous manifest and private
   configuration locally. Stop on any failed prerequisite.
3. Apply the forward migration explicitly. Roll out compatible services.
   Check the exact revision, readiness, deep integrity and monitoring.
4. Stop on failure. Automatic application rollback is limited to startup
   failure with verified compatibility and explicit prior authorization for
   that release. Otherwise stop for operator review. Functional regressions
   require manual authorization and `ROLLBACK`. Verify health after rollback.

Keep the previous version compatible through additive changes and delayed
removal. For incompatible changes require a separate reviewed recovery plan.
Rollback selects previous images and settings while retaining new user data.
Never automatically downgrade the schema or restore a database. A failed
migration needs its own assessment.

Follow the [backup runbook](../server/SERVER_OPERATIONAL_BACKUP.md). Both
environments take encrypted daily snapshots of PostgreSQL and referenced
private objects with 29-day retention. Check backup age and integrity. Target
at most 24 hours of lost activity when scheduled backups succeed. A failed
backup can widen that gap. Aim for four hours to recover, with no guaranteed
response time or continuous operator coverage.

Restore only with separate explicit authorization into empty isolated targets.
Verify counts, hashes, roles, application health and invalidation of restored
recovery state before cutover. Keep two independent encrypted recovery kits
outside the VPSs, covering provider access, credentials, historical decryption
keys, release references and rebuild instructions. Keep unlocking material
separately. Verify readability and rehearse isolated recovery every six months.
Individual book undelete is outside scope. Account and library recovery retain
their existing 48-hour rules. Portable exports remain separate from backups.

## 5. Maintenance and monitoring

Use the [operations runbook](../server/SERVER_OPERATIONS_AND_SECURITY.md)
as the installed baseline. Preserve hourly application maintenance, 15-minute
service, backup-age, capacity, audit and D5 checks, daily deep reconciliation
and audit retention. Stagger expensive jobs across hosts and exclude conflicting
operations even when a job overruns. Keep security updates automatic under
the reviewed Ubuntu policy. Notify on pending reboots. Reboots, major upgrades
and application deployments require approval. Review maintenance monthly and
handle urgent security fixes separately.

Run weekly Docker housekeeping only after an authorized preview and rehearsal.
Keep the latest 10 complete BOOKPILE revisions per host plus every in-use,
current and rollback image. Bound residual build cache by age and disk budget.
Skip concurrent deployments. Stop and alert on ambiguous ownership or missing
release metadata. Exclude unrelated images, volumes, data, configuration and
backups. Check free space, protected images and service health afterwards.

| Host metric | Warning | Critical |
| --- | --- | --- |
| Root disk or inode use | At least 70% | At least 85% |
| Available memory | Below 1 GiB | Below 512 MiB |
| 15-minute load on four CPUs | Above 4 | Above 8 |

These are initial design thresholds. Calibrate with measurements. Require
persistent pressure for memory and load warnings while preserving prompt
critical and service-failure signals. Keep existing D5 escalation, deduplication
and recovery. Send actionable alerts and recovery notices without routine
success mail. Use bounded retries and existing restart policies. Escalate
persistent failures and integrity issues. Never auto-delete customer data to
restore capacity.

Eight existing checks per environment plus separate cleanup and capacity
warning checks would use 20 slots. Confirm actual free capacity. If consolidating
checks, preserve independent deadlines and failure visibility. Hourly success
must never conceal weekly failure. No paid upgrade is implied. Review costs,
growth and quotas quarterly. Keep the accepted admin panel unchanged.
