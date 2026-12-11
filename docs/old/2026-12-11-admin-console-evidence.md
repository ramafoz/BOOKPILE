# Historical administrative-console staging evidence

Archived from the master work plan on 2026-12-11. These are historical
observations, not current status or a checklist. Consult the [master work plan](../BOOKPILE_MASTER_WORK_PLAN.md)
for current delivery status and the Server runbook for active procedures.

#### Staging passkey and session rehearsal — 2026-11-26

Staging ran revision `d79995d0f1d5fd42582c393c9492a4a52a99d518`.
An active, verified test Owner received an explicit platform assignment via
the VPS workflow and registered a Windows passkey using the independent
operator-mailbox confirmation. An unauthenticated request returned `401` while
the feature was enabled. The test Owner's ordinary session could manage the
library but could not open an admin session until WebAuthn succeeded.

The operator created a book through the ordinary library session while the
admin session was active. The admin session was rejected after the 15-minute
idle window. In a separate session, a successful check extended the idle
window. Subsequent checks kept the same absolute deadline, and a check after
30 minutes was rejected despite recent activity. One sign-in retry after
expiry displayed a generic error. A subsequent assertion with the same
passkey succeeded; the cause of the earlier rejection was undetermined.

An audited VPS revocation invalidated an active admin session. The account
kept its Owner permissions. A3 verified all 16 rows at 21:39 UTC, and a scoped
lookup confirmed that row 16 was the successful revocation. The API returned
to healthy after disabling WebAuthn and the public probe returned `404`.
This rehearsal covers the Windows passkey and session slice. Physical-key
and full A5 acceptance remain open.

#### Staging security incident rehearsal

On 2026-12-07 at revision `54a4ad4625ba21bae47ffdd154070c3e485d9aa4`, the
operator opened a disposable incident on mobile. The bounded host listing
identified the synthetic request generated locally by the staging VPS. Its
pseudonymous correlation matched one event in the panel. The normalized list
showed event time, class, outcome, correlation and revision without an address.

After correcting the staging reveal setting, the operator confirmed that
cancelling the passkey prompt disclosed nothing and that successful
reverification revealed one address for the selected event. The operator hid
the result, closed the incident, checked that the closed case offered no
reveal control, and ended the administrative session. For the synthetic
event, the scoped A3 query returned two attempts, two successes and zero
failures, with the first attempt preceding the first success. The installed
verifier reported `Result=success` and `ExecMainStatus=0`. Denial when the
recorder rejects an audit write was exercised separately with a simulated
recorder in local tests.

Later on 2026-12-07, the guarded deployment of
`d06987ed53ca8b71927755ac55718bfc1e80bee0` completed with a verified
pre-deployment backup. Public readiness confirmed that revision and deep
reconciliation found all 433 expected objects, with zero missing,
mismatched or orphaned objects. On mobile in Galician, the operator accepted
the five peer sections and the separate incident and invitation controls.
This closes D3-L and the incident review and single-IP capabilities in A4.
The broader A5 acceptance remains open.

#### Staging invitation revocation rehearsal

On 2026-11-27 the guarded deployment, including a verified pre-deployment
backup, completed at revision `d7dd905d1cc42e1e1d74fbd839f91099429ba166`.
An anonymous request to `/admin-access` returned HTTP `404` before the test.
The operator temporarily enrolled an active, verified test account, enabled
admin WebAuthn in the staging API, and registered a passkey using the
independent operator-mailbox confirmation. After opening the admin session,
the operator completed a second passkey prompt and the console confirmed
revocation of an unused synthetic account invitation. The staging A3 verifier
completed successfully after the action.

The operator then revoked the temporary platform assignment. With WebAuthn
still enabled and the ordinary session still open, the browser's network panel
showed HTTP `404` for `/admin-access`. The operator disabled admin WebAuthn,
recreated only the API, verified HTTPS readiness on the same revision, and
confirmed that admin access was disabled in the running API. The five-minute
boundary is covered by automated tests; this browser rehearsal exercised the
successful step-up path. A2 and A5 still require the remaining route coverage
and full console acceptance.

#### Staging account directory rehearsal

On 2026-11-27 the guarded deployment, including a verified pre-deployment
backup, completed at revision `3ac8e90315bd1ea4ab31045dd7455a6f86e7836a`.
An external HTTPS check confirmed readiness on that revision and a generic
HTTP `404` for anonymous access to `/admin-access`. The operator temporarily
enrolled a verified disposable account, enabled admin WebAuthn for the staging
API, registered a passkey and opened an administrative session.

The operator opened **View accounts** and checked the disposable account's
detail in the browser. The active state and administrator assignment matched
the account, the successful sign-in time matched the ordinary sign-in, and
the storage used and quota fields were present. The detail exposed no email
addresses, book titles or library names.

The operator revoked the temporary assignment and confirmed HTTP `404` with
the ordinary session still open and WebAuthn still enabled. After disabling
WebAuthn and recreating only the API, the operator confirmed that the running
API had admin access disabled and that the staging audit integrity verifier
completed successfully. External HTTPS readiness still reported the same
revision. This covers the directory's functional browser rehearsal and
leaves the wider A5 acceptance open.

#### Staging invitation creation rehearsal

On 2026-12-06, the operator reported a successful guarded deployment, verified
pre-deployment backup and successful audit integrity verification on revision
`72264e0511f7384d718ea62ca0450f0851efa7eb`. An external HTTPS check confirmed
readiness on that revision and HTTP `404` for anonymous `/admin-access`.

In the browser, the operator reported creating and copying an invitation,
registering a disposable account, and seeing registration rejected when the
same link was reused. The browser displayed the generic error; the exact
HTTP response for reuse was not captured in the staging evidence. The operator
also successfully revoked a separate disposable invitation. The PostgreSQL
regression checks the specific rejection response and audit failure rollback.

The operator then ended the administrative session and confirmed that the
create-invitation control disappeared. Signing back in with the same passkey
restored the control. The disposable administrator's assignment and the console
remained enabled for the same rehearsal batch. Closing the batch still requires
withdrawing the assignment, checking denial with the feature enabled, disabling
the console and verifying audit integrity and readiness again.

#### Staging account actions rehearsal

On 2026-12-07, the guarded deployment completed on revision
`4a1fd15530051e8d0c14ebea0a9d9fa4e2a8e273` after verifying the pre-deployment
backup. The deep check reported healthy, with all 433 expected private objects
present and zero missing, mismatched or orphaned objects. The operator reused
the existing staging administrator and iPhone passkey and configured the
separate operator mailbox for the new account actions.

In the browser, the operator closed all sessions for a separate, verified
disposable account and confirmed that the old session stopped working and a
fresh sign-in worked. The operator then suspended the same account using the
email code and Face ID. The directory showed the suspended state, the old
session stopped working and a sign-in was denied with the generic invalid
credentials message. The operator noted that the message could prompt an
unnecessary reset attempt. The password-reset service only issues a token for
an active account. Private communication of account state remains a product
decision.

Initial reactivation attempts returned HTTP `409` after successful passkey
reverification. A bounded database read showed a pending reactivation code for
the current admin session and an eligible target. The precise rejection cause
was not established. After requesting a fresh code, the operator confirmed
that the account returned to active and could sign in again. Automatic
PostgreSQL coverage also confirms that reactivation does not revive revoked
sessions.

The operator confirmed the audit integrity verifier returned `Result=success`
and `ExecMainStatus=0`. An external HTTPS check confirmed readiness on the
deployed revision after the rehearsal. The staging console and temporary
administrator assignment were retained for the ongoing rehearsal batch, which
still needs its operational closeout. This covers the A4 functional rehearsal
and leaves the broader A5 acceptance open.

On 2026-12-07, the operator reported a successful guarded deployment of
`ff113d227fec4ad19d8bc74dee35136451b9544f`. External HTTPS readiness confirmed
that revision. In the browser, suspension succeeded on the second attempt.
The operator reported that the code taken from screenshot text recognition
failed, and that copying the code directly from the same message in Mail's
reply view worked. This points to a transcription issue in this rehearsal.
The causes of the earlier `409` responses were not established.

For reactivation, the operator confirmed that the console and email references
matched, that directly copying the new code and confirming with Face ID
succeeded on the first attempt, and that the private reactivation notice
arrived. The operator confirmed that the staging audit verifier returned
`Result=success` and `ExecMainStatus=0`. This rehearsal leaves the operational
closeout and broader A5 acceptance open.

#### Staging operational-health rehearsal

On 2026-12-07, public readiness reported revision
`af043a8ba9716a0cc17bc61ea2096604d93f397f` with both dependencies ready after
the guarded staging deployment. The operator enabled report publication on the
existing checks. Backup freshness, lightweight operations, deep reconciliation
and the A3 verifier all reported `Result=success` and `ExecMainStatus=0`.
The scheduled D5 run at 14:49 UTC published the first D5 report after the
publication configuration was installed.

The operator opened the read-only console in a mobile browser in Galician.
The screenshots show all five sections, a current backup, zero failed or
overdue emails and 433 expected and stored private objects, with zero missing,
orphaned or mismatched objects. All seven D5 totals and the four readiness
`503` counts were zero for that 15-minute window. A separate read-only
comparison matched the published totals against the collector output for the
same window. Replaying a retained aggregate from 2026-12-06 at 20:19 UTC
through the installed publisher into a temporary directory preserved the one
scanner probe and matched all seven totals. The replay left the live report
and external monitoring intact. A separate disposable aggregate fixture
sent repeated warning and critical signals and explicit recovery signals.
The operator confirmed one notification and one recovery for each channel,
no duplicate notifications, and both staging monitors back to green. The
wider A5 acceptance and staging batch closeout remain open. The temporary
assignment stays in place for the remaining console rehearsals.

## Historical route-matrix evidence

  On 2026-11-27, the [account directory route tests](../../server/tests/test_admin_access.py)
  used disposable accounts and covered both queries for these roles, both
  expiry boundaries, origin, both CSRF tokens, ordinary-session binding,
  pagination, response fields, unknown IDs and missing data. They verified
  that a later failed login did not replace the latest successful login and
  that shared storage exposed only the account's allocated share.
  The [PostgreSQL rehearsal](../../server/tests/test_postgresql_integration.py)
  also passed both queries under the restricted runtime role on a disposable
  database ending in `_test`.
  The [invitation creation route tests](../../server/tests/test_admin_access.py)
  also cover signed-out, ordinary, Owner and Viewer accounts, lost assignments,
  both expiry boundaries, origin, both CSRF tokens and ordinary-session binding.
  The PostgreSQL regression verifies successful creation under the restricted
  runtime role with synthetic accounts on a disposable `_test` database.
  On 2026-12-07, the same
  [route test suite](../../server/tests/test_admin_access.py) covered the health
  query for signed-out, ordinary, Owner, Viewer and valid administrator
  sessions, a revoked assignment, idle and absolute expiry, session binding,
  origin and both CSRF checks. It verified that the query does not renew
  the administrative session and reports unavailable dependencies without
  exception details.
  On 2026-12-08, the same route suite added a 75-case authorization matrix
  for the five incident endpoints used by `/admin-access`: query, open,
  close, events and reveal. It exercises the real HTTP routes and guards
  with synthetic accounts, incidents and event identifiers: signed out,
  ordinary account, Owner, Viewer, assigned administrator with only an
  ordinary session, revoked administrator, valid administrator, idle and
  absolute expiry, a different ordinary session, foreign origin, and missing
  or incorrect ordinary/admin CSRF headers. Denied requests do not reach
  the case-write or host-evidence adapters; valid requests reach the expected
  adapter and return non-cacheable responses.
  This is automated Server API evidence, not a browser or staging rehearsal.
  The matrix uses the existing in-memory database fixture and substitutes
  only the PostgreSQL case-write adapter and host evidence calls. The
  existing [PostgreSQL lifecycle test](../../server/tests/test_postgresql_integration.py)
  remains responsible for real case writes and atomic audit under the runtime
  role. The existing reveal route regression covers fresh passkey step-up,
  five-minute expiry, assertion/authorization reuse, incident/event binding,
  and denial on evidence-service failure; the
  [host reader tests](../../server/tests/test_raw_evidence_access.py) separately
  verify denial at either audit write before disclosure. These checks are
  reused rather than duplicated in the matrix.
  This first A5 increment does not close the all-route criterion, remaining
  authentication/recovery criteria or wider browser/accessibility acceptance.
  The temporary staging assignment remains in place for pending panel rehearsals.
  PR #206 merged as `f86c540` on 2026-12-08, incorporating the D3-L/A4 staging
  closeout; PR #207 then merged as `5517eaa`, incorporating this A5 matrix.
  The latter passed 130 targeted tests and the local Server suite (657 passed,
  four skipped because disposable PostgreSQL/Caddy were not configured).
  CI run `48054188590` passed all six gates, including PostgreSQL and Caddy,
  and Codex review reported no findings on `11ac616`. These merges did not
  deploy to staging or production and do not close the broader A5 criteria.
  The [account action route matrix](../../server/tests/test_admin_access.py) adds
  synthetic HTTP coverage for confirmation requests (suspend/reactivate),
  applying suspend/reactivate/session revocation and invitation revocation.
  It exercises signed-out, ordinary, Owner, Viewer, normal-session-only,
  revoked and valid administrators, both admin-session expiry boundaries,
  normal-session binding, origin, both CSRF controls and missing step-up.
  Confirmation requests correctly remain available without step-up; protected
  actions require it. Valid requests exercise the routes with synthetic mail
  and substitute only the PostgreSQL action functions. The existing PostgreSQL
  integration test exercises actual actions, confirmation expiry/reuse, audit
  failure and rollback. This is automated API evidence, not a browser rehearsal;
  the broader all-route and other A5 criteria remain open.
  The same suite adds HTTP matrices for registration/sign-in options and
  verification, administrative session and logout, and both step-up routes.
  They cover signed-out, ordinary, Owner, Viewer, revoked and eligible accounts,
  origin and ordinary CSRF; the session-bound routes additionally cover an
  ordinary session alone, both admin expiry boundaries, a different ordinary
  session and admin CSRF. Successful verification uses a signed synthetic
  passkey, including a registered credential; logout is followed by replay of
  the old admin cookies, rejection and confirmation that the ordinary session
  survives. Existing tests separately exercise replay,
  challenge expiry, origin/RP validation and user verification. These are
  automated Server API checks, not browser or staging acceptance. The full A5
  criterion remains open until the route inventory and remaining evidence are
  reconciled.
  The registered Server API currently has 19 `/api/v1/admin/` routes. The
  [route inventory regression](../../server/tests/test_admin_access.py) maps each
  registered path to its existing authorization test family and fails if the
  registered set changes without updating the mapping. This inventory does not
  itself prove every parameter or acceptance criterion; the page eligibility
  endpoint and Caddy navigation are covered separately by
  [admin page tests](../../server/tests/test_admin_page.py). Review the mapping and
  outstanding evidence before closing the all-route criterion.
  On 2026-12-09 the route inventory was reconciled with the registered API
  endpoints and their test families. The separate page-eligibility regression
  was extended to reject both synthetic Owner and Viewer memberships without
  a platform assignment. A registration/sign-in request intentionally requires
  only an ordinary session and an explicit assignment: an admin session is
  created by that flow. A separate regression exercises a registered passkey
  sign-in after the previous administrative session reaches each expiry limit.
  Successful invitation creation and the transaction/audit effects of account
  actions are covered separately in the PostgreSQL rehearsal; the in-memory
  authorization matrices substitute those database functions. The API inventory
  guard checks route presence and test references, not individual parameter
  coverage. The complete local Server suite passed 821 tests with four skipped
  (PostgreSQL and Caddy unavailable locally). CI run `48379329566` passed all
  gates, including PostgreSQL and shipped Caddy, on revision `493f794`; Codex
  review completed with no findings on that revision. The additional
  expired-session sign-in coverage passed both cases locally; CI run
  `48380846695` passed all gates and Codex reviewed revision `75dab97` with no
  findings. This closes the current route-matrix criterion; new recovery routes
  must meet it too. Recovery and browser/staging acceptance remain separate.

## Historical browser and accessibility evidence

  The 2026-12-09 staging invitation rehearsal displayed a generic red error
  after a user-cancelled passkey prompt. The operator accepted this feedback
  for the administrator-only console on the same date; no message change is
  required. This acceptance does not close the wider accessibility or browser
  criteria, or the remaining A2/A5 authentication rehearsals.
  On 2026-12-07 a local Chrome rehearsal of the Server frontend in `3f536a2`
  at 390 pixels verified five sibling admin sections, separate incident and
  invitation controls, the synthetic single-IP flow and removal of controls
  at admin logout. In a separate staging mobile session on 2026-12-07 at
  revision `54a4ad4625ba21bae47ffdd154070c3e485d9aa4`, the browser listed
  minimized events and the operator matched the synthetic event through the
  bounded host listing. The initial session lacked the reveal control because
  the API setting was disabled. The later
  [staging rehearsal](../BOOKPILE_MASTER_WORK_PLAN.md#staging-security-incident-rehearsal) covers the successful
  mobile reveal and the updated panel layout. Wider keyboard, screen-reader
  and browser coverage remains open.
  On 2026-11-27, an automated local Chrome rehearsal of revision `956655a`
  used a virtual passkey and a disposable PostgreSQL `_test` database. It
  verified creation and clipboard copy, a prefilled registration form with the
  secret removed from the address bar, and rejection when the same link was
  reopened in the same tab after registration. It also verified passkey
  step-up, revocation of a second invitation and rejection of its link. The
  [staging creation rehearsal](../BOOKPILE_MASTER_WORK_PLAN.md#staging-invitation-creation-rehearsal) completed
  the functional browser path. On the same staging revision, the operator
  confirmed visible keyboard focus with Tab and Shift+Tab, opening and leaving
  the account directory by keyboard, and usable invitation controls in a
  narrow Chrome viewport. A Windows Narrator pass covered the invitation
  controls and navigation into and out of the account directory. On a physical
  iPhone, the operator reported registering a replacement passkey and opening
  the administrative session with Face ID. The operator confirmed that the
  account directory, account detail and invitation controls were usable in
  portrait orientation. Wider keyboard, screen-reader and device coverage
  remains open.
  On 2026-12-07 an automated local Chrome browser rehearsal used a disposable
  account, a virtual passkey and synthetic health reports. Anonymous access
  returned HTTP `404` and the health query returned `401` with only the
  ordinary session. After passkey sign-in, the Spanish console displayed the
  attention and stale states in a 390-pixel viewport, refreshed the reports,
  moved focus into the view and restored it on close. Ending the admin session
  hid the control. The later
  [staging operational-health rehearsal](../BOOKPILE_MASTER_WORK_PLAN.md#staging-operational-health-rehearsal)
  covered the mobile view with live reports. Screen-reader and wider keyboard
  and device coverage remain open.

## Historical A3 staging evidence

Staging accepted A3 on 2026-11-24 at revision
`55953a7e4eb12ddee0a8569960a7bae5f92dec44`. API and email worker both reported
`bookpile_app`, `superuser=false`, runtime membership and no audit-schema
access. The writer login could execute only `append_entry`; neither writer nor
runtime had SELECT, UPDATE, DELETE or TRUNCATE on the ledger. Three synthetic
rows plus the audited D3-L list/reveal produced a healthy seven-row chain with
zero forbidden privacy fields. Backup `[identifier redacted]`
was verified with all three audit tables in its authenticated manifest. The
dedicated critical check passed controlled DOWN/UP delivery, and verifier and
retention timers are active at the reviewed schedules. Deep reconciliation
remained healthy at 433 expected and stored objects, edge enforcement remained
active, systemd had no failed units and normal human use passed.

The first transition also exposed an operational hazard: after the deployment
had written a successful target marker, the printed multi-command recovery
recipe was plausibly pasted back into the shell with the deployment transcript,
restoring the previous environment and containers. No deployment defect was
established and no further causal investigation is required. The new identities
and images were independently validated, the non-secret release references
were realigned, and one controlled recreation completed acceptance. The raw
recipe is now replaced by `rollback-staging.sh`, which derives both revisions
from the protected deployment marker, validates the snapshots, displays the
transition and requires an exact interactive `ROLLBACK`. A failed confirmed
rollback restores the forward configuration.
