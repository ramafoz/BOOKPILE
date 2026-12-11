# Historical Owner/Viewer authorization evidence

Archived from the master work plan on 2026-12-11. The checklist and test counts
below describe the historical acceptance, not current project status. The
[master plan](../BOOKPILE_MASTER_WORK_PLAN.md) is the sole current status source;
[the acceptance matrix](../OWNER_VIEWER_AUTHORIZATION_MATRIX.json) connects the
accepted cases to code and revisions.

## 5. Owner/Viewer authorization audit

This entire section is a **production blocker**. Every test calls the API
directly; hiding a UI control is not evidence.

- [x] A1: Create two synthetic Owners, two Viewers with different scopes and
  two unrelated libraries. Attempt cross-library reads and writes using valid
  foreign UUIDs for every resource family; require generic denial and no state
  change.

  Evidence: `test_authorization_cross_library_matrix.py` creates the required
  two-library/four-actor topology and executes 84 direct API attempts across
  library deletion and membership, catalogue, private cover, reading, loan,
  physical hierarchy and placement, invitation, import-job and portable-export
  boundaries. Reads and Owner mutations receive resource-safe `404` responses;
  Viewer mutations may instead receive a role-safe `403`. Responses contain no
  foreign identifiers or private values. Both libraries contain retrievable
  private-cover metadata and stored bytes, and full before/after snapshots prove
  that neither those objects nor any other protected state or audit row changes.
- [x] A2: Audit catalogue CRUD, contributors, metadata options and private
  covers for Owner, catalogue-only Viewer and catalogue-and-map Viewer.

  Evidence: `test_catalogue_authorization_audit.py` exercises the complete
  Owner lifecycle for catalogue records, ordered contributors, metadata-option
  projection and private-cover upload, replacement, removal and restoration.
  Both Viewer scopes can read the same shared catalogue, contributor metadata,
  options and stored cover, but receive generic denial for create, update,
  delete, bibliographic lookup and cover mutation. Every rejected operation is
  followed immediately by an exact database, private-object and audit snapshot
  comparison, and responses expose no storage key, uploader ID, digest or
  authentication material.
- [x] A3: Audit personal readings, perspective selection, shared custody,
  statistics and loans; prove borrower/private notes never reach Viewers.
  `test_reading_loan_authorization_audit.py` now exercises two Owners plus
  `CATALOG_ONLY` and `CATALOG_AND_MAP` Viewers in one shared-library scenario.
  It proves that Owners can only mutate their own reading perspective, a
  concurrent active reader blocks a second Owner without partial state, and
  both Viewer scopes can select an Owner perspective and read its overview,
  Goodreads link and statistics without gaining write authority. Loans retain
  their deliberately shared Owner custody while every Viewer projection omits
  the borrower and private notes from per-book, overview and statistics
  responses. Each rejected Viewer mutation is followed immediately by exact
  membership-perspective, reading-session, personal-record, loan and audit-row
  snapshot comparison. Audit details are also checked against both private
  loan markers. Focused reading/loan coverage passes 8 tests and the complete
  server suite passes 467 tests with one environment-dependent skip.
- [x] A4: Audit bookcases, shelves, containers, map projections, physical
  positions and rearrangement preview/apply. The central
  `test_physical_library_authorization_audit.py` scenario now exercises two
  Owners plus `CATALOG_ONLY` and `CATALOG_AND_MAP` Viewers against one populated
  physical library. It proves shared Owner custody by previewing and applying a
  real rearrangement, proves preview is read-only, hides the map completely
  from catalogue-only membership, and exposes a non-editable projection to the
  map Viewer. Viewer attempts to create, update or delete furniture, move a
  book, save visual layout, or preview/apply rearrangement all receive generic
  denial and are followed immediately by exact book, hierarchy, visual-layout
  and audit-row snapshot comparison. Focused physical-library coverage passes
  11 tests and the complete server suite passes 468 tests with one
  environment-dependent skip.
- [x] A5: Audit library invitations, membership listing, map-scope changes,
  promotion, downgrade, removal and final-Owner protection, including stale and
  concurrent requests. `test_membership_authorization_audit.py` now exercises
  two Owners, both Viewer scopes and an invited non-member through the complete
  management lifecycle. Viewers receive only the catalogue-safe member summary
  and every attempted invitation or membership mutation is generically denied
  with exact library, membership, invitation and audit snapshots left
  unchanged. Owners are proven able to change scope, promote, downgrade,
  remove and revoke; a revoked invitation remains unusable, a removed Owner's
  still-authenticated session immediately loses authority, and the final Owner
  cannot remove itself. The PostgreSQL integration gate additionally launches
  reciprocal Owner removals in independent concurrent sessions and requires
  exactly one success, one safe rejection and exactly one surviving Owner.
  Focused API coverage passes 8 tests and the complete local server suite passes
  469 tests with only the environment-dependent PostgreSQL gate skipped; that
  concurrency assertion remains subject to the required CI PostgreSQL run.
- [x] A6: Audit Local ZIP preflight/consolidation and Server export/import,
  including cross-library job IDs, source identity mapping and failed-import
  residue. `test_import_export_authorization_audit.py` creates a valid Local ZIP
  job and portable export, then proves that both Viewer scope and an unrelated
  Owner receive generic denial for preflight, job lookup, cancellation, both
  consolidation variants and export. A valid job UUID paired with the foreign
  library remains unusable, and the original Owner's already-authenticated
  session loses every operation immediately after membership removal. Every
  rejection is followed by an exact database and staging/export byte snapshot.
  The Server ZIP round-trip additionally rejects an identity mapping to a
  non-Owner and an omitted personal-data mapping without adding books,
  readings or objects or changing the ready job; only an explicit mapping to a
  destination Owner succeeds. Focused coverage passes 2 tests and the complete
  local server suite passes 470 tests with one environment-dependent skip.
- [x] A7: Audit library and account deletion, 48-hour recovery, expired tokens,
  session revocation and final cleanup. The central
  `test_deletion_recovery_authorization_audit.py` scenario proves that a former
  Viewer and an unrelated user cannot restore a deleted library even with its
  valid deletion UUID, and that every rejected request leaves the complete
  recovery tombstone unchanged. The original Owner is also denied after the
  48-hour deadline. Account deletion revokes two already-established sessions
  immediately; the genuine recovery token becomes unusable after expiry and
  remains unconsumed. Finalization then deletes the user and private profile
  object and removes username, email, token hash, membership snapshot and
  object manifest from the retained tombstone. Existing positive-path tests
  continue to prove successful library and account recovery inside the window
  and single-use account tokens. Focused lifecycle coverage passes 20 tests;
  the complete local server suite passes 472 tests with one
  environment-dependent skip.
- [x] A8: Audit profiles, discoverability, quota projections and every
  administrative field for overexposure. The central
  `test_profile_storage_authorization_audit.py` coverage proves the exact
  profile projection seen by co-Owners, both Viewer scopes, a foreign Owner and
  an unrelated authenticated user for every explicit visibility group. A real
  stored profile image follows the same policy without exposing its object key
  or digest; private images and inactive-account profiles return the same 404
  shape as absent resources, and denied reads leave profile state unchanged.
  The intentionally authenticated custom-pronoun projection remains explicit.
  Anonymous callers cannot use account, profile or storage routes, and the
  private account endpoint returns only the current account's documented five
  identity fields. No global user-search endpoint exists: cross-account profile
  discovery requires a previously known UUID and never exposes email, account
  state, verification, session, entitlement or allocation data. Storage
  projections are private, aggregate ratios: Owners see only libraries they
  own, while Viewers and unrelated users receive no library allocations; raw
  byte counts, plan codes and foreign identities are absent. Focused profile
  and storage coverage passes 12 tests, and the complete local server suite
  passes 475 tests with one environment-dependent PostgreSQL skip.
- [x] A9: Audit CSRF, session fixation/rotation, revoked sessions, concurrent
  membership changes and requests issued after access removal. The central
  `test_session_membership_authorization_audit.py` coverage inventories every
  unsafe API route and requires each authenticated mutation to depend on CSRF;
  the seven public account-lifecycle operations and the authenticated,
  read-only rearrangement preview are the only explicit exceptions. A login
  replaces attacker-selected session and CSRF cookies without storing their
  values. The audit found and fixed root-path cookie shadowing: login and logout
  now expire any stale `/` session cookie while the genuine HttpOnly session
  remains restricted to `/api/v1`. Rotation revokes the old session, rejects
  old-session/new-CSRF and
  old-session/old-CSRF combinations, and rejects an old CSRF token paired with
  the new session. Revoking all sessions invalidates two independently
  established session/CSRF pairs before either can read or mutate again. A
  deterministic temporal interleaving authenticates an Owner request, removes
  that Owner's membership immediately before resource authorization, and
  proves the request receives a generic 404 without creating a book; the stale
  session remains a valid account session but has no library access, while the
  surviving Owner retains access. The existing PostgreSQL rehearsal continues
  to exercise reciprocal Owner removal in independent concurrent transactions.
  Focused authentication, membership and PostgreSQL coverage passes 12 tests
  with only the environment-dependent PostgreSQL gate skipped locally; the
  complete local server suite passes 479 tests with the same single skip.
- [x] A10: Convert every discovered defect into a regression test and publish a
  matrix containing endpoint, actor, expected result, actual result, revision
  and evidence. Zero unresolved authorization defects are permitted.

  Evidence: `docs/OWNER_VIEWER_AUTHORIZATION_MATRIX.json` publishes 28
  traceable rows covering A1-A9 against revision
  `4c09b58c28c7527c482b591891d3bdcde1d35671`. Every row names the endpoint or
  endpoint family, actor, expected and actual result, accepting revision and
  exact test function. Its findings ledger records the fixed root-cookie
  implementation defect and the two corrected audit-fixture defects; each has
  a live regression and the unresolved-defect list is empty.
  `test_authorization_audit_matrix.py` fails if an audit section disappears, a
  revision is not immutable, an evidence file/function no longer exists, a
  finding is not fixed or any unresolved authorization defect is added. The
  focused authorization suite and complete server suite are required to pass
  before this acceptance is merged. **The Owner/Viewer authorization audit is
  complete.**
