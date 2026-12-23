from dataclasses import replace
from uuid import uuid4

import pytest

from bookpile_server.services.physical_geometry import (
    BookMeasurement,
    ContainerProjectionInput,
    catalogue_dimension_defaults,
    measurement_diagnostics,
    occupied_percentages,
    occupied_size,
    project_containers,
    resolve_book_measurement,
)


def test_resolves_each_axis_independently_with_page_ratio_before_median() -> None:
    measured = BookMeasurement(
        uuid4(), page_count=200, height_mm=240, width_mm=160, thickness_mm=20
    )
    partial = BookMeasurement(uuid4(), page_count=300, height_mm=230)
    defaults = catalogue_dimension_defaults([measured, partial])

    resolved = resolve_book_measurement(partial, defaults)

    assert resolved.height.mm == 230
    assert resolved.height.source == "MEASURED"
    assert resolved.width.mm == 160
    assert resolved.width.source == "CATALOGUE_MEDIAN"
    assert resolved.thickness.mm == pytest.approx(30)
    assert resolved.thickness.source == "PAGE_RATIO"


def test_final_defaults_are_stable_when_catalogue_has_no_measurements() -> None:
    book = BookMeasurement(uuid4())
    resolved = resolve_book_measurement(book, catalogue_dimension_defaults([book]))

    assert (resolved.thickness.mm, resolved.height.mm, resolved.width.mm) == (
        20,
        220,
        150,
    )


def test_row_and_pile_use_the_approved_physical_axes() -> None:
    books = [
        BookMeasurement(uuid4(), 100, 200, 140, 10),
        BookMeasurement(uuid4(), 200, 240, 160, 20),
    ]
    defaults = catalogue_dimension_defaults(books)
    resolved = [resolve_book_measurement(book, defaults) for book in books]

    row_size = occupied_size("ROW", resolved)
    pile_size = occupied_size("PILE", resolved)
    assert (row_size.width_mm, row_size.height_mm) == (30, 240)
    assert (pile_size.width_mm, pile_size.height_mm) == (240, 30)
    assert occupied_percentages(
        occupied_size("ROW", resolved),
        shelf_width_mm=600,
        shelf_height_mm=300,
    ) == (5, 80)


def test_suspicious_measurements_create_derived_warnings_not_stored_state() -> None:
    book = BookMeasurement(uuid4(), 100, 2100, 150, 60)
    resolved = resolve_book_measurement(book, catalogue_dimension_defaults([book]))

    diagnostics = measurement_diagnostics(
        book, resolved, occupied_axis_mm=100
    )

    assert {item.code for item in diagnostics} == {
        "OVERSIZED_MEASUREMENT",
        "LARGE_RELATIVE_THICKNESS",
    }


def _edge_pair(contact=8, *, upper=410, row_height=240):
    shelf = uuid4()
    books = [
        BookMeasurement(uuid4(), height_mm=200, thickness_mm=30),
        BookMeasurement(uuid4(), height_mm=row_height, thickness_mm=30),
        BookMeasurement(uuid4(), height_mm=upper, thickness_mm=15),
        BookMeasurement(uuid4(), height_mm=440 + contact, thickness_mm=20),
    ]
    defaults = catalogue_dimension_defaults(books)
    resolved = tuple(resolve_book_measurement(book, defaults) for book in books)
    row = ContainerProjectionInput(
        uuid4(), shelf, "ROW", "FOREGROUND", 0, 0, 12, 100,
        "LEFT", None, "RIGHT", 500, 300, resolved[:2],
    )
    pile = replace(row, id=uuid4(), kind="PILE", x=12, width=88, books=resolved[2:])
    return row, pile


@pytest.mark.parametrize("contact", [8, 9, 20, 30, 38])
def test_spines_lift_independently_only_after_accordion(contact):
    row, pile = _edge_pair(contact, upper=390)
    projected, warnings = project_containers([pile, row])
    expected = {row.books[-1].id: 20}
    if contact == 38:
        expected[row.books[0].id] = 20
    assert projected[row.id].elevations_mm == expected
    assert not warnings


def test_accordion_preserves_explicit_support_chain():
    row, pile = _edge_pair(0)
    row = replace(row, x=3, shelf_width_mm=100)
    top = replace(pile.books[0], height=replace(pile.books[0].height, mm=10))
    pile = replace(pile, x=10, width=10, books=(top,), shelf_width_mm=100)
    fixed = replace(row, id=uuid4(), x=21, width=28, height=60, y=40, derive_size_from_books=False)
    child = replace(pile, id=uuid4(), x=21, width=4, height=15, derive_size_from_books=False,
                    support_container_id=fixed.id)
    projected, _ = project_containers([row, pile, fixed, child])
    assert projected[pile.id].x + projected[pile.id].width <= 21
    assert projected[fixed.id].x == projected[child.id].x == 21
    assert projected[child.id].y + projected[child.id].height == projected[fixed.id].y


def test_free_space_on_both_sides_precedes_support():
    row, pile = _edge_pair(0)
    # Neither outer gap alone absorbs the 10 mm overlap.
    projected, warnings = project_containers([replace(row, x=1), replace(pile, x=11)])
    assert projected[row.id].x == pytest.approx(0)
    assert projected[pile.id].x == pytest.approx(12)
    assert not projected[row.id].elevations_mm
    assert not warnings


@pytest.mark.parametrize("contact,upper", [(7, 410), (16, 444)])
def test_insufficient_contact_on_highest_surface_keeps_collision(contact, upper):
    row, pile = _edge_pair(contact, upper=upper)
    projected, warnings = project_containers([row, pile])
    assert not projected[row.id].elevations_mm
    assert [w.code for w in warnings] == ["SAME_LAYER_COLLISION"]


def test_elevated_spine_reports_ceiling_overflow_and_drops_after_removal():
    row, pile = _edge_pair(row_height=290)
    projected, warnings = project_containers([row, pile])
    assert projected[row.id].elevations_mm == {row.books[-1].id: 20}
    assert [w.code for w in warnings] == ["OUTSIDE_SHELF"]
    projected, warnings = project_containers([row, replace(pile, books=pile.books[:1])])
    assert not projected[row.id].elevations_mm
    assert not warnings


def test_raised_spine_still_collides_with_a_third_container_above():
    row, pile = _edge_pair()
    row = replace(row, layer="BACKGROUND")
    pile = replace(pile, layer="BACKGROUND")
    above = replace(row, id=uuid4(), x=7, y=0, width=3, height=18,
                    books=(), derive_size_from_books=False)
    projected, warnings = project_containers([row, pile, above])
    assert projected[row.id].elevations_mm == {row.books[-1].id: 20}
    assert [w.code for w in warnings] == ["SAME_LAYER_COLLISION"]


def test_one_missing_spine_height_uses_catalogue_median():
    row, pile = _edge_pair()
    book = BookMeasurement(row.books[-1].id, thickness_mm=30)
    defaults = catalogue_dimension_defaults([book, BookMeasurement(uuid4(), height_mm=290)])
    partial = resolve_book_measurement(book, defaults)
    row = replace(row, books=(row.books[0], partial))
    projected, warnings = project_containers([row, pile])
    assert projected[row.id].elevations_mm == {book.id: 20}
    assert [w.code for w in warnings] == ["OUTSIDE_SHELF"]


def test_left_aligned_pile_supports_first_spine_on_right():
    row, pile = _edge_pair()
    row = replace(row, x=88)
    pile = replace(pile, x=0, pile_alignment="LEFT")
    projected, warnings = project_containers([row, pile])
    assert projected[row.id].elevations_mm == {row.books[0].id: 20}
    assert not warnings


def test_no_implicit_support_for_unmeasured_envelopes_other_layers_or_same_kind():
    row, pile = _edge_pair()
    for other in (replace(pile, derive_size_from_books=False, x=10, width=90),
                  replace(pile, layer="BACKGROUND"),
                  replace(pile, shelf_id=uuid4()),
                  replace(pile, kind="ROW")):
        projected, _ = project_containers([row, other])
        assert all(not rect.elevations_mm for rect in projected.values())



def test_physical_projection_preserves_anchor_and_places_supported_pile() -> None:
    row_id, pile_id, shelf_id = uuid4(), uuid4(), uuid4()
    books = [BookMeasurement(uuid4(), 200, 240, 160, 20)]
    resolved = tuple(resolve_book_measurement(item, catalogue_dimension_defaults(books)) for item in books)
    projected, diagnostics = project_containers([
        ContainerProjectionInput(row_id, shelf_id, "ROW", "BACKGROUND", 20, 40, 50, 60, "RIGHT", None, "RIGHT", 500, 300, resolved),
        ContainerProjectionInput(pile_id, shelf_id, "PILE", "BACKGROUND", 50, 0, 20, 20, "LEFT", row_id, "RIGHT", 500, 300, resolved),
    ])

    assert projected[row_id].x + projected[row_id].width == pytest.approx(70)
    assert projected[row_id].width == pytest.approx(4)
    assert projected[row_id].height == pytest.approx(80)
    assert projected[pile_id].y + projected[pile_id].height == pytest.approx(projected[row_id].y)
    assert diagnostics == []


def test_supported_piles_keep_distinct_horizontal_anchor_positions() -> None:
    row_id, left_id, right_id, shelf_id = uuid4(), uuid4(), uuid4(), uuid4()
    projected, diagnostics = project_containers([
        ContainerProjectionInput(
            row_id, shelf_id, "ROW", "BACKGROUND",
            0, 40, 100, 60, "LEFT", None, "RIGHT", 500, 300, (), False,
        ),
        ContainerProjectionInput(
            left_id, shelf_id, "PILE", "BACKGROUND",
            10, 20, 20, 20, "LEFT", row_id, "RIGHT", 500, 300, (), False,
        ),
        ContainerProjectionInput(
            right_id, shelf_id, "PILE", "BACKGROUND",
            60, 20, 20, 20, "LEFT", row_id, "RIGHT", 500, 300, (), False,
        ),
    ])

    assert projected[left_id].x == 10
    assert projected[right_id].x == 60
    assert projected[left_id].y + projected[left_id].height == projected[row_id].y
    assert projected[right_id].y + projected[right_id].height == projected[row_id].y
    assert diagnostics == []


def test_physical_projection_warns_when_truthful_size_cannot_fit() -> None:
    container_id, shelf_id = uuid4(), uuid4()
    book = BookMeasurement(uuid4(), 100, 400, 200, 600)
    resolved = (resolve_book_measurement(book, catalogue_dimension_defaults([book])),)
    projected, diagnostics = project_containers([
        ContainerProjectionInput(container_id, shelf_id, "ROW", "BACKGROUND", 0, 0, 100, 100, "LEFT", None, "RIGHT", 500, 300, resolved),
    ])

    assert projected[container_id].width == pytest.approx(120)
    assert {item.code for item in diagnostics} == {"OUTSIDE_SHELF"}


def test_unmeasured_books_preserve_the_container_visual_envelope() -> None:
    container_id, shelf_id = uuid4(), uuid4()
    book = BookMeasurement(uuid4(), page_count=300)
    resolved = (resolve_book_measurement(book, catalogue_dimension_defaults([book])),)

    projected, diagnostics = project_containers([
        ContainerProjectionInput(
            container_id, shelf_id, "ROW", "BACKGROUND",
            0, 20, 100, 55, "LEFT", None, "RIGHT", 500, 300, resolved, False,
        ),
    ])

    assert projected[container_id].width == 100
    assert projected[container_id].height == 55
    assert diagnostics == []


def test_physical_projection_warns_when_alignment_places_a_pile_outside() -> None:
    container_id, shelf_id = uuid4(), uuid4()
    book = BookMeasurement(uuid4(), 100, 240, 160, 20)
    resolved = (resolve_book_measurement(book, catalogue_dimension_defaults([book])),)
    projected, diagnostics = project_containers([
        ContainerProjectionInput(
            container_id, shelf_id, "PILE", "FOREGROUND",
            -24, 0, 48, 20, "LEFT", None, "CENTER", 500, 300, resolved,
        ),
    ])

    assert projected[container_id].x < 0
    assert {item.code for item in diagnostics} == {"OUTSIDE_SHELF"}
