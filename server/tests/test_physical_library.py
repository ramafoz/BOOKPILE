from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from bookpile_server.config import get_settings
from bookpile_server.models import (
    Book,
    Library,
    LibraryAuditEvent,
    LibraryMembership,
    Loan,
    User,
    UserSession,
)
from bookpile_server.security.passwords import hash_password
from bookpile_server.services.auth import hash_session_secret


CSRF = "physical-library-csrf"


def add_user(session: Session, username: str) -> User:
    user = User(
        email=f"{username}@example.test",
        username=username,
        password_hash=hash_password("valid physical library password"),
        state="active",
        email_verified_at=datetime.now(UTC),
    )
    session.add(user)
    session.commit()
    return user


def add_library(
    session: Session,
    owner: User,
    viewer: User | None = None,
    *,
    viewer_scope: str = "CATALOG_AND_MAP",
) -> Library:
    library = Library(name=f"Library {uuid4().hex[:6]}", slug=uuid4().hex)
    session.add(library)
    session.flush()
    session.add(
        LibraryMembership(library_id=library.id, user_id=owner.id, role="OWNER")
    )
    if viewer:
        session.add(
            LibraryMembership(
                library_id=library.id,
                user_id=viewer.id,
                role="VIEWER",
                viewer_scope=viewer_scope,
            )
        )
    session.commit()
    return library


def authenticate(client: TestClient, session: Session, user: User) -> None:
    token = f"physical-{uuid4().hex}"
    now = datetime.now(UTC)
    session.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_session_secret(token),
            csrf_token_hash=hash_session_secret(CSRF),
            last_seen_at=now,
            expires_at=now + timedelta(days=1),
            absolute_expires_at=now + timedelta(days=7),
        )
    )
    session.commit()
    settings = get_settings()
    client.cookies.set(settings.session_cookie_name, token)
    client.cookies.set(settings.csrf_cookie_name, CSRF)


def csrf() -> dict[str, str]:
    return {"X-CSRF-Token": CSRF}


def base(library: Library) -> str:
    return f"/api/v1/libraries/{library.id}/physical-library"


def create_bookcase(client: TestClient, library: Library, name: str = "Office"):
    response = client.post(
        f"{base(library)}/bookcases",
        json={
            "name": name,
            "description": "North wall",
            "height_mm": 2000,
            "width_mm": 900,
            "depth_mm": 250,
        },
        headers=csrf(),
    )
    assert response.status_code == 201, response.text
    return response.json()["bookcases"][-1]


def create_shelf(
    client: TestClient, library: Library, bookcase_id: str, number: int
):
    response = client.post(
        f"{base(library)}/shelves",
        json={
            "bookcase_id": bookcase_id,
            "shelf_number": number,
            "usable_height_mm": 300,
            "usable_width_mm": 850,
            "usable_depth_mm": 220,
        },
        headers=csrf(),
    )
    assert response.status_code == 201, response.text
    return next(
        shelf
        for bookcase in response.json()["bookcases"]
        if bookcase["id"] == bookcase_id
        for shelf in bookcase["shelves"]
        if shelf["shelf_number"] == number
    )


def create_container(
    client: TestClient,
    library: Library,
    shelf_id: str,
    number: int,
    *,
    kind: str = "ROW",
    layer: str = "BACKGROUND",
):
    response = client.post(
        f"{base(library)}/containers",
        json={
            "shelf_id": shelf_id,
            "container_type": kind,
            "layer": layer,
            "container_number": number,
        },
        headers=csrf(),
    )
    assert response.status_code == 201, response.text
    return next(
        container
        for bookcase in response.json()["bookcases"]
        for shelf in bookcase["shelves"]
        if shelf["id"] == shelf_id
        for container in shelf["containers"]
        if container["container_type"] == kind
        and container["layer"] == layer
        and container["container_number"] == number
    )


def test_create_with_placement_is_atomic(
    client: TestClient, session: Session
) -> None:
    owner = add_user(session, "atomic_placement_owner")
    library = add_library(session, owner)
    authenticate(client, session, owner)
    bookcase = create_bookcase(client, library, "Atomic room")
    shelf = create_shelf(client, library, bookcase["id"], 1)
    container = create_container(client, library, shelf["id"], 1)
    payload = {
        "book": {"title": "Atomic book", "author": "Careful Writer"},
        "placement": {"container_id": container["id"], "position": 1},
    }

    created = client.post(
        f"/api/v1/libraries/{library.id}/catalogue/with-placement",
        json=payload,
        headers=csrf(),
    )

    assert created.status_code == 201, created.text
    book = session.get(Book, UUID(created.json()["id"]))
    assert book is not None
    assert str(book.container_id) == container["id"]
    assert book.position == 1

    invalid = client.post(
        f"/api/v1/libraries/{library.id}/catalogue/with-placement",
        json={
            "book": {"title": "Must roll back", "author": "Careful Writer"},
            "placement": {"container_id": str(uuid4()), "position": 1},
        },
        headers=csrf(),
    )
    assert invalid.status_code == 422
    session.expire_all()
    assert session.scalar(
        select(Book).where(
            Book.library_id == library.id,
            Book.title == "Must roll back",
        )
    ) is None

    invalid_update = client.put(
        f"/api/v1/libraries/{library.id}/catalogue/{created.json()['id']}/with-placement",
        json={
            "book": {"title": "Changed but invalid", "author": "Careful Writer"},
            "placement": {"container_id": str(uuid4()), "position": 1},
        },
        headers=csrf(),
    )
    assert invalid_update.status_code == 422
    session.expire_all()
    unchanged = session.get(Book, UUID(created.json()["id"]))
    assert unchanged is not None
    assert unchanged.title == "Atomic book"
    assert str(unchanged.container_id) == container["id"]
    assert unchanged.position == 1


def test_create_with_placement_and_loan_is_atomic(
    client: TestClient, session: Session
) -> None:
    owner = add_user(session, "atomic_loan_owner")
    library = add_library(session, owner)
    authenticate(client, session, owner)
    bookcase = create_bookcase(client, library, "Loan room")
    shelf = create_shelf(client, library, bookcase["id"], 1)
    container = create_container(client, library, shelf["id"], 1)
    endpoint = f"/api/v1/libraries/{library.id}/catalogue/with-placement-and-loan"
    payload = {
        "book": {"title": "Loaned on arrival", "author": "Careful Writer"},
        "placement": {"container_id": container["id"], "position": 1},
        "loan": {"loaned_to": "A trusted friend", "loaned_date": "2026-09-01"},
    }
    created = client.post(endpoint, json=payload, headers=csrf())
    assert created.status_code == 201, created.text
    book = session.get(Book, UUID(created.json()["id"]))
    assert book is not None and str(book.container_id) == container["id"]
    assert session.scalar(select(Loan).where(Loan.book_id == book.id)) is not None

    invalid = client.post(
        endpoint,
        json={**payload, "book": {"title": "Rolled back loan", "author": "Writer"}, "loan": {"loaned_to": "   "}},
        headers=csrf(),
    )
    assert invalid.status_code == 422
    session.expire_all()
    assert session.scalar(select(Book).where(Book.title == "Rolled back loan")) is None


def test_owner_builds_and_renumbers_hierarchy_atomically(
    client: TestClient, session: Session
) -> None:
    owner = add_user(session, "physical_owner")
    library = add_library(session, owner)
    authenticate(client, session, owner)

    bookcase = create_bookcase(client, library)
    first_shelf = create_shelf(client, library, bookcase["id"], 1)
    second_shelf = create_shelf(client, library, bookcase["id"], 2)

    swapped = client.put(
        f"{base(library)}/shelves/{second_shelf['id']}",
        json={
            "shelf_number": 1,
            "usable_height_mm": 310,
            "usable_width_mm": 860,
            "usable_depth_mm": 230,
        },
        headers=csrf(),
    )
    assert swapped.status_code == 200, swapped.text
    shelves = swapped.json()["bookcases"][0]["shelves"]
    assert [(item["id"], item["shelf_number"]) for item in shelves] == [
        (second_shelf["id"], 1),
        (first_shelf["id"], 2),
    ]

    row_one = create_container(client, library, second_shelf["id"], 1)
    row_two = create_container(client, library, second_shelf["id"], 2)
    pile_one = create_container(
        client, library, second_shelf["id"], 1, kind="PILE"
    )
    assert pile_one["container_number"] == row_one["container_number"]

    swapped_rows = client.put(
        f"{base(library)}/containers/{row_two['id']}",
        json={"container_number": 1},
        headers=csrf(),
    )
    assert swapped_rows.status_code == 200, swapped_rows.text
    containers = swapped_rows.json()["bookcases"][0]["shelves"][0]["containers"]
    rows = [item for item in containers if item["container_type"] == "ROW"]
    assert [(item["id"], item["container_number"]) for item in rows] == [
        (row_two["id"], 1),
        (row_one["id"], 2),
    ]

    duplicate = client.post(
        f"{base(library)}/containers",
        json={
            "shelf_id": second_shelf["id"],
            "container_type": "ROW",
            "layer": "BACKGROUND",
            "container_number": 1,
        },
        headers=csrf(),
    )
    assert duplicate.status_code == 409

    events = list(
        session.scalars(
            select(LibraryAuditEvent)
            .where(LibraryAuditEvent.library_id == library.id)
            .order_by(LibraryAuditEvent.occurred_at)
        )
    )
    assert {event.event_type for event in events} >= {
        "bookcase_created",
        "shelf_created",
        "shelf_updated",
        "container_created",
        "container_updated",
    }


def test_physical_dimension_validation_returns_422_and_rolls_back(
    client: TestClient, session: Session
) -> None:
    owner = add_user(session, "physical_validation_owner")
    library = add_library(session, owner)
    authenticate(client, session, owner)
    bookcase = create_bookcase(client, library, "Measured cabinet")
    shelf = create_shelf(client, library, bookcase["id"], 1)

    layout = client.get(base(library)).json()["layout"]
    layout["geometry_mode"] = "PHYSICAL"
    enabled = client.put(f"{base(library)}/layout", json=layout, headers=csrf())
    assert enabled.status_code == 200, enabled.text

    invalid_shelf = client.put(
        f"{base(library)}/shelves/{shelf['id']}",
        json={
            "shelf_number": 1,
            "usable_height_mm": 5000,
            "usable_width_mm": 850,
            "usable_depth_mm": 220,
        },
        headers=csrf(),
    )
    assert invalid_shelf.status_code == 422, invalid_shelf.text
    assert "do not fit inside the furniture" in invalid_shelf.json()["detail"]

    invalid_bookcase = client.put(
        f"{base(library)}/bookcases/{bookcase['id']}",
        json={
            "name": "Measured cabinet",
            "description": "North wall",
            "height_mm": 200,
            "width_mm": 900,
            "depth_mm": 250,
        },
        headers=csrf(),
    )
    assert invalid_bookcase.status_code == 422, invalid_bookcase.text
    assert "do not fit inside the furniture" in invalid_bookcase.json()["detail"]

    invalid_create = client.post(
        f"{base(library)}/shelves",
        json={
            "bookcase_id": bookcase["id"],
            "shelf_number": 2,
            "usable_height_mm": 5000,
            "usable_width_mm": 850,
            "usable_depth_mm": 220,
        },
        headers=csrf(),
    )
    assert invalid_create.status_code == 422, invalid_create.text
    assert "do not fit inside the furniture" in invalid_create.json()["detail"]

    current = client.get(base(library))
    assert current.status_code == 200, current.text
    current_bookcase = next(
        item for item in current.json()["bookcases"] if item["id"] == bookcase["id"]
    )
    assert current_bookcase["height_mm"] == 2000
    assert len(current_bookcase["shelves"]) == 1
    assert current_bookcase["shelves"][0]["id"] == shelf["id"]
    assert current_bookcase["shelves"][0]["usable_height_mm"] == 300

    session.expire_all()
    mutation_events = list(
        session.scalars(
            select(LibraryAuditEvent).where(
                LibraryAuditEvent.library_id == library.id,
                LibraryAuditEvent.event_type.in_(("bookcase_updated", "shelf_updated")),
            )
        )
    )
    assert mutation_events == []
    shelf_creations = list(
        session.scalars(
            select(LibraryAuditEvent).where(
                LibraryAuditEvent.library_id == library.id,
                LibraryAuditEvent.event_type == "shelf_created",
            )
        )
    )
    assert len(shelf_creations) == 1


def test_catalogue_map_filters_are_exact_scoped_and_paginated(client: TestClient, session: Session):
    owner = add_user(session, "map_link_owner")
    viewer = add_user(session, "map_link_viewer")
    library = add_library(session, owner, viewer)
    other = add_library(session, owner)
    authenticate(client, session, owner)
    cabinet = create_bookcase(client, library)
    shelf = create_shelf(client, library, cabinet["id"], 1)
    pile = create_container(client, library, shelf["id"], 1, kind="PILE")
    other_case = create_bookcase(client, other)
    other_shelf = create_shelf(client, other, other_case["id"], 1)
    row = create_container(client, other, other_shelf["id"], 1)
    copies = [
        Book(library_id=library.id, title="Ocean", author="Writer",
             container_id=UUID(pile["id"]), position=position)
        for position in (2, 1)
    ]
    foreign = Book(library_id=other.id, title="Ocean", author="Writer",
                   container_id=UUID(row["id"]), position=1)
    session.add_all([*copies, foreign, Book(library_id=library.id, title="Ocean", author="Writer")])
    session.commit()
    url = f"/api/v1/libraries/{library.id}/catalogue"
    for actor in (owner, viewer):
        authenticate(client, session, actor)
        exact = client.get(url, params={"book_id": str(copies[0].id)}).json()
        assert exact["total"] == 1 and exact["books"][0]["id"] == str(copies[0].id)
        params = {"container_id": pile["id"], "sort_by": "physical", "limit": 1, "search": "Ocean"}
        for offset, book in enumerate(reversed(copies)):
            page = client.get(url, params={**params, "offset": offset}).json()
            assert page["total"] == 2 and page["books"][0]["id"] == str(book.id)
        assert client.get(url, params={**params, "search": "Missing"}).json()["total"] == 0
        for scope in ({"book_id": str(foreign.id)}, {"container_id": row["id"]}):
            assert client.get(url, params=scope).json()["total"] == 0
    membership = session.scalar(select(LibraryMembership).where(
        LibraryMembership.library_id == library.id, LibraryMembership.user_id == viewer.id,
    ))
    membership.viewer_scope = "CATALOG_ONLY"
    session.commit()
    assert client.get(url).status_code == 200
    for scope in ({"book_id": str(copies[0].id)}, {"container_id": pile["id"]}):
        assert client.get(url, params=scope).status_code == 404



def test_map_scope_is_enforced_and_viewers_cannot_write(
    client: TestClient, session: Session
) -> None:
    owner = add_user(session, "scope_owner")
    viewer = add_user(session, "scope_viewer")
    outsider = add_user(session, "scope_outsider")
    library = add_library(session, owner, viewer)
    authenticate(client, session, owner)
    create_bookcase(client, library, "Shared map")

    authenticate(client, session, viewer)
    visible = client.get(base(library))
    assert visible.status_code == 200
    assert visible.json()["role"] == "VIEWER"
    assert visible.json()["can_edit"] is False
    denied_write = client.post(
        f"{base(library)}/bookcases",
        json={"name": "Viewer furniture"},
        headers=csrf(),
    )
    assert denied_write.status_code == 404

    membership = session.scalar(
        select(LibraryMembership).where(
            LibraryMembership.library_id == library.id,
            LibraryMembership.user_id == viewer.id,
        )
    )
    assert membership is not None
    membership.viewer_scope = "CATALOG_ONLY"
    session.commit()
    assert client.get(base(library)).status_code == 404

    authenticate(client, session, outsider)
    assert client.get(base(library)).status_code == 404


def test_cross_library_parents_and_nonempty_deletions_are_rejected(
    client: TestClient, session: Session
) -> None:
    owner = add_user(session, "guard_owner")
    first_library = add_library(session, owner)
    second_library = add_library(session, owner)
    authenticate(client, session, owner)

    first_bookcase = create_bookcase(client, first_library, "First room")
    other_bookcase = create_bookcase(client, second_library, "Second room")
    cross_library = client.post(
        f"{base(first_library)}/shelves",
        json={"bookcase_id": other_bookcase["id"], "shelf_number": 1},
        headers=csrf(),
    )
    assert cross_library.status_code == 404

    shelf = create_shelf(client, first_library, first_bookcase["id"], 1)
    container = create_container(client, first_library, shelf["id"], 1)
    book = Book(
        library_id=first_library.id,
        title="Placed book",
        author="Author",
        container_id=UUID(container["id"]),
        position=1,
    )
    session.add(book)
    session.commit()

    confirmed = {"confirmed": True}
    assert client.request(
        "DELETE",
        f"{base(first_library)}/containers/{container['id']}",
        json=confirmed,
        headers=csrf(),
    ).status_code == 409
    assert client.request(
        "DELETE",
        f"{base(first_library)}/shelves/{shelf['id']}",
        json=confirmed,
        headers=csrf(),
    ).status_code == 409
    assert client.request(
        "DELETE",
        f"{base(first_library)}/bookcases/{first_bookcase['id']}",
        json=confirmed,
        headers=csrf(),
    ).status_code == 409

    book.container_id = None
    book.position = None
    session.commit()
    assert client.request(
        "DELETE",
        f"{base(first_library)}/containers/{container['id']}",
        json=confirmed,
        headers=csrf(),
    ).status_code == 204
    assert client.request(
        "DELETE",
        f"{base(first_library)}/shelves/{shelf['id']}",
        json=confirmed,
        headers=csrf(),
    ).status_code == 204
    assert client.request(
        "DELETE",
        f"{base(first_library)}/bookcases/{first_bookcase['id']}",
        json=confirmed,
        headers=csrf(),
    ).status_code == 204


def test_book_placement_squeezes_destination_and_compacts_source(
    client: TestClient, session: Session
) -> None:
    owner = add_user(session, "placement_owner")
    library = add_library(session, owner)
    authenticate(client, session, owner)
    bookcase = create_bookcase(client, library, "Placement room")
    shelf = create_shelf(client, library, bookcase["id"], 1)
    first = create_container(client, library, shelf["id"], 1)
    second = create_container(client, library, shelf["id"], 2)
    books = [
        Book(library_id=library.id, title=f"Book {number}", author="Author")
        for number in range(1, 5)
    ]
    session.add_all(books)
    session.commit()

    def place(book: Book, container_id: str | None, position: int | None):
        return client.put(
            f"{base(library)}/books/{book.id}/placement",
            json={"container_id": container_id, "position": position},
            headers=csrf(),
        )

    assert place(books[0], first["id"], 1).status_code == 200
    assert place(books[1], first["id"], 2).status_code == 200
    inserted = place(books[2], first["id"], 1)
    assert inserted.status_code == 200, inserted.text
    response_books = {item["id"]: item for item in inserted.json()["books"]}
    assert [response_books[str(book.id)]["position"] for book in books[:3]] == [2, 3, 1]

    moved = place(books[2], second["id"], 1)
    assert moved.status_code == 200, moved.text
    response_books = {item["id"]: item for item in moved.json()["books"]}
    assert [response_books[str(book.id)]["position"] for book in books[:3]] == [1, 2, 1]

    removed = place(books[0], None, None)
    assert removed.status_code == 200, removed.text
    response_books = {item["id"]: item for item in removed.json()["books"]}
    assert response_books[str(books[0].id)]["container_id"] is None
    assert response_books[str(books[1].id)]["position"] == 1

    gap = place(books[3], first["id"], 3)
    assert gap.status_code == 422
    assert "cannot contain gaps" in gap.json()["detail"]

    other_library = add_library(session, owner)
    other_bookcase = create_bookcase(client, other_library, "Other room")
    other_shelf = create_shelf(client, other_library, other_bookcase["id"], 1)
    other_container = create_container(client, other_library, other_shelf["id"], 1)
    assert place(books[3], other_container["id"], 1).status_code == 404

    nonempty_delete = client.request(
        "DELETE",
        f"{base(library)}/containers/{second['id']}",
        json={"confirmed": True},
        headers=csrf(),
    )
    assert nonempty_delete.status_code == 409

    events = list(
        session.scalars(
            select(LibraryAuditEvent).where(
                LibraryAuditEvent.library_id == library.id,
                LibraryAuditEvent.event_type == "book_placement_updated",
            )
        )
    )
    assert len(events) == 5


def test_rearrangement_preview_is_read_only_and_apply_checks_revision(
    client: TestClient, session: Session
) -> None:
    owner = add_user(session, "rearrangement_owner")
    library = add_library(session, owner)
    authenticate(client, session, owner)
    bookcase = create_bookcase(client, library, "Rearrangement room")
    shelf = create_shelf(client, library, bookcase["id"], 1)
    row = create_container(client, library, shelf["id"], 1)
    books = [
        Book(
            library_id=library.id,
            title=f"Move {number}",
            author="Author",
            container_id=UUID(row["id"]),
            position=number,
        )
        for number in range(1, 4)
    ]
    session.add_all(books)
    session.commit()
    request = {
        "book_id": str(books[0].id),
        "old_position_mode": "COLLAPSE",
        "release_shelf_space": False,
        "steps": [{
            "container_id": row["id"],
            "position": 3,
            "new_position_mode": "SQUEEZE",
        }],
        "completed_operations": [],
    }

    preview = client.post(
        f"{base(library)}/rearrangements/preview", json=request
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["valid_to_apply"] is True
    session.expire_all()
    assert [session.get(Book, item.id).position for item in books] == [1, 2, 3]

    stale = client.post(
        f"{base(library)}/rearrangements/apply",
        json={**request, "revision": "0" * 64},
        headers=csrf(),
    )
    assert stale.status_code == 409

    applied = client.post(
        f"{base(library)}/rearrangements/apply",
        json={**request, "revision": preview.json()["revision"]},
        headers=csrf(),
    )
    assert applied.status_code == 200, applied.text
    session.expire_all()
    assert [session.get(Book, item.id).position for item in books] == [3, 1, 2]
    event = session.scalar(
        select(LibraryAuditEvent).where(
            LibraryAuditEvent.library_id == library.id,
            LibraryAuditEvent.event_type == "books_rearranged",
        )
    )
    assert event is not None


def test_physical_response_uses_position_for_individual_support(client: TestClient, session: Session):
    owner = add_user(session, "step_owner")
    library = add_library(session, owner)
    authenticate(client, session, owner)
    cabinet = create_bookcase(client, library)
    shelf = create_shelf(client, library, cabinet["id"], 1)
    row = create_container(client, library, shelf["id"], 1)
    pile = create_container(client, library, shelf["id"], 1, kind="PILE")
    # Reverse alphabetical order within both containers. Width is estimated.
    for container, title, position, height, thickness in [
        (row, "Z", 1, 200, 300), (row, "A", 2, 220, 100),
        (pile, "Y", 1, 400, 12), (pile, "B", 2, 460, 22),
    ]:
        session.add(Book(library_id=library.id, title=title, author="Author",
                         container_id=UUID(container["id"]), position=position,
                         height_mm=height, thickness_mm=thickness))
    session.commit()
    initial = client.get(base(library)).json()
    assert all(book["elevation_mm"] == 0 for book in initial["books"])
    layout = initial["layout"]
    layout["geometry_mode"] = "PHYSICAL"
    for item in layout["containers"]:
        item.update(x=0 if item["container_id"] == row["id"] else 50,
                    width=50, y=50, height=50, pile_alignment="RIGHT", row_anchor="LEFT")
    response = client.put(f"{base(library)}/layout", json=layout, headers=csrf())
    assert response.status_code == 200, response.text
    for data in (response.json(), client.get(base(library)).json()):
        books = {book["title"]: book for book in data["books"]}
        assert books["A"]["container_id"] == row["id"]
        assert books["A"]["position"] == 2
        assert books["A"]["elevation_mm"] == 22
        assert books["Z"]["elevation_mm"] == 0
        assert not data["layout"]["diagnostics"]



def test_physical_rearrangement_projects_step_before_apply(client: TestClient, session: Session):
    owner = add_user(session, "step_preview")
    library = add_library(session, owner)
    authenticate(client, session, owner)
    cabinet = create_bookcase(client, library)
    shelf = create_shelf(client, library, cabinet["id"], 1)
    row = create_container(client, library, shelf["id"], 1)
    pile = create_container(client, library, shelf["id"], 1, kind="PILE")
    for container, title, position, height, thickness in [
        (row, "Existing", 1, 200, 300),
        (pile, "Moving", 1, 220, 100),
        (pile, "Upper", 2, 400, 12),
        (pile, "Base", 3, 460, 22),
    ]:
        session.add(Book(library_id=library.id, title=title, author="Author",
                         container_id=UUID(container["id"]), position=position,
                         height_mm=height, thickness_mm=thickness, page_count=300))
    session.commit()
    layout = client.get(base(library)).json()["layout"]
    layout["geometry_mode"] = "PHYSICAL"
    for item in layout["containers"]:
        item.update(x=0 if item["container_id"] == row["id"] else 50,
                    width=50, y=50, height=50, pile_alignment="RIGHT", row_anchor="LEFT")
    saved = client.put(f"{base(library)}/layout", json=layout, headers=csrf()).json()
    moving = next(book for book in saved["books"] if book["title"] == "Moving")
    request = {
        "book_id": moving["id"], "old_position_mode": "COLLAPSE",
        "release_shelf_space": False, "completed_operations": [],
        "steps": [{"container_id": row["id"], "position": 2, "new_position_mode": "SQUEEZE"}],
    }
    preview = client.post(f"{base(library)}/rearrangements/preview", json=request).json()
    assert preview["valid_to_apply"] and not preview["diagnostics"]
    assert preview["elevations_mm"] == {moving["id"]: 22}
    assert client.get(base(library)).json()["books"] == saved["books"]
    applied = client.post(f"{base(library)}/rearrangements/apply",
                          json={**request, "revision": preview["revision"]}, headers=csrf())
    assert applied.status_code == 200, applied.text
    final = client.get(base(library)).json()
    book = next(book for book in final["books"] if book["id"] == moving["id"])
    assert (book["container_id"], book["position"], book["elevation_mm"]) == (row["id"], 2, 22)
    assert final["layout"]["diagnostics"] == []
    request.update(book_id=book["id"], steps=[
        {"container_id": row["id"], "position": 1, "new_position_mode": "SQUEEZE"}
    ])
    reordered = client.post(f"{base(library)}/rearrangements/preview", json=request).json()
    existing = next(book for book in final["books"] if book["title"] == "Existing")
    assert reordered["elevations_mm"] == {existing["id"]: 22}
    # Changing a short spine need not change its container envelope.
    session.get(Book, UUID(book["id"])).height_mm = 219
    session.commit()
    stale = client.post(f"{base(library)}/rearrangements/apply",
                        json={**request, "revision": reordered["revision"]}, headers=csrf())
    assert stale.status_code == 409



def test_visual_layout_saves_explicit_anchor_support_and_rejects_stale_writes(
    client: TestClient, session: Session
) -> None:
    owner = add_user(session, "layout_owner")
    library = add_library(session, owner)
    authenticate(client, session, owner)
    bookcase = create_bookcase(client, library, "Visual room")
    shelf = create_shelf(client, library, bookcase["id"], 1)
    row = create_container(client, library, shelf["id"], 1)
    pile = create_container(client, library, shelf["id"], 1, kind="PILE")
    session.add(
        Book(
            library_id=library.id,
            title="Supporting book",
            author="Author",
            container_id=UUID(row["id"]),
            position=1,
        )
    )
    session.commit()

    initial = client.get(base(library))
    assert initial.status_code == 200, initial.text
    layout = initial.json()["layout"]
    assert len(layout["bookcases"]) == 1
    assert len(layout["shelves"]) == 1
    pile_layout = next(
        item for item in layout["containers"] if item["container_id"] == pile["id"]
    )
    assert pile_layout["support_kind"] == "SHELF"

    row_layout = next(
        item for item in layout["containers"] if item["container_id"] == row["id"]
    )
    # Background containers may be offset from the shelf bottom to create the
    # established visual depth effect.
    row_layout.update({"x": 0, "y": 60, "width": 100, "height": 30, "row_anchor": "RIGHT"})
    pile_layout.update(
        {
            "x": 15,
            "y": 10,
            "width": 20,
            "height": 20,
            "support_kind": "CONTAINER",
            "support_container_id": row["id"],
        }
    )
    layout["geometry_mode"] = "PHYSICAL"
    saved = client.put(f"{base(library)}/layout", json=layout, headers=csrf())
    assert saved.status_code == 200, saved.text
    saved_layout = saved.json()["layout"]
    saved_row = next(
        item for item in saved_layout["containers"] if item["container_id"] == row["id"]
    )
    saved_pile = next(
        item for item in saved_layout["containers"] if item["container_id"] == pile["id"]
    )
    assert saved_row["row_anchor"] == "RIGHT"
    assert saved_pile["support_kind"] == "CONTAINER"
    assert saved_pile["support_container_id"] == row["id"]
    assert saved_pile["x"] == pytest.approx(15)
    assert saved_pile["y"] + saved_pile["height"] == pytest.approx(saved_row["y"])

    stale = client.put(f"{base(library)}/layout", json=layout, headers=csrf())
    assert stale.status_code == 409
    assert "changed after you opened" in stale.json()["detail"]

    invalid = saved_layout
    invalid_pile = next(
        item for item in invalid["containers"] if item["container_id"] == pile["id"]
    )
    invalid_pile["support_container_id"] = str(uuid4())
    rejected = client.put(f"{base(library)}/layout", json=invalid, headers=csrf())
    assert rejected.status_code == 422
    assert "same shelf and layer" in rejected.json()["detail"]


def test_physical_mode_projects_measured_books_into_canonical_geometry(
    client: TestClient, session: Session
) -> None:
    owner = add_user(session, "physical_projection_owner")
    library = add_library(session, owner)
    authenticate(client, session, owner)
    bookcase = create_bookcase(client, library, "Measured room")
    shelf = create_shelf(client, library, bookcase["id"], 1)
    updated_shelf = client.put(
        f"{base(library)}/shelves/{shelf['id']}",
        json={"shelf_number": 1, "usable_height_mm": 300, "usable_width_mm": 500, "usable_depth_mm": 250},
        headers=csrf(),
    )
    assert updated_shelf.status_code == 200
    row = create_container(client, library, shelf["id"], 1)
    session.add(Book(
        library_id=library.id,
        title="Measured book",
        author="Author",
        page_count=200,
        height_mm=240,
        width_mm=160,
        thickness_mm=20,
        container_id=UUID(row["id"]),
        position=1,
    ))
    session.commit()

    layout = client.get(base(library)).json()["layout"]
    layout["geometry_mode"] = "PHYSICAL"
    saved = client.put(f"{base(library)}/layout", json=layout, headers=csrf())
    assert saved.status_code == 200, saved.text
    projected = saved.json()["layout"]
    row_layout = next(item for item in projected["containers"] if item["container_id"] == row["id"])
    assert row_layout["width"] == pytest.approx(4)
    assert row_layout["height"] == pytest.approx(80)
    assert row_layout["y"] == pytest.approx(20)
    assert projected["diagnostics"] == []

    event = session.scalar(
        select(LibraryAuditEvent).where(
            LibraryAuditEvent.library_id == library.id,
            LibraryAuditEvent.event_type == "visual_layout_updated",
        )
    )
    assert event is not None


def test_unmeasured_bookcases_keep_missing_dimensions_and_receive_distinct_map_positions(
    client: TestClient, session: Session
) -> None:
    owner = add_user(session, "unmeasured_furniture_owner")
    library = add_library(session, owner)
    authenticate(client, session, owner)
    def create_unmeasured(
        name: str,
        direction: str = "TOP_TO_BOTTOM",
        homogeneous: bool = True,
    ) -> dict:
        created = client.post(
            f"{base(library)}/bookcases",
            json={
                "name": name,
                "description": None,
                "height_mm": None,
                "width_mm": None,
                "depth_mm": None,
                "shelf_direction": direction,
                "homogeneous_structure": homogeneous,
            },
            headers=csrf(),
        )
        assert created.status_code == 201, created.text
        return next(
            item for item in created.json()["bookcases"] if item["name"] == name
        )

    first = create_unmeasured("Zulu", "RIGHT_TO_LEFT", False)
    second = create_unmeasured("Alpha")

    response = client.get(base(library))
    assert response.status_code == 200, response.text
    payload = response.json()
    records = {item["id"]: item for item in payload["bookcases"]}
    layouts = {
        item["bookcase_id"]: item for item in payload["layout"]["bookcases"]
    }

    assert records[first["id"]]["width_mm"] is None
    assert records[first["id"]]["height_mm"] is None
    assert records[second["id"]]["width_mm"] is None
    assert records[second["id"]]["height_mm"] is None
    assert layouts[first["id"]]["x_mm"] == 0
    assert layouts[second["id"]]["x_mm"] == 900
    assert layouts[first["id"]]["width_mm"] == 800
    assert layouts[second["id"]]["width_mm"] == 800
    assert layouts[first["id"]]["shelf_direction"] == "RIGHT_TO_LEFT"
    assert layouts[first["id"]]["homogeneous_structure"] is False
