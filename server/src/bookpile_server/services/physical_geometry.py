"""Pure calculations for BOOKPILE's canonical physical geometry.

This module deliberately knows nothing about SQLAlchemy or HTTP.  The same
calculations can therefore be tested before any result is persisted and can
later be reused by Local without coupling the two editions' storage layers.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from statistics import median
from typing import Iterable, Literal
from uuid import UUID


AxisSource = Literal["MEASURED", "PAGE_RATIO", "CATALOGUE_MEDIAN", "DEFAULT"]


@dataclass(frozen=True)
class BookMeasurement:
    id: UUID
    page_count: int | None = None
    height_mm: int | None = None
    width_mm: int | None = None
    thickness_mm: int | None = None


@dataclass(frozen=True)
class AxisValue:
    mm: float
    source: AxisSource


@dataclass(frozen=True)
class ResolvedBookMeasurement:
    id: UUID
    height: AxisValue
    width: AxisValue
    thickness: AxisValue


@dataclass(frozen=True)
class CatalogueDimensionDefaults:
    height_mm: float
    width_mm: float
    thickness_mm: float
    thickness_per_page: float | None


@dataclass(frozen=True)
class OccupiedSize:
    width_mm: float
    height_mm: float


@dataclass(frozen=True)
class GeometryDiagnostic:
    entity_kind: Literal["LIBRARY", "BOOKCASE", "SHELF", "CONTAINER", "BOOK"]
    entity_id: UUID | None
    severity: Literal["INFO", "WARNING", "ERROR"]
    code: str
    message: str


@dataclass(frozen=True)
class ContainerProjectionInput:
    id: UUID
    shelf_id: UUID
    kind: Literal["ROW", "PILE"]
    layer: Literal["BACKGROUND", "FOREGROUND"]
    x: float
    y: float
    width: float
    height: float
    row_anchor: Literal["LEFT", "RIGHT"]
    support_container_id: UUID | None
    pile_alignment: Literal["LEFT", "CENTER", "RIGHT"]
    shelf_width_mm: float
    shelf_height_mm: float
    books: tuple[ResolvedBookMeasurement, ...]
    derive_size_from_books: bool = True


@dataclass
class ProjectedContainer:
    id: UUID
    x: float
    y: float
    width: float
    height: float
    elevations_mm: dict[UUID, float] = field(default_factory=dict)


def _anchored_x(item: ContainerProjectionInput, width: float) -> float:
    if item.kind == "ROW":
        return item.x if item.row_anchor == "LEFT" else item.x + item.width - width
    if item.pile_alignment == "LEFT":
        return item.x
    if item.pile_alignment == "CENTER":
        return item.x + item.width / 2 - width / 2
    return item.x + item.width - width


MIN_CONTACT_MM = 8.0
_ROUNDING_MM = 1e-6


def _individual_support(
    row: ContainerProjectionInput, pile: ContainerProjectionInput,
    row_rect: ProjectedContainer, pile_rect: ProjectedContainer,
) -> dict[UUID, float]:
    """Resolve a residual edge overlap. Books arrive in physical position order."""
    scale = row.shelf_width_mm / 100
    pile_left = pile_rect.x * scale
    pile_width = pile_rect.width * scale
    alignment = {"LEFT": 0.0, "CENTER": 0.5, "RIGHT": 1.0}[pile.pile_alignment]
    # Position one is the top book. Use the highest surface under each
    # spine, even when a wider step below would provide more contact.
    surfaces = []
    height = 0.0
    for book in reversed(pile.books):
        height += book.thickness.mm
        start = pile_left + (pile_width - book.height.mm) * alignment
        surfaces.append((start, start + book.height.mm, height))

    elevations = {}
    x = row_rect.x * scale
    for book in row.books:
        end = x + book.thickness.mm
        if end > pile_left and x < pile_left + pile_width:
            for left, right, level in reversed(surfaces):
                contact = min(end, right) - max(x, left)
                if contact <= _ROUNDING_MM:
                    continue
                if contact + _ROUNDING_MM < MIN_CONTACT_MM:
                    return {}
                elevations[book.id] = level
                break
        x = end
    return elevations


def _movable_spans(
    ordered: list[ContainerProjectionInput], projected: dict[UUID, ProjectedContainer],
    referenced: set[UUID],
) -> Iterable[tuple[list[ContainerProjectionInput], float, float]]:
    # Explicit dependants keep their own horizontal anchors. Their roots
    # therefore partition the shelf into independent movable spans.
    start, left_limit = 0, 0.0
    for index, item in enumerate(ordered):
        if item.id in referenced:
            root = projected[item.id]
            yield ordered[start:index], left_limit, root.x
            start = index + 1
            left_limit = root.x + root.width
    yield ordered[start:], left_limit, 100.0


def _finish_accordion(
    group: list[ContainerProjectionInput], projected: dict[UUID, ProjectedContainer],
    left_limit: float, right_limit: float,
) -> set[frozenset[UUID]]:
    """Try combined free space before allowing individual support."""
    floor = [item for item in group if abs(
        projected[item.id].y + projected[item.id].height - 100
    ) < 1e-6]
    pairs = [
        (a, b) for a, b in zip(floor, floor[1:])
        if a.kind != b.kind
        and projected[a.id].x + projected[a.id].width > projected[b.id].x + 0.1
        and all(item.books and item.derive_size_from_books
                for item in (a, b))
    ]
    if not pairs:
        return set()
    if sum(projected[item.id].width for item in floor) <= right_limit - left_limit + 1e-9:
        # A neighbour can be against the wall while several smaller gaps
        # elsewhere still suffice. Preserve order and move only as needed.
        if len(floor) == len(group):
            edge = left_limit
            for item in floor:
                rect = projected[item.id]
                rect.x = max(edge, rect.x)
                edge = rect.x + rect.width
            edge = right_limit
            for item in reversed(floor):
                rect = projected[item.id]
                rect.x = min(rect.x, edge - rect.width)
                edge = rect.x
        return set()

    resolved = set()
    for a, b in pairs:
        row, pile = (a, b) if a.kind == "ROW" else (b, a)
        r, p = projected[row.id], projected[pile.id]
        if r.elevations_mm or min(r.x, p.x) < -0.1 or max(r.x + r.width, p.x + p.width) > 100.1:
            continue
        elevations = _individual_support(row, pile, r, p)
        if elevations:
            r.elevations_mm = elevations
            resolved.add(frozenset((row.id, pile.id)))
    return resolved


def _lift_intersects(
    item: ContainerProjectionInput, rect: ProjectedContainer, other: ProjectedContainer,
) -> bool:
    """A raised spine can reach a third container above the original row."""
    if not rect.elevations_mm or other.y + other.height <= 0:
        return False
    x = rect.x
    for book in item.books:
        end = x + book.thickness.mm * 100 / item.shelf_width_mm
        elevation = rect.elevations_mm.get(book.id)
        if elevation:
            bottom = rect.y + rect.height - elevation * 100 / item.shelf_height_mm
            top = bottom - book.height.mm * 100 / item.shelf_height_mm
            if (min(end, other.x + other.width) - max(x, other.x) > 0.1
                    and min(bottom, other.y + other.height) - max(top, other.y) > 0.1):
                return True
        x = end
    return False


def project_containers(
    inputs: Iterable[ContainerProjectionInput],
) -> tuple[dict[UUID, ProjectedContainer], list[GeometryDiagnostic]]:
    """Project truthful occupied sizes and make a best-effort accordion pass."""

    items = list(inputs)
    by_id = {item.id: item for item in items}
    projected: dict[UUID, ProjectedContainer] = {}
    diagnostics: list[GeometryDiagnostic] = []
    for item in items:
        size = occupied_size(item.kind, item.books)
        derive = bool(item.books) and item.derive_size_from_books
        width = size.width_mm / item.shelf_width_mm * 100 if derive else item.width
        height = size.height_mm / item.shelf_height_mm * 100 if derive else item.height
        clearance = 100 - item.y - item.height
        projected[item.id] = ProjectedContainer(
            item.id,
            _anchored_x(item, width),
            100 - clearance - height if item.layer == "BACKGROUND" else 100 - height,
            width,
            height,
        )

    # Explicit supports are fixed because dependants preserve their own x.
    roots = [item for item in items if item.support_container_id is None]
    groups: dict[tuple[UUID, str], list[ContainerProjectionInput]] = {}
    for item in roots:
        groups.setdefault((item.shelf_id, item.layer), []).append(item)
    referenced = {item.support_container_id for item in items if item.support_container_id is not None}
    supported_pairs: set[frozenset[UUID]] = set()
    for group in groups.values():
        ordered = sorted(group, key=lambda item: (projected[item.id].x, str(item.id)))
        spans = list(_movable_spans(ordered, projected, referenced))
        limits = {item.id: (start, end) for span, start, end in spans for item in span}
        for _ in range(len(ordered) * 2):
            changed = False
            for left_item, right_item in zip(ordered, ordered[1:]):
                left = projected[left_item.id]
                right = projected[right_item.id]
                vertical = min(left.y + left.height, right.y + right.height) - max(left.y, right.y)
                overlap = left.x + left.width - right.x
                if vertical <= 0.1 or overlap <= 0.1:
                    continue
                if right_item.id in limits and right.x + right.width + overlap <= limits[right_item.id][1]:
                    right.x += overlap
                    changed = True
                elif left_item.id in limits and left.x - overlap >= limits[left_item.id][0]:
                    left.x -= overlap
                    changed = True
            if not changed:
                break
        for span, start, end in spans:
            supported_pairs.update(_finish_accordion(span, projected, start, end))

    unresolved = set(projected)
    while unresolved:
        progressed = False
        for container_id in list(unresolved):
            item = by_id[container_id]
            if item.support_container_id is None:
                unresolved.remove(container_id)
                progressed = True
                continue
            if item.support_container_id not in projected:
                # Referential validation belongs to the service layer. Keep the
                # submitted rectangle intact so it can return a controlled 422.
                unresolved.remove(container_id)
                progressed = True
                continue
            if item.support_container_id in unresolved:
                continue
            support = projected[item.support_container_id]
            current = projected[container_id]
            # Support determines vertical contact, not horizontal placement.
            # The requested x already preserves the selected growth anchor via
            # _anchored_x(), allowing several piles to rest side by side on one row.
            current.y = support.y - current.height
            unresolved.remove(container_id)
            progressed = True
        if not progressed:
            break

    for item in items:
        rect = projected[item.id]
        top = rect.y
        if rect.elevations_mm:
            occupied = max(book.height.mm + rect.elevations_mm.get(book.id, 0) for book in item.books)
            top = rect.y + rect.height - occupied * 100 / item.shelf_height_mm
        if rect.x < -0.1 or top < -0.1 or rect.x + rect.width > 100.1 or rect.y + rect.height > 100.1:
            diagnostics.append(GeometryDiagnostic(
                "CONTAINER", item.id, "WARNING", "OUTSIDE_SHELF",
                "The measured books extend beyond the usable shelf area.",
            ))
    for index, first_item in enumerate(items):
        first = projected[first_item.id]
        for second_item in items[index + 1:]:
            if first_item.shelf_id != second_item.shelf_id or first_item.layer != second_item.layer:
                continue
            second = projected[second_item.id]
            if frozenset((first_item.id, second_item.id)) in supported_pairs:
                continue
            overlap_w = min(first.x + first.width, second.x + second.width) - max(first.x, second.x)
            overlap_h = min(first.y + first.height, second.y + second.height) - max(first.y, second.y)
            if overlap_w > 0.1 and (
                overlap_h > 0.1 or _lift_intersects(first_item, first, second)
                or _lift_intersects(second_item, second, first)
            ):
                diagnostics.append(GeometryDiagnostic(
                    "CONTAINER", second_item.id, "WARNING", "SAME_LAYER_COLLISION",
                    "Measured container geometry collides with another container in this layer.",
                ))
    return projected, diagnostics


def _known(values: Iterable[int | None]) -> list[float]:
    return [float(value) for value in values if value is not None and value > 0]


def catalogue_dimension_defaults(
    books: Iterable[BookMeasurement],
) -> CatalogueDimensionDefaults:
    items = list(books)
    heights = _known(item.height_mm for item in items)
    widths = _known(item.width_mm for item in items)
    thicknesses = _known(item.thickness_mm for item in items)
    ratios = [
        float(item.thickness_mm) / item.page_count
        for item in items
        if item.thickness_mm is not None
        and item.thickness_mm > 0
        and item.page_count is not None
        and item.page_count > 0
    ]
    return CatalogueDimensionDefaults(
        height_mm=median(heights) if heights else 220.0,
        width_mm=median(widths) if widths else 150.0,
        thickness_mm=median(thicknesses) if thicknesses else 20.0,
        thickness_per_page=median(ratios) if ratios else None,
    )


def resolve_book_measurement(
    book: BookMeasurement, defaults: CatalogueDimensionDefaults
) -> ResolvedBookMeasurement:
    height = (
        AxisValue(float(book.height_mm), "MEASURED")
        if book.height_mm is not None and book.height_mm > 0
        else AxisValue(defaults.height_mm, "CATALOGUE_MEDIAN")
    )
    width = (
        AxisValue(float(book.width_mm), "MEASURED")
        if book.width_mm is not None and book.width_mm > 0
        else AxisValue(defaults.width_mm, "CATALOGUE_MEDIAN")
    )
    if book.thickness_mm is not None and book.thickness_mm > 0:
        thickness = AxisValue(float(book.thickness_mm), "MEASURED")
    elif (
        book.page_count is not None
        and book.page_count > 0
        and defaults.thickness_per_page is not None
    ):
        thickness = AxisValue(
            book.page_count * defaults.thickness_per_page, "PAGE_RATIO"
        )
    else:
        thickness = AxisValue(defaults.thickness_mm, "CATALOGUE_MEDIAN")
    return ResolvedBookMeasurement(
        id=book.id, height=height, width=width, thickness=thickness
    )


def occupied_size(
    container_type: Literal["ROW", "PILE"],
    books: Iterable[ResolvedBookMeasurement],
) -> OccupiedSize:
    items = list(books)
    if not items:
        return OccupiedSize(0.0, 0.0)
    total_thickness = sum(item.thickness.mm for item in items)
    longest_spine = max(item.height.mm for item in items)
    if container_type == "ROW":
        return OccupiedSize(total_thickness, longest_spine)
    return OccupiedSize(longest_spine, total_thickness)


def occupied_percentages(
    occupied: OccupiedSize,
    *,
    shelf_width_mm: int | None,
    shelf_height_mm: int | None,
) -> tuple[float | None, float | None]:
    """Return truthful shelf percentages where a physical scale is known."""

    width = (
        occupied.width_mm / shelf_width_mm * 100
        if shelf_width_mm is not None and shelf_width_mm > 0
        else None
    )
    height = (
        occupied.height_mm / shelf_height_mm * 100
        if shelf_height_mm is not None and shelf_height_mm > 0
        else None
    )
    return width, height


def measurement_diagnostics(
    book: BookMeasurement,
    resolved: ResolvedBookMeasurement,
    *,
    occupied_axis_mm: float | None = None,
) -> list[GeometryDiagnostic]:
    diagnostics: list[GeometryDiagnostic] = []
    measured = [book.height_mm, book.width_mm, book.thickness_mm]
    if any(value is not None and value > 2000 for value in measured):
        diagnostics.append(
            GeometryDiagnostic(
                "BOOK",
                book.id,
                "WARNING",
                "OVERSIZED_MEASUREMENT",
                "One or more recorded book dimensions exceed 2000 mm.",
            )
        )
    if occupied_axis_mm and resolved.thickness.mm > occupied_axis_mm * 0.5:
        diagnostics.append(
            GeometryDiagnostic(
                "BOOK",
                book.id,
                "WARNING",
                "LARGE_RELATIVE_THICKNESS",
                "This book occupies more than half of its container's stacking axis.",
            )
        )
    return diagnostics
