# BOOKPILE documentation map

Documentation has one status authority:

- [BOOKPILE master work plan](BOOKPILE_MASTER_WORK_PLAN.md) — the only source
  for delivery status, pending work, release blockers and go/no-go gates.
- [BOOKPILE master rulebook](BOOKPILE_MASTER_RULEBOOK.md) — a concise index of
  current product and operational rules, with links to their detailed sources.

Other documentation has a narrower role:

- [Server private-beta architecture](adr/0019-server-private-beta-architecture.md) records the hosting, delivery, recovery and maintenance decisions.
- [Private Server candidate publication](server/SERVER_RELEASE_PUBLICATION.md) covers manual builds and registry verification.
- [Server acceptance scope](specifications/SERVER_PRIVATE_BETA_ACCEPTANCE.md) defines representative testing and accepted trade-offs.
- [`LOG_RETENTION_AND_INVESTIGATION_POLICY.md`](LOG_RETENTION_AND_INVESTIGATION_POLICY.md)
  is the binding hosted-log field, expiry and access contract. Completion and
  staging evidence remain exclusively in the master plan.
- [`DEFENSIVE_METRIC_CATALOGUE.md`](DEFENSIVE_METRIC_CATALOGUE.md) is the
  binding privacy-safe D5 metric field, source and counting contract.
- `docs/adr/` records accepted architectural decisions. An ADR may define how a
  task must be implemented, but task status lives only in the master plan.
- `docs/specifications/` contains active normative product/domain contracts.
  Specifications define behaviour but do not maintain independent task status.
- [`local/`](local/README.md) contains active Local installation, use, backup,
  recovery and release documentation.
- [`server/`](server/README.md) contains active Server deployment, backup,
  storage, email and security runbooks. They must not maintain independent
  pending-work lists.
- [Console acceptance scope](adr/0017-console-acceptance-scope.md) explains the safeguards and residual risks accepted for private beta.
- [Console acceptance review](old/2026-12-13-console-acceptance.md) links the Server panel decisions to rehearsal and test evidence.
- [Console evidence review](old/2026-12-12-console-review.md) records the
  Server route review, recovery evidence and operator-reported storage check.
- [`old/`](old/README.md) contains historical plans, completed checklists,
  superseded inventories, staging evidence and snapshots. Their checkboxes, progress
  percentages, providers, quotas and dates are not current status.

The repository root [README](../README.md) is the concise product and
repository landing page. Do not expand it into a feature ledger, release
history or second roadmap.

When implementation changes a decision, update the relevant ADR or runbook and
the master plan in the same pull request. Never create another roadmap.
