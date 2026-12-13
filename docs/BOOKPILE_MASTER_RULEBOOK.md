# BOOKPILE master rulebook

This is the concise index of current product and operational rules for both
BOOKPILE editions. Accepted ADRs and specifications remain authoritative for
their stated subjects; this document does not replace them or their detailed
contracts. Host procedures are in the Server runbooks. The [master work plan](BOOKPILE_MASTER_WORK_PLAN.md)
is the sole authority for work status, release gates and acceptance evidence.
The repository [agent guidance](../AGENTS.md) governs agent conduct and takes
precedence over this index if they differ.

## Product boundary

- BOOKPILE Local uses `backend/`, SQLite and its Local frontend. BOOKPILE Server
  uses `server/`, PostgreSQL and its Server frontend. The editions never silently
  share databases, migrations, credentials, runtime or security assumptions.
- Private-library access requires explicit membership and the relevant role;
  knowing an identifier or holding a platform role is not library permission.
  See the [membership decision](adr/0007-library-membership-authorization.md)
  and the [administrative-console decision](adr/0017-system-admin-console.md).

## Fixed product and operational decisions

- **DECIDED:** The invitation-only beta has ten launch languages: English,
  Galician, Spanish, Portuguese, Catalan/Valencian, Italian, Basque, French,
  Aranese Occitan and Simplified Chinese.
- **DECIDED:** The beta storage entitlement is exactly `100_000_000` bytes per
  account (decimal 100 MB). Entitlements remain rows in
  `account_storage_entitlements`, so a future operator may assign different
  limits or plan codes without changing catalogue ownership semantics.
- **DECIDED:** Staging and production contain independent databases, object
  buckets, backup repositories, SMTP credentials, monitoring projects, secrets
  and cookies. No database, account, library, book or object is copied from
  staging as part of deployment.
- **DECIDED:** A portable Server ZIP may be exported by an authorized Owner in
  staging and imported by an authorized Owner in production through the normal
  guarded import flow. This is user-directed data portability, not environment
  cloning.
- **DECIDED:** Production receives the same immutable application image digests
  already accepted in staging. Environment configuration and secrets differ;
  code and image contents do not.
- **DECIDED:** A web `SYSTEM_ADMIN` console is a production blocker. It is a
  separate authorization domain and never grants library membership or implicit
  access to private catalogues, maps, covers, readings, loans, exports or email
  bodies.
- **DECIDED:** Raw host, Docker, Caddy and application logs remain host-side. The
  admin console exposes normalized, minimized security and operational events
  and may reveal one retained client-IP field only through the mediated,
  incident-bound control in the [administrative-console rule](adr/0017-system-admin-console.md). It does not expose raw logs, a shell, an
  arbitrary log reader, a filesystem browser or a secret viewer.
- **DECIDED:** The general API IP limit does not require representative public
  traffic in staging. Its rollout gate is deterministic: automated concurrency
  tests, a bounded observe-mode rehearsal, enforce-mode rehearsal, normal
  functional use and a deep operational check.

## Detailed rules and procedures

- Server private beta: [architecture and operations](adr/0019-server-private-beta-architecture.md)
  and [acceptance scope](specifications/SERVER_PRIVATE_BETA_ACCEPTANCE.md).


- Identity and sessions: [ADR 0003](adr/0003-identity-and-session-policy.md).
- Platform administration: [ADR 0015](adr/0015-platform-administration-boundary.md)
  and [ADR 0017](adr/0017-system-admin-console.md).
- Defensive request limits: [ADR 0016](adr/0016-defensive-request-limits.md).
- Hosted log privacy and retention: [log policy](LOG_RETENTION_AND_INVESTIGATION_POLICY.md).
- Backup and restore: [ADR 0014](adr/0014-operational-backup-boundary.md) and
  the [backup runbook](server/SERVER_OPERATIONAL_BACKUP.md).
- Operational procedures: [Server operations and security](server/SERVER_OPERATIONS_AND_SECURITY.md).
- Shared domain and physical layout: [cross-edition data model](specifications/CROSS_EDITION_DATA_MODEL.md)
  and [physical geometry](specifications/PHYSICAL_GEOMETRY_SPECIFICATION.md).

These links name the detailed sources. Update the rulebook in the same change
when an indexed rule changes; resolve disagreements against the applicable
accepted ADR or specification, not historical documents.
