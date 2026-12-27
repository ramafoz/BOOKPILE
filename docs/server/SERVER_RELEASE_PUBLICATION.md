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

## Verification boundary

Offline tests simulate GitHub, Docker, the scanner and registry, including
failure cases and tag collisions. Workflow lint and ordinary image builds
do not establish registry permissions, scanner availability or a successful
live publication. Record those outcomes only after authorized dispatch.
