# BOOKPILE physical-geometry specification

Status: active normative specification. The Server Phase 4D implementation is
accepted and merged into `main`. Any future refinement or controlled Local
backport is tracked only in `../BOOKPILE_MASTER_WORK_PLAN.md`; this document
defines behaviour and does not maintain a separate work queue.

This document is the canonical specification for combining measured physical
dimensions with BOOKPILE's editable visual layout. Implementation begins in
Server. A later Local release may receive a controlled backport; the populated
Local installation is never a development or migration target.

## 1. Product decisions

- Store measurements as positive integer millimetres. The initial UI uses
  millimetres only.
- A library has one shared canonical geometry, not separate manual and
  physical maps. All Owners edit it and Viewers see the same projection.
- The library has an Owner-controlled `geometry_mode`:
  - `MANUAL`: dimensions are informative and users edit geometry directly.
  - `PHYSICAL`: measured dimensions recalculate the same canonical geometry;
    missing measurements use explicit estimated/manual fallbacks.
- Switching from `PHYSICAL` to `MANUAL` freezes the latest calculated
  geometry. `Refresh proportions from physical dimensions` is an explicit
  repair/recalculation command, not an everyday requirement.
- A physical inconsistency normally saves the truthful metadata and returns a
  visible warning. A technical failure or broken relational invariant rolls
  back the entire transaction.

## 2. Coordinate system

Top-level furniture uses an unbounded world measured in millimetres:

- `x`: left edge;
- `floor_y`: baseline on which the furniture stands;
- `width` and `height`: outer dimensions;
- rendered top edge: `floor_y - height`.

Different `floor_y` values preserve the existing ability to imply depth.
Consequently, `x=500`, `width=400`, followed by `x=900` means touching
furniture; placing the second item at `x=1300` leaves a 400 mm gap.

Existing abstract Server layouts will be migrated without changing their
appearance using one old world unit = 20 mm:

```text
x_mm       = old_x * 20
width_mm   = old_width * 20
height_mm  = old_height * 20
floor_y_mm = (old_y + old_height) * 20
```

The migration is additive/reversible where practical, rehearsed on disposable
PostgreSQL, and checked before consolidation. A coordinate-system version
prevents later code from guessing which interpretation applies.

## 3. Furniture and shelves

- Known furniture `width_mm` and `height_mm` define its front-view aspect and
  world size. Depth remains useful metadata but does not directly resize the
  front view.
- Mixed measured/unmeasured furniture is allowed. Unmeasured items preserve
  manual proportions and use the median scale of measured furniture when a
  world conversion is needed; they are marked as estimated.
- A shelf is an explicit rectangular usable compartment inside its furniture,
  not a proportional share of the other shelves. Its canonical map geometry
  therefore requires a furniture-relative horizontal coordinate, floor
  baseline, width and height. In `PHYSICAL` mode, recorded
  `usable_width_mm`/`usable_height_mm` determine that rectangle's size. For
  example, a 200 mm shelf in 1000 mm furniture occupies exactly one fifth of
  its height; unused space remains visibly solid furniture rather than being
  redistributed among shelves.
- Shelf horizontal alignment is `LEFT`, `CENTER` (default), or `RIGHT`, with a
  signed millimetre offset from the selected alignment. Vertical coordinates
  use the same positive-up floor-baseline convention as furniture.
- Shelves are always fully contained by their furniture and never overlap.
  These are hard relational invariants: a shelf edit or furniture resize that
  violates them must be rejected rather than stored as a warning.
- Furniture has a configurable default shelf-numbering/placement direction:
  `TOP_TO_BOTTOM` (default), `BOTTOM_TO_TOP`, `LEFT_TO_RIGHT`, or
  `RIGHT_TO_LEFT`. This supports both conventional tall bookcases and wide
  furniture divided into vertical compartments. Shelf number remains an
  identifier/order; explicit geometry becomes authoritative after placement.
- `usable_depth_mm` remains metadata for capacity and future depth rendering;
  it does not alter the initial front-view rectangle.
- A sum of usable dimensions that exceeds the furniture is an immediate
  hard conflict when it causes shelf overlap or escape from the furniture.
- Resizing furniture directly in `PHYSICAL` mode edits millimetres and shows
  the live mm value. In `MANUAL` mode it edits presentation geometry only.

### Canonical shelf, frame, and separator model

Furniture measurements are exterior dimensions. Their independent fallbacks
are 2200 mm high, 800 mm wide, and 280 mm deep. Shelf measurements are the
interior usable dimensions of a compartment. Every value exposed by the
editor identifies both its unit and its source: `ENTERED`, `FALLBACK`, or
`DERIVED`. Manual furniture geometry still uses millimetre-shaped world units,
but labels them as fictitious unless recorded physical dimensions make them
real. There is only one canonical map; no parallel manual and physical maps
may drift apart.

Each furniture item has an immutable distribution direction once physical
structure exists: `TOP_TO_BOTTOM`, `BOTTOM_TO_TOP`, `LEFT_TO_RIGHT`, or
`RIGHT_TO_LEFT`. The UI uses those full names. A direction change is allowed
only before shelves and containers exist. Shelf numbering follows that
direction, while every shelf has an explicit, furniture-relative rectangle.

Fallback shelf dimensions are preferred dimensions, not sibling weights:

- vertical distribution: 14% of furniture height, 95% of its width when the
  default 2.5% frame is present on both sides, and
  99.75% of its depth;
- horizontal distribution: the height remaining after the upper closure and
  lower board, 14% of its width, and
  99.75% of its depth.

If preferred fallback compartments do not fit, fallback-only dimensions are
compressed equally and proportionally, never below 5 mm. Entered dimensions
are never compressed. A structure that still cannot fit is rejected.

For vertical furniture, each compartment may have its own left and right
frame. The furniture also has upper and lower closures and horizontal
separators between consecutive shelves. Residual space follows the numbering
direction: it is absorbed by the lower closure for top-to-bottom furniture and
by the upper closure for bottom-to-top furniture. For horizontal furniture,
each compartment may have its own upper closure and lower board; vertical
separators divide consecutive shelves. Residual width is shared equally by
separators, or by the two outside frames when there are no separators. If one
outside frame is zero, the other receives all residual space; if neither
exists, the shelf spans the furniture.

Every non-zero frame, closure, board, separator, or compartment dimension is
at least 5 mm. Separators have no free offset: a partial separator touches its
selected top or bottom anchor. In horizontal furniture, a zero upper closure
causes homogeneous separators to use 50% height; otherwise they use full
height.

`Homogeneous structure` is enabled by default. In vertical furniture it keeps
left/right frames equal and all separator thicknesses equal. In horizontal
furniture it equalizes lower boards plus separator thickness, height, and
bottom anchoring. Enabling it previews and confirms any destructive visual
normalization; disabling it preserves the current values and permits
per-shelf asymmetry, including zigzag/S-shaped compartments.

Only the physically uppermost compartment may be marked `Open top shelf`.
That removes its upper closure and side frames. It cannot be enabled when an
entered shelf width is incompatible with the furniture width; an explicitly
full-width top shelf is valid. Other shelves require their containing frame.

Shelves never overlap or escape furniture. New shelves are placed atomically
at the end of the numbering direction with their separator and preferred
fallbacks; they are not created if no valid fit exists. Furniture resizing,
mode changes, entered-dimension changes, and homogeneity changes use preview
and confirmation whenever they displace geometry. Invalid previews cannot be
applied. `PHYSICAL` to `MANUAL` freezes the calculated rectangles as editable
percentages; `MANUAL` to `PHYSICAL` previews the entered/fallback physical
projection before replacing derived geometry.

Depth is stored and must not exceed furniture depth, but it does not yet alter
the front-view renderer. In `MANUAL`, shelf and container controls use clearly
labelled percentages relative to their parent. In `PHYSICAL`, they use clearly
labelled millimetres and entered physical dimensions remain read-only wherever
the visual value is derived from them.

The current `height_weight` implementation is transitional. It must be
replaced by an additive, backed-up migration to explicit shelf rectangles and
structural settings, preserving the pre-migration appearance before physical
projection is adopted.

## 4. Books and fallbacks

Book dimensions mean:

- `height_mm`: spine length;
- `width_mm`: front-cover width;
- `thickness_mm`: spine thickness.

Each axis is independently nullable. Rendering fallbacks are evaluated per
axis:

1. measured value;
2. for thickness, pages multiplied by the catalogue's median measured
   thickness-per-page ratio;
3. median known value for that axis;
4. final defaults: 20 mm thickness, 220 mm height, 150 mm width.

Zero and invalid values are treated as unknown. Measurements over 2000 mm or
over 50% of a non-empty assigned container produce a confirmable warning.

ROW geometry uses the sum of book thicknesses as occupied width and the
tallest book as height. Books are bottom-aligned, giving naturally stepped
tops. PILE geometry uses summed thickness as height and the longest rotated
book as width. Initial PILE alignment is `RIGHT`; `LEFT`, `CENTER`, and later
fine offsets remain extensible options.

## 5. Containers and accordion behaviour

Containers do not need stored physical dimensions. Their occupied physical
size is derived from books and their shelf:

```text
ROW width  = sum(thickness) / shelf usable width
ROW height = max(book height) / shelf usable height
PILE width = max(book height) / shelf usable width
PILE height= sum(thickness) / shelf usable height
```

The resulting percentages update the existing canonical container geometry.
The transverse axis remains unchanged unless explicitly edited.

When a container grows, preserve its anchor and recursively move neighbouring
containers in the growth direction when they have room. Only containers in
the same shelf layer constrain one another; foreground and background do not
push each other. When movement cannot satisfy the required size, render the
truthful occupied size even if it overlaps or exits the shelf and apply an
immediate translucent red warning with a tooltip. Shrinkage leaves physical
free space rather than stretching the remaining books.

Physical warnings visible in the normal map include out-of-shelf geometry,
same-layer collision, missing support, impossible internal dimensions,
accidental furniture overlap, and oversized items. A later data-review mode
may additionally expose estimated or suspicious measurements.

## 6. Supports

The existing pile-only support representation becomes a generic, acyclic
same-shelf/same-layer support graph:

- `support_kind`: `SHELF` or `CONTAINER`;
- nullable `support_container_id`;
- allowed initially: ROW on shelf, ROW on PILE, PILE on shelf, PILE on ROW;
- rejected: ROW on ROW, PILE on PILE, empty-container support, cross-layer or
  cross-shelf support, and cycles.

Dependants recalculate when their support moves or changes size. A PILE on a
stepped ROW is initially horizontal at the tallest relevant contact, possibly
leaving a visible gap. A later enhancement may compute the upper envelope,
two contact points, tilt angle, rotated hitboxes, and collisions. That realistic
two-contact tilt requires no new persisted measurement but is deliberately
deferred because it substantially complicates rendering and interaction.

### 6.1 Individual ROW book support after the accordion (Server)

In PHYSICAL mode, resolve ordinary horizontal movement first. For a residual
ROW/PILE conflict among floor-aligned roots, combine available gaps in shelf
order if all roots in the movable span are on the floor and their widths
fit. Roots carrying explicit dependants stay fixed and bound each span.
Consider individual support only when the floor widths exceed the usable
width. Restrict it to adjacent ROW and PILE roots on the same shelf, layer
and floor. Keep explicit support chains, ROW/ROW and PILE/PILE unchanged.

Use physical position order (first PILE book at the top), the projected
anchors, actual pile alignment and resolved dimensions. Each participating
container needs at least one explicitly measured axis on a book. Missing
axes still use the existing estimates. A fully unmeasured container keeps
its filled envelope, which provides no evidence of an exposed step.

For each overlapping upright spine, intersect its horizontal base with
the highest horizontal book it encounters. Require at least **8 mm** of
continuous contact on that surface, independent of the spine's centre or
percentage supported. A smaller positive overlap obstructs descent to
lower steps. Keep the pair's warning if any affected spine cannot be
supported. Resolve at most one pile per row. Preserve ceiling and third
container warnings. This front projection does not simulate stability,
depth, tilt or rotation.

The physical library response exposes read-only `books[].elevation_mm`
above the row baseline (zero by default). Recompute on projection without
changing membership, order, the stored row envelope or the support graph.
For example, 8 mm of contact on an exposed 22 mm bottom book raises only
the contacting spine by 22 mm. Removing that book recomputes the level.

The Server map uses projected shelf dimensions for the millimetre scale,
including shelves with derived dimensions. Draw raised rows after their
neighbours in the same layer. Their unused rectangular area must allow
inspection of the supporting book. On these shelves, copies displayed in
Reading or On loan retain their assigned slots for projection. Editing a
container or shelf invalidates saved elevations on that shelf until the
server projects the saved layout again.

Rearrangement preview and Apply use the same physical projection of planned
positions, including moves within a row. The response includes changed
container layouts, a sparse `elevations_mm` map keyed by book ID (absence
means zero) and current `diagnostics`. Use the preview instead of combining
its elevations with saved ones. A measured destination uses the physical
projection and its warnings instead of proportional page capacity. MANUAL
and fully unmeasured destinations retain the previous capacity rules. Open
gaps retain provisional proportional targets and prevent Apply. Recheck
the revision including dimensions, page counts, mode and layout before
committing. No new persisted book field or database migration is required.

Regression example: on an 850 mm shelf, place a 100 mm spine after a
300 mm spine beside a right-aligned pile with a 460 mm bottom book and
400 mm upper book. The 10 mm overlap lifts the second spine by the bottom
book's 22 mm thickness. Preview must leave the saved books untouched.
Reload after Apply must match preview. Reordering the row transfers the
lift to its new last spine.

**Staging acceptance · 31e670b · #230 and #231.** The operator reported a
successful deployment. The unchanged shelf showed one upright spine resting
on the exposed bottom book without a collision overlay. The operator verified
that both the raised copy and the exposed lower book were individually
selectable and that container inspection still placed the upright copy in
its original row with the other three books. No rearrangement was required.

## 7. Persistence and derived diagnostics

Existing dimension, hierarchy, layout-revision, row-anchor, placement, and
visual-layout data remain useful. Server needs a backed-up migration adding or
clarifying:

- library/layout `geometry_mode` (`MANUAL` or `PHYSICAL`);
- `coordinate_system_version`;
- explicit `floor_y` semantics;
- generic container support fields;
- `pile_alignment` (`LEFT`, `CENTER`, `RIGHT`).

Measurement source and physical violations are normally derived, not stored.
Map/layout responses can include structured diagnostics with entity, severity,
kind, and message. This avoids stale warning rows after metadata changes.

A physical-mode write is one transaction: update measurements, recalculate
affected containers, run accordion movement, recalculate support dependants,
detect violations, and persist the book/furniture plus canonical geometry.
Optimistic layout revisions and library-scoped PostgreSQL locks prevent stale
or cross-Owner writes.

## 8. Editing and rearrangement are separate workflows

`Edit layout` manages furniture, shelves, containers, anchors, supports, and
alignment. Its precise controls will live in a floating, minimizable map panel;
direct drag/resize is an additional interface over the same validation service.

Direct manipulation is deliberately selection-first. The user first chooses
exactly one furniture, shelf, or container; only that active object then shows
its relevant move/resize handles and precise controls. Unselected objects never
show handles. This keeps dense furniture legible on desktop and prevents small
touch targets from covering shelves and books on mobile. Changing selection
removes the previous handles before displaying the new set.

`Reorganize books` moves physical copies between positions and containers. It
must port Local's squeeze, swap, continue, collapse, leave-gap, preview,
multi-move chain, and atomic Apply semantics into library-scoped PostgreSQL.
Provisional geometry is frozen while a chain is being composed, recalculated
on Apply, and fully rolled back on failure.

### 8.1 Catalogue and map navigation (Server)

Align catalogue locations independently of the available actions. Show
furniture, shelf and container, then position on separate lines. Preserve
custody and return information. A placed copy opens its library's full map
with that copy selected and room for the inspector. A missing placement
does not create a location link.

The inspector opens a removable catalogue filter. Use `book_id` for one
exact copy, including duplicate titles, or `container_id` for all assigned
copies in a row or pile, initially sorted by ascending physical position.
These UUID filters require current map access. Scope both results and
counts to the authenticated library before pagination and combine with
ordinary filters. A foreign identifier gives no matches. Catalogue-only
Viewers cannot use either map filter. Carry navigation in memory within
the selected library. Clearing a container filter restores the previous
catalogue order. Map navigation itself never writes account preferences.

**Staging acceptance · 2026-12-23 · f86c948 · #232.** The operator confirmed
all five checks on the deployed Server build:

1. Locations aligned across rows with different actions and long furniture names.
2. A location opened the fitted library map with the correct copy selected
   and its inspector visible.
3. Returning from a book showed only that copy. Clearing the filter restored
   the full catalogue.
4. Returning from a pile showed its assigned copies in physical order.
   Clearing the filter restored the previous author ordering.
5. A dismissed filter stayed cleared after the language or perspective check.

This verifies the in-memory round trip. Reloading the page, signing in again
and synchronizing the preferred order across devices were outside this test.

### 8.2 Catalogue order preferences (Server)

Migration `0036_catalogue_order` adds `catalogue_sort_by` and
`catalogue_sort_order` to `library_memberships`. Existing and new memberships
default to title ascending. The previous application can ignore these columns.
Dropping them would discard saved preferences.

Library summaries return the signed-in member's order. Owners and Viewers
can PUT `/api/v1/libraries/{library_id}/catalogue-order` with exactly
`sort_by` (an ordinary catalogue sort key) and `sort_order` (asc or desc).
Require CSRF and member mutation limits. Return 204 on success. A reading
perspective never changes whose preference is saved.

Save explicit quick or applied advanced order changes. Exclude random
suggestions, searches, filters, pagination and temporary container ordering.
Explicit physical sorting outside a container is a normal preference.
Another device reads the saved value when loading library summaries.

**Staging acceptance · 2026-12-23 · 7d58c36 · #235.** The operator confirmed
all four checks after deployment:

1. Descending author order survived a page reload.
2. Signing out and back in restored the saved order.
3. Clearing a pile filter after map navigation restored descending author order.
4. A second browser or device loaded the same preference.

Separate membership isolation is covered by the automated API test
`test_catalogue_order_is_private_to_each_membership`.

## 9. Server implementation order

1. Restore location presentation in catalogue rows and per-book placement;
   remove the temporary global `Position books` form.
2. Port visual `Reorganize books` into Library Map using the existing tested
   Local algorithms behind Server authorization and transactions.
3. Back up and migrate Server for the geometry mode, coordinate version,
   generic supports, and PILE alignment.
4. Implement and test the pure physical-geometry/accordion engine and its
   structured warnings.
5. Integrate the precise editor as a floating/minimizable map panel.
6. Add selection-first direct layout manipulation over the same service: select
   one object, then reveal handles only for that object.
7. Validate desktop, phone, and tablet behaviour before closing Phase 4D.

### Implementation record

Accepted on 2026-09-02:

- A verified PostgreSQL and private-object backup preceded the reversible
  schema-v9 rehearsal and live migration.
- Schema v9 stores `MANUAL`/`PHYSICAL`, coordinate-system version 2,
  millimetre furniture/outside-area geometry, generic acyclic supports, row
  anchors, and PILE alignment. Existing catalogue and layout records were
  preserved.
- The editor exposes millimetres only. Container positions are internally
  converted to compatible canonical percentages: anchor/alignment position is
  measured from the shelf's left edge, while bottom clearance is relative to
  the immediate support and zero means physical contact.
- Background containers resting on a shelf may retain a visual depth offset;
  foreground or container-supported geometry cannot float.
- Per-axis book fallbacks are implemented and tested: measured value,
  page-derived thickness where possible, catalogue median, then 20/220/150 mm
  defaults.
- `MANUAL` rendering remains isolated from physical projection, preventing
  partial physical data from changing an existing manual map. Wheel zoom no
  longer has a fixed world-width ceiling.
- Physical projection is implemented for non-empty ROW/PILE containers. Their
  occupied width and height are derived from per-axis book measurements and
  documented fallbacks; the precise editor therefore locks those two derived
  fields in `PHYSICAL` mode while retaining editable anchors, alignment and
  support. Empty containers retain editable provisional geometry.
- Schema v10 removes obsolete `0–100` persistence bounds and widens the four
  container geometry numerics. This allows truthful physical overflow while
  retaining positive width/height constraints and immediate red diagnostic
  overlays. The migration was backed up and rehearsed upgrade/downgrade/upgrade
  against disposable PostgreSQL before application.
- Top-level vertical coordinates now consistently use a mathematical axis:
  `floor_y=0` is below `floor_y=1800`. Furniture, Reading and On-loan areas all
  use left edge, floor baseline, width and height semantics.
- Newly created unmeasured furniture keeps null physical metadata, receives a
  distinct persisted fallback map rectangle, and accepts negative horizontal
  world coordinates without transient number-input correction.
- Schema v11 adds explicit shelf rectangles plus furniture direction,
  frame/closure/separator settings and per-shelf source, alignment, offset,
  open-top and non-homogeneous structure fields. The PostgreSQL migration was
  backed up, rehearsed through upgrade/downgrade/upgrade, then applied without
  changing the 15 books, 2 shelves, 4 containers or private cover objects.
- Existing shelf appearance is backfilled from the previous normalized
  geometry. The renderer also retains a defensive legacy fallback so a rolling
  frontend/backend restart cannot hide shelves or crash the editor.
- Acceptance confirmed preservation, no-op saves, MANUAL percentage controls,
  PHYSICAL recalculation, absolute shelf height, derived-field locking,
  atomic rejection of a shelf that cannot fit, and immutable distribution
  direction once a shelf exists.

The schema-v11 structural-control checkpoint is now accepted. Independent
per-shelf controls are revealed only when homogeneity is disabled; restoring
homogeneity warns before recalculation. The checkboxes are compact and the
exceptional alignment offset lives under an explicit advanced disclosure.
Furniture direction and initial homogeneity can be chosen when empty furniture
is created, while direction remains immutable after its first shelf.

Editor selection now cascades from furniture to shelf to container, so empty
furniture cannot expose another furniture's containers. Independent controls
also follow the distribution axis: vertical furniture shares upper/lower
closures and exposes per-shelf side frames, while horizontal furniture shares
side frames and exposes per-shelf upper/lower boards. Outside-library area
controls are explicitly labelled in millimetres.

### Final Phase 4D implementation checkpoint — accepted 2026-09-04

The final branch increment required no schema migration and preserved the
accepted precise editor and canonical backend validator:

1. [x] Extract the existing precise controls into reusable panel content without
   changing their payload or save semantics.
2. [x] Open that content from Library Map as a floating overlay that can be
   minimized to a compact header, restored, or cancelled. The panel is not a
   second editor: it and the map share the same active draft.
3. [x] Introduce an explicit layout-editing interaction state, separate from book
   and container inspection and from `Reorganize books`.
4. [x] Synchronize map and panel selection for one entity at a time. Selection
   precedes manipulation; only the active entity receives handles.
5. [x] Add manipulation incrementally: furniture position and eligible size,
   shelf placement/eligible size, then container anchor/alignment and eligible
   size. PHYSICAL measurements and occupied-container dimensions that are
   already derived remain locked.
6. [x] Convert pointer/touch screen coordinates through the existing camera
   into world millimetres and keep all movement in a local revisioned draft.
   Touch pointers receive slightly larger handles while preserving exact world
   geometry.
7. [x] Preserve atomic `Apply`, exact `Cancel`, stale-revision rejection,
   library-scoped authorization, and Viewer read-only behavior.
8. [x] Run backend and frontend regression coverage and complete desktop,
   phone, and tablet acceptance. Final verification: 80 backend tests passed
   with 1 skipped; 28 frontend tests passed; TypeScript/Vite build and ESLint
   passed. Browser acceptance confirmed precise edits, selection-first direct
   manipulation, minimization, Apply, Cancel, and responsive touch behavior.

The closing correction distinguishes measured size from structural placement.
An entered furniture or shelf dimension produces a prominent locked-source
notice and cannot be resized in the map. A measured shelf can still be moved
through its frames, closures, separators, alignment, and offset. The frontend
now mirrors the canonical shelf projection while a draft is open, so precise
structural changes and the selected shelf's move handle preview immediately;
the backend remains authoritative and reprojects and validates the complete
structure on atomic Apply.

Phase 4D is closed. More elaborate support visualization, tilted PILE rendering,
and any additional accordion refinements remain optional future map work rather
than blockers for the shared physical-library foundation.

## 10. Edition boundary and future Local work

Server receives this implementation first because it already stores dimensions
and its physical-map architecture is under active development. No change is
made directly to `C:\Users\Russula\.code\_PERSONAL_LIBRARY_MANAGER`.

A future Local release will use a separate branch/worktree, a fresh verified
ZIP restored into isolated acceptance data, and an additive SQLite migration.
Candidate backports include row anchors and supports in the UI, the shared
manual/physical geometry semantics, millimetre editing, physical warnings,
accordion behaviour, generic supports, PILE alignment, and eventually the
two-contact tilted PILE renderer. Local's stable v1.0.0 artefacts remain
immutable and older ZIPs remain supported.
