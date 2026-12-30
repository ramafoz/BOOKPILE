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
