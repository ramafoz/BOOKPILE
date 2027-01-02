# Private Server candidate publication

[ADR 0019](../adr/0019-server-private-beta-architecture.md) governs identity
and promotion. The [master plan](../BOOKPILE_MASTER_WORK_PLAN.md) records
open gates. This procedure only prepares private candidates. It grants no
permission to publish, deploy, promote, clean up or restore anything.

## Operator procedure

Use **Actions → Private Server candidate → Run workflow** on approved main.
Check the full commit and the successful main push run of BOOKPILE quality
gates. Each dispatch needs separate operator approval. Inputs and workflow
logs are public. Never enter a credential, customer identifier or private URL.
The previous field takes the accepted evidence manifest digest including
`sha256:`, or `initial` before the first accepted release. This is a declared
reference only. Compatibility is unverified until rehearsed.

1. Once, select `prepare` with the approved commit and `initial`. Only a
   scratch image carrying an empty JSON object is pushed to
   `ghcr.io/ramafoz/bookpile-server:probe-<run-id>`. No product image, scan
   or SBOM is uploaded. Stop if the package already exists unexpectedly.
2. In GitHub Packages verify the owner, **private** visibility, repository
   Actions access and intended readers. Do not make the package public.
   If anything differs, stop for review. Keep server pull credentials
   independent and off the runner. No SSH keys belong in Actions.
3. After separate approval, select `publish-private`. This declares the
   visibility check above complete. Use the exact main commit again.
   The job checks authenticated tag access and requires anonymous denial
   before pushing product images and again before publishing the manifest.
   A missing package, inconclusive check or existing version stops the job.
4. Save the final digest reference from the job summary output. Treat the
   job as incomplete without a successful final manifest push. Inspect
   existing tags after any failure. Do not overwrite or delete partial
   publications. A new approved commit can produce a new candidate.

## Candidate format

The version is the UTC commit date and first twelve commit characters.
Tags end in `-api`, `-web`, `-backup` or `-manifest`. Tags are discovery
aids only. Use the full registry digest for retrieval. The manifest is a
scratch image containing `/release/manifest.json` plus three Trivy JSON
reports and three CycloneDX SBOMs in the same directory. It is data only.
Extract it with a trusted registry client without executing its contents.
Never attach these reports to a public pull request or Actions artifact.

The job builds each Linux AMD64 product image once, scans the local image,
checks its config identity and pushes that same image. The registry manifest
must reference the scanned config. All three scans and SBOMs must succeed
before any product push. The evidence manifest records the full commit,
migration head, platform, scanner version, previous reference, status,
three digest-qualified image references, config digests and SHA-256 checksums
of the six files. Its own digest is external to avoid self-reference.
Scanner and checkout updates require review of the pinned values.

## Review and handoff

Every candidate starts with pending security review and unverified rollback
compatibility. Verify evidence checksums and review affected packages,
severity, exposure, available fixes and mitigations privately. Record the
decision against the manifest digest. Unresolved serious exploitable risks
block promotion. Lesser findings can be scheduled with rationale. A scan
failure is never equivalent to a clean report. Publication alone authorizes
neither staging acceptance nor production use.

Staging must verify the exact set and record acceptance against its digest.
Production must reject substituted or unaccepted manifests. Keep both
hosts' active and rollback sets protected when applying the initial
30-release retention policy. Promotion, retention automation and local
rollback copies are separate from this publisher.

## Private beta review 2026-12-30

The second candidate, `2026.12.30-f7d4560aa4c3`, has evidence manifest
`sha256:aa2833a8dcb42e78c84969c11ed7c35395e155f38dea7bef2defb1bde899bdce`.
The registry denied anonymous access. Both candidates' image identities,
scan reports and inventories were checked against their manifests.
Compared with `2026.12.27-a042bcda3060`, critical occurrences fell from
4 to 0 and distinct high or critical identifiers from 55 to 28. Scan
dates differ. Keep package-level details and reports private.

Following the [framework review](SERVER_OPERATIONS_AND_SECURITY.md#server-framework-review-2026-12-27)
and [runtime updates](#runtime-image-checks), the operator provisionally
accepted residual Caddy and Debian risks for the private beta. The review
considered configured proxy paths, service privileges and which tools
handle user input. Retain official images and monitoring. Reassess on
upstream fixes, changes in exposure or evidence of applicable exploitation.
Serious exploitable risks still require resolution or mitigation.

This decision does not accept a release. The second candidate predates
the [Local reader restriction](../specifications/CROSS_EDITION_DATA_MODEL.md#local-v8-reader-in-server).

## Third candidate 2026-12-30

[Main CI](https://github.com/ramafoz/BOOKPILE/actions/runs/52842726190)
passed before one authorized [publication](https://github.com/ramafoz/BOOKPILE/actions/runs/52843375311)
of `2026.12.30-d174b5cb6c2a` from `d174b5cb6c2a9c244b81c03b05511bbb715bac45`.
The registry remained private and denied anonymous access (401).

| Artifact | Verified registry digest |
| --- | --- |
| Evidence manifest | `sha256:f51bc1156b1f3840168a91884a1b8b406cff90db3caac7ac80936a03748442be` |
| API | `sha256:4c10c7acf5af76039e8013cd88745b1ae7c007a422775fed3f08cc533353e5a8` |
| Web | `sha256:2a81b029699cf3da14f70668caae1ebf660ab2d9f0ffcd6967e303308b3ff3e4` |
| Backup | `sha256:ead08178c3133a12f918a0a1e8d14e482846a6567f2823450109ee00515ddb7e` |

Private readback verified both candidates' manifest and layer digests,
image configuration identities and checksums for three Trivy reports
and three CycloneDX inventories each. Both used Trivy 0.77.0 and migration
`0036_catalogue_order`. Per-image component names and versions matched.
Finding identifiers, packages, installed versions, severities and listed
fixes matched too. There were 607 occurrences across 183 identifiers,
including 28 distinct high identifiers and no critical findings.

The operator's [residual risk decision](#private-beta-review-2026-12-30)
remains the comparison baseline. The operator owns monthly reassessment
and earlier review on exposure changes or urgent fixes. Local regression
tests on this commit confirmed rejection of extra virtual tables before
integrity checking and compatibility with the synthetic 5,000-book ZIP.
The unchanged scan counts do not measure that application-level protection.

Readback used the operator workstation. Neither host pulled or ran the
candidate in this exercise. The manifest declares `initial` and unverified
rollback compatibility. No staging acceptance or promotion is implied.

## Fourth candidate 2027-01-01

[Main CI](https://github.com/ramafoz/BOOKPILE/actions/runs/53167520938)
passed before one authorized [publication](https://github.com/ramafoz/BOOKPILE/actions/runs/53168163295)
of `2027.01.01-8bde8d98da09` from `8bde8d98da09a4dda951d46da70053018e52a8c2`.
The private manifest references candidate three's evidence digest as its
predecessor. Anonymous access was denied. Workstation readback verified
both bundles, layer hashes, registry image manifests and configuration
identities, plus each Trivy report and CycloneDX inventory.

| Artifact | Verified registry digest |
| --- | --- |
| Evidence manifest | `sha256:db6d861cd01532cbd8cab0027ceba29b60a7ac389edc2dde9feb161edfa197c9` |
| API | `sha256:2cde3a7591ef7f11a9c57e0804b9399c26dbf6f3e386734c171cb70172af3ec6` |
| Web | `sha256:12763332c1e583472efcc4d71498d3f7b617b149ebf97be7d2d1a01e64aee0f8` |
| Backup | `sha256:d063a44a8b947803429e1132356124b69ee2d0f575c6536d5de52d8fdf4cd52e` |

With Trivy 0.77.0, occurrences increased from 607 to 611 across 185
identifiers (previously 183). Both scans had zero critical and the same
129 high occurrences across 28 identifiers. Twenty-four occurrences moved
from unknown to medium. Two new unclassified SQLite identifiers each
appeared in API and backup. Web findings were unchanged. The only component
name/version difference was pycparser 3.12 to 3.13 in API and backup.
Keep detailed reports private.

The operator accepted residual risk for staging. The Local ZIP reader
opens SQLite read-only with triggers disabled and rejects virtual and
shadow tables. Generated columns in ordinary tables remain a potential
availability risk despite resource limits. Operational backups use
PostgreSQL and object storage. Reassess on Debian fixes or exposure
changes under the existing review policy. No production authorization
or functional acceptance follows from catalogue inclusion.

### Staging update and rollback assessment

Both releases declare `0036_catalogue_order`. Compose, application source,
frontend and migrations are unchanged between their commits. The Caddy
and web startup changes remove the production password gate. Both expect
the staging origin and an empty rehearsal hash. Confirm these conditions
without printing secrets. Replace and verify the protected helper with
separate approval before using the commands below.

Use the ordinary staging SSH procedure. Before updating, verify the live
third candidate, its three cached digest references, coordinated audit
image, database head and backup health. Preserve both image sets. After
the verified pre-update backup and deployment, check the fourth candidate
marker, live identities, previous revision, backup ID and both protected
configuration snapshots against candidate three. Recheck data compatibility
and backup freshness before any separately approved reversal.

Compatibility evidence is limited to the [rehearsed pair](#fourth-candidate-staging-acceptance).
The staging rollback script
recreates application services including audit when recorded. It does not
revert data or migrations. It does not enforce cache-only image use or
independently verify every digest. If mutation fails its exit handler
attempts to restore the forward application. Obtain approval covering that
behavior before confirming ROLLBACK. On interruption inspect state before
retrying. Verify identities, data preservation, public and deep health after
each transition. Preserve the deployment evidence separately because the
rollback marker omits candidate and evidence fields. Return to four via a
separately approved candidate deployment with a fresh verified backup.
First production startup has no previous deployment to restore.

## Staging cache rehearsal

The operator selects a reviewed version, never a floating registry tag.
The fetcher's ordered catalogue pins each allowed commit, evidence digest
and migration. Review catalogue additions against the successful publication
run and private security decision. The first entry is the suggested version.
A new checkout or registry upload alone must not select a different image.

Preview from the repository root without privileges, credentials or network:

```sh
/usr/bin/python3 -I -B server/deploy/fetch-release.py
```

For an authorized host rehearsal use a reviewed root-owned copy installed
outside the operator-writable checkout at `/usr/local/libexec/bookpile-fetch-release.py`.
Verify the copy against the approved Git revision. Check the existing
[host binding](SERVER_PRODUCTION_RUNBOOK.md#controlled-host-activation)
and free disk space first. An unmarked existing host needs independent
adoption review. Never create a marker just to pass this check.

Provision a separate staging-only GHCR credential through the private
host procedure, outside Git, Actions and application environment files.
Use a classic token with only `read:packages` and an account with the
minimum package access. Keep the single `username:token` line in
`/etc/bookpile/ghcr-staging` (root:root, 0600, regular single-link file).
Never reuse the workstation or production credential. Never put the
contents in arguments, output or chat. Permissions are checked locally;
confirm the token's actual grant separately when issuing it.

Only after explicit approval, outside deployment and cleanup windows:

```sh
sudo /usr/bin/python3 -I -B /usr/local/libexec/bookpile-fetch-release.py --fetch --version 2027.01.01-8bde8d98da09
```

Production is refused. The command serializes fetches with
`/run/bookpile-release.lock`. It requires anonymous denial, verifies the
manifest and layer by digest, reads seven allowlisted files in memory,
checks scan identities and inventories, then pulls API, web and backup by
digest. It checks each local image's registry digest, configuration ID and
Linux AMD64 platform. Docker receives temporary private configuration
under `/run`, removed on normal completion and handled failures.

On failure stop and diagnose the failed prerequisite. Partial downloads
may remain in Docker. Never prune them automatically. No service is
started, no active checkout or environment file is changed and no release
is marked accepted. The default staging deployment without a candidate
still builds locally and must not be used to claim digest-based promotion.

On 2026-12-30 the workstation reader verified the third candidate bundle
against its published digest using existing operator access. Docker pulls,
host credentials and host binding were simulated in those workstation tests.

## Docker 29 cache rehearsal

On 2026-12-30 the operator confirmed the existing staging host by its short
hostname, checkout, configured origin and deployed revision. The privileged
inventory reported 111 OK and one review (restart pending), with no missing,
unknown or pending checks. All nine timers reported recent success, including
an independently confirmed backup check. Docker had 66 GB available.

The operator installed the staging marker and dedicated read-only GHCR
credential (root-owned, 0600) and verified the protected helper (root-owned,
0644). At checkout `0eeefa9`, preflight for `2026.12.30-d174b5cb6c2a` reported
`55ae7bd` as current, audit enabled and a mandatory backup. The first cache attempt
stopped after pulling the API. Docker 29.10 reported the manifest digest
as the image ID and provided its matching descriptor. The original check
expected the configuration ID. No deployment or acceptance occurred.

Before any pull the revised helper verifies each registry manifest and
configuration blob by digest, their binding and the Linux AMD64 platform.
Local inspection still requires the exact repository digest and platform.
A configuration ID is accepted directly. A manifest ID requires a matching
descriptor (digest, media type and byte size). Any supplied descriptor must
match.

After PR #260 the operator advanced the checkout to `7d4c85e`, replaced
the helper and confirmed byte equality. The authorized cache-only retry
on Docker 29.10.0 verified API, web and backup for the same third candidate.
The application remained at `55ae7bd`. This established private retrieval
and local image verification only. No migration, service replacement,
staging acceptance or production promotion took place.

## Staging candidate deployment

Staging only. Complete the cache rehearsal first. Install the matching
reviewed root-owned helper as above. Use a clean, current main checkout,
the local Docker daemon and a fresh operator shell without Compose overrides.
Review the candidate migration and previous application compatibility first.
The installer revision may be newer than the candidate. The candidate must
be an ancestor with unchanged Compose configuration.

```bash
bash server/deploy/deploy-staging.sh --candidate 2027.01.01-8bde8d98da09 --check
```

Preflight checks the host binding and credential file through sudo without
pulling images. After separate deployment authorization:

```bash
bash server/deploy/deploy-staging.sh --candidate 2027.01.01-8bde8d98da09
```

The helper verifies the private bundle and caches three exact images before
the interactive DEPLOY prompt. Cancellation may leave cached images. Neither
--yes nor --skip-backup is permitted. A verified backup using the previous
configuration precedes migration. API, worker, web and any running audit
service are recreated and checked against local image IDs. PostgreSQL is
not upgraded. Public revision checks and the deep check precede atomic
publication of the local staging-current marker with candidate, evidence
digest, three image references and recovery paths. This is not acceptance.

On failure after configuration changes, stop. Retain private diagnostics
and both snapshot paths. The old marker cannot establish current state.
Inspect actual services, environment and migration status before choosing
manual recovery. Never blindly rerun or use an older marker to roll back.
Only after a successful deployment and compatibility review may the
operator separately authorize the staging rollback procedure. No automatic
candidate rollback, database downgrade, data restoration or production use.

## Candidate three staging acceptance

On 2026-12-31 at 09:11:18 UTC the staging deployment marker recorded
`2026.12.30-d174b5cb6c2a` (checkout `1d7e594`, previous application `55ae7bd`).
The database was already at `0036_catalogue_order`. The operator confirmed
DEPLOY after all three images verified. SSH disconnected during backup.
After reconnecting, the operator observed the original process continuing
and confirmed completion without a retry. This single observation does
not guarantee survival of future disconnects.

The marker matched the third candidate evidence digest and recorded the
verified backup ID and both rollback configuration files (0600). The API,
worker and audit service ran the same verified API image. Web matched its
own digest. All four showed zero restarts. The backup image reference was
recorded separately. PostgreSQL stayed up. Audit previously ran an older
image than the previous API, so restoring the prior configuration alone
would not reproduce that exact mix. No rollback or restore was exercised.

Public live and ready checks returned the target revision, with database
and private objects ready. The marker followed the deep check. Audit
verification passed at 09:24 UTC and operations at 09:30 UTC, with mail
ready and zero failed or overdue items. The operator confirmed login,
catalogue, covers, map, password recovery and administrative access using
the existing passkey. The staging Sentry feed showed only a previously
resolved issue at review time. These checks establish functional staging
acceptance only. They do not authorize production promotion.

## Fourth candidate staging acceptance

The operator used checkout `5c9f392` and the matching protected fetcher
on 2027-01-02. All times below are UTC. The verified private images
matched the [fourth publication](#fourth-candidate-2027-01-01).

| Time | Transition | Evidence |
| --- | --- | --- |
| 16:02:08 | Three to four | Verified pre-deployment backup, audit recreated, revision probes, direct login, catalogue and map. Audit verification succeeded at 16:09 and operations and backup checks at 16:15. |
| 16:20:31 | Four to three | Explicit manual rollback. Previous digests and application role verified, no migration downgrade or data restore. Catalogue and map worked. Audit verification succeeded at 16:24 and operations and backup checks at 16:30. |
| 16:34:33 | Three to four | Fresh verified backup, distinct recovery snapshots, audit recreated, marker and public probes matched the fourth revision. The operator confirmed library access and no new visible Sentry issues. |

After redeployment the scheduled operations check (16:45:28), backup
check (16:45:56) and audit verifier (16:54:25) all exited successfully.

Across all three transitions the API, email worker and audit writer used
the expected API image. Web matched its digest and each recorded backup
reference matched its release. Container inspections showed zero restarts
and an unchanged PostgreSQL image. Recovery environment pairs were 0600.
Deep checks reported 451 expected and stored objects, none missing,
mismatched or orphaned, and no failed or overdue mail.

The [fourth acceptance record](../../server/deploy/acceptance/2027.01.01-8bde8d98da09.json)
covers functional staging acceptance and the manual return to candidate
three on `0036_catalogue_order`. Failure recovery, data restoration and
other rollback pairs were not exercised here. The original manifest is
unchanged. The direct-login web digest is eligible for the first-start
check. Production risk approval, selection, deployment and invitations
remain separate decisions.

## Portable staging acceptance

The [third candidate record](../../server/deploy/acceptance/2026.12.30-d174b5cb6c2a.json)
binds the reviewed staging outcome to the original evidence digest, source
commit, migration and three service digests. The security decision refers
to the documented private beta risk review. Rollback from three to its
own predecessor remains unverified.
The original registry manifest stays unchanged.

From the reviewed checkout run this offline check without credentials:

```bash
python3 -I -B server/deploy/verify-acceptance.py --version 2027.01.01-8bde8d98da09
```

Use --record PATH to check a separately transferred file. The trusted
verifier pins the complete reviewed JSON by SHA-256 after CRLF to LF
normalization. A missing, altered or unlisted record fails. Trust rests
on the reviewed repository and independently protected verifier, with no
separate signing key. Never run a verifier supplied by an untrusted record
source. An old verifier cannot know about later withdrawals.

For each acceptance, compare the deployment marker with verified private
release evidence and operator results. Review the public fields and pin
together in a PR. Keep reports, credentials and recovery identifiers private.
Withdraw eligibility by removing the pin and updating the trusted verifier.

The offline command checks the record only. Before promotion the host must
use a current approved verifier, validate the original private bundle and
call match_candidate with the reviewed candidate tuple, validated images
and fixed repository from fetch-release.py. Require exact agreement and
separate operator approval. The standalone check does not download images.
The [first production selection](SERVER_PRODUCTION_RUNBOOK.md#first-production-image-selection)
uses this comparison before pulling any application image. Selection alone
does not authorize startup. Staging remains the default fetch target.

## Runtime image checks

The API and backup builders install into pip-free virtual environments
on Python 3.13.18 slim Trixie. Only the installed environment crosses the
stage boundary. The runtime removes the base interpreter's pip and
ensurepip from the visible filesystem. Upstream image layers still contain
their original files. Change dependencies in source and rebuild.

Both builds check the installed dependencies, SQLite (at least 3.46.1)
and absence of pip. As the runtime user, the API imports the application
and checks Alembic and Uvicorn. Backup checks its CLI and the PostgreSQL
17.6 Trixie dump and restore clients. The database service is unchanged.
The web build upgrades Alpine packages from the base image's configured
repositories and checks the official Caddy binary. Rebuild without cached
layers when refreshing packages on a persistent builder.

These checks do not exercise live data or approve a release. Compare
private reports and inventories between candidates, including dependencies
compiled into Caddy.

## Verification boundary

Offline tests simulate GitHub, Docker, the scanner and registry, including
failure cases and tag collisions. Workflow lint and ordinary image builds
do not establish registry permissions, scanner availability or a successful
live publication. Record those outcomes only after authorized dispatch.
