from datetime import UTC, datetime, timedelta
from pathlib import Path
from secrets import token_urlsafe
import shutil
from hashlib import sha256
from typing import BinaryIO, Callable

from sqlalchemy.orm import Session
from uuid import UUID, uuid4

from ..imports.local_zip import (
    LocalArchiveLimits,
    LocalImportValidationError,
    adapt_local_v8,
    inspect_local_backup,
)
from ..imports.server_zip import adapt_server_v1, inspect_server_library
from ..models import Library, LibraryImportJob, LibraryMembership
from ..cover_storage import CoverStorage
from ..config import Settings
from ..cover_images import InvalidCoverImage, process_cover_image
from ..imports.consolidation import LocalImportConflict, consolidate_local_v8, consolidate_server_v1
from ..repositories.imports import LocalImportRepository
from .storage_domain import logical_collection_bytes
from .storage import StorageService
from .libraries import slug_base


class LocalImportOwnerRequired(Exception):
    pass


class LocalImportReadingOwnerInvalid(Exception):
    pass


class LocalImportUploadTooLarge(LocalImportValidationError):
    pass


class LocalImportStateConflict(Exception):
    pass


class LocalImportService:
    def __init__(
        self,
        repository: LocalImportRepository,
        staging_root: Path,
        *,
        ttl_minutes: int = 30,
        limits: LocalArchiveLimits | None = None,
        storage_service: StorageService | None = None,
        object_storage: CoverStorage | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.repository = repository
        self.staging_root = staging_root.resolve()
        self.ttl_minutes = ttl_minutes
        self.limits = limits or LocalArchiveLimits()
        self.storage_service = storage_service
        self.object_storage = object_storage
        self.settings = settings

    def require_owner(self, *, library_id: UUID, actor_user_id: UUID) -> None:
        if self.repository.owner_membership(library_id, actor_user_id) is None:
            raise LocalImportOwnerRequired

    @staticmethod
    def _staging_fingerprint(directory: Path) -> str:
        digest = sha256()
        for path in sorted((item for item in directory.rglob("*") if item.is_file()), key=lambda item: item.relative_to(directory).as_posix()):
            digest.update(path.relative_to(directory).as_posix().encode("utf-8"))
            with path.open("rb") as source:
                for chunk in iter(lambda: source.read(1024 * 1024), b""):
                    digest.update(chunk)
        return digest.hexdigest()

    def _processed_cover_bytes(self, extracted: Path, records, fallback: int) -> int:
        if self.settings is None:
            return fallback
        total = 0
        for book in records.books:
            filename = book["cover_filename"]
            if not filename:
                continue
            try:
                total += len(
                    process_cover_image(
                        (extracted / "covers" / str(filename)).read_bytes(),
                        self.settings,
                    ).content
                )
            except (InvalidCoverImage, OSError) as exc:
                raise LocalImportValidationError(
                    f"A Local cover cannot enter private Server storage: {filename}."
                ) from exc
        return total

    def _processed_server_cover_bytes(self, extracted: Path, records, fallback: int) -> int:
        if self.settings is None:
            return fallback
        total = 0
        for cover in records.covers:
            try:
                total += len(process_cover_image(
                    (extracted / str(cover["archive_name"])).read_bytes(), self.settings
                ).content)
            except (InvalidCoverImage, OSError) as exc:
                raise LocalImportValidationError(
                    f"A Server cover cannot enter private storage: {cover.get('archive_name')}."
                ) from exc
        return total

    def _write_upload(self, source: BinaryIO, destination: Path) -> None:
        written = 0
        with destination.open("xb") as output:
            while chunk := source.read(1024 * 1024):
                written += len(chunk)
                if written > self.limits.max_archive_bytes:
                    raise LocalImportUploadTooLarge(
                        "BOOKPILE ZIP archives must be 100 MiB or smaller."
                    )
                output.write(chunk)

    def cleanup_expired(self) -> int:
        jobs = self.repository.expired_staged_jobs(datetime.now(UTC))
        for job in jobs:
            job.state = "EXPIRED"
            shutil.rmtree(self.staging_root / job.staging_key, ignore_errors=True)
        if jobs:
            self.repository.commit()
        return len(jobs)

    @staticmethod
    def _estimate(records, cover_bytes: int) -> int:
        groups = (
            ("bookcases", records.bookcases),
            ("shelves", records.shelves),
            ("containers", records.containers),
            ("books", records.books),
            ("book_contributors", records.contributors),
            ("reading_sessions", records.readings),
            ("loans", records.loans),
            ("visual_bookcase_layouts", records.bookcase_layouts),
            ("visual_outside_areas", records.outside_areas),
            ("visual_shelf_layouts", records.shelf_layouts),
            ("visual_container_layouts", records.container_layouts),
        )
        if hasattr(records, "personal_book_records"):
            groups = (*groups, ("personal_book_records", records.personal_book_records))
        return logical_collection_bytes(
            [(kind, record) for kind, items in groups for record in items],
            object_bytes=[cover_bytes],
        )

    def _warnings(self, library_id: UUID, records, repeated: bool) -> list[dict[str, object]]:
        warnings: list[dict[str, object]] = []
        if repeated:
            warnings.append(
                {
                    "code": "REPEATED_ARCHIVE",
                    "message": "This exact ZIP was already prepared or imported into this library.",
                }
            )
        existing = self.repository.destination_books(library_id)
        isbn_values = {
            value
            for book in existing
            for value in (book.isbn_10, book.isbn_13)
            if value
        }
        titles = {(book.title.strip().casefold(), book.author.strip().casefold()) for book in existing}
        duplicate_isbn = sum(
            bool(({book.get("isbn_10"), book.get("isbn_13")} - {None}) & isbn_values)
            for book in records.books
        )
        duplicate_title = sum(
            (str(book["title"]).strip().casefold(), str(book["author"]).strip().casefold()) in titles
            for book in records.books
        )
        if duplicate_isbn:
            warnings.append({"code": "DUPLICATE_ISBN_CANDIDATES", "count": duplicate_isbn})
        if duplicate_title:
            warnings.append({"code": "DUPLICATE_TITLE_AUTHOR_CANDIDATES", "count": duplicate_title})
        return warnings

    def preflight(
        self,
        *,
        library_id: UUID,
        actor_user_id: UUID,
        reading_owner_user_id: UUID,
        upload: BinaryIO,
    ) -> LibraryImportJob:
        self.cleanup_expired()
        self.require_owner(library_id=library_id, actor_user_id=actor_user_id)
        if self.repository.owner_membership(library_id, reading_owner_user_id) is None:
            raise LocalImportReadingOwnerInvalid

        job_id = uuid4()
        directory = self.staging_root / str(job_id)
        archive = directory / "upload.zip"
        extracted = directory / "extracted"
        directory.mkdir(parents=True, exist_ok=False)
        try:
            self._write_upload(upload, archive)
            inspection = inspect_local_backup(archive, extracted, limits=self.limits)
            records = adapt_local_v8(extracted)
            repeated = bool(self.repository.prior_jobs(library_id, inspection.archive_sha256))
            warnings = self._warnings(library_id, records, repeated)
            archive.unlink(missing_ok=True)
            processed_cover_bytes = self._processed_cover_bytes(
                extracted, records, inspection.estimated_cover_bytes
            )
            estimate = self._estimate(records, processed_cover_bytes)
            capacity_available = (
                self.storage_service.can_fit_library_growth(library_id, estimate)
                if self.storage_service is not None
                else True
            )
            if not capacity_available:
                warnings.append(
                    {
                        "code": "INSUFFICIENT_SHARED_CAPACITY",
                        "message": "The imported library data does not currently fit the Owners' shared storage capacity.",
                    }
                )
            job = LibraryImportJob(
                id=job_id,
                library_id=library_id,
                created_by_user_id=actor_user_id,
                reading_owner_user_id=reading_owner_user_id,
                state="READY",
                adapter=inspection.adapter,
                backup_format_version=inspection.backup_format_version,
                local_schema_version=inspection.local_schema_version,
                source_created_at=inspection.created_at,
                archive_sha256=inspection.archive_sha256,
                source_fingerprint=records.source_fingerprint,
                staging_sha256=self._staging_fingerprint(extracted),
                staging_key=str(job_id),
                source_counts=inspection.counts,
                source_kind="LOCAL",
                source_library_name=None,
                source_members=[],
                warnings=warnings,
                archive_bytes=inspection.archive_bytes,
                uncompressed_bytes=inspection.uncompressed_bytes,
                estimated_logical_bytes=estimate,
                capacity_available=capacity_available,
                expires_at=datetime.now(UTC) + timedelta(minutes=self.ttl_minutes),
            )
            self.repository.add(job)
            self.repository.commit()
            return job
        except Exception:
            self.repository.rollback()
            shutil.rmtree(directory, ignore_errors=True)
            raise

    def preflight_server(
        self,
        *,
        library_id: UUID,
        actor_user_id: UUID,
        upload: BinaryIO,
    ) -> LibraryImportJob:
        self.cleanup_expired()
        if self.repository.owner_membership(library_id, actor_user_id) is None:
            raise LocalImportOwnerRequired
        job_id = uuid4()
        directory = self.staging_root / str(job_id)
        archive = directory / "upload.zip"
        extracted = directory / "extracted"
        directory.mkdir(parents=True, exist_ok=False)
        try:
            self._write_upload(upload, archive)
            inspection = inspect_server_library(archive, extracted, limits=self.limits)
            records = adapt_server_v1(extracted)
            repeated = bool(self.repository.prior_jobs(library_id, inspection.archive_sha256))
            warnings = self._warnings(library_id, records, repeated)
            destination = self.repository.session.get(Library, library_id)
            source_mode = str(records.library.get("geometry_mode") or "MANUAL")
            source_coordinates = int(records.library.get("coordinate_system_version") or 2)
            if destination is not None and (
                destination.geometry_mode != source_mode
                or destination.coordinate_system_version != source_coordinates
            ):
                warnings.append({
                    "code": "INCOMPATIBLE_MAP_COORDINATES",
                    "message": (
                        "This library uses a different map mode or coordinate system. "
                        "Restore the ZIP as a new library to preserve its geometry."
                    ),
                })
            furniture_conflicts = sorted(
                str(item["name"])
                for item in records.bookcases
                if str(item["name"]).casefold()
                in self.repository.destination_bookcase_names(library_id)
            )
            if furniture_conflicts:
                warnings.append({
                    "code": "FURNITURE_NAME_CONFLICT",
                    "message": (
                        "Furniture names already exist in this library: "
                        + ", ".join(furniture_conflicts)
                        + ". Rename them or restore as a new library."
                    ),
                })
            retained_areas = {
                str(item["area_kind"]) for item in records.outside_areas
            } & self.repository.destination_outside_area_kinds(library_id)
            if retained_areas:
                warnings.append({
                    "code": "OUTSIDE_AREAS_RETAINED",
                    "message": (
                        "Existing outside-library areas take precedence for: "
                        + ", ".join(sorted(retained_areas))
                        + ". The imported books and shared data are unaffected."
                    ),
                })
            archive.unlink(missing_ok=True)
            cover_bytes = self._processed_server_cover_bytes(
                extracted, records, inspection.estimated_cover_bytes
            )
            estimate = self._estimate(records, cover_bytes)
            capacity_available = (
                self.storage_service.can_fit_library_growth(library_id, estimate)
                if self.storage_service is not None else True
            )
            if not capacity_available:
                warnings.append({
                    "code": "INSUFFICIENT_SHARED_CAPACITY",
                    "message": "The restored library data does not currently fit the Owners' shared storage capacity.",
                })
            job = LibraryImportJob(
                id=job_id, library_id=library_id, created_by_user_id=actor_user_id,
                reading_owner_user_id=None, state="READY", adapter=inspection.adapter,
                backup_format_version=inspection.export_format_version,
                local_schema_version=inspection.data_schema_version,
                source_created_at=inspection.created_at,
                archive_sha256=inspection.archive_sha256,
                source_fingerprint=records.source_fingerprint,
                staging_sha256=self._staging_fingerprint(extracted), staging_key=str(job_id),
                source_counts=inspection.counts, source_kind="SERVER",
                source_library_name=inspection.library_name,
                source_members=list(inspection.source_members), warnings=warnings,
                archive_bytes=inspection.archive_bytes,
                uncompressed_bytes=inspection.uncompressed_bytes,
                estimated_logical_bytes=estimate, capacity_available=capacity_available,
                expires_at=datetime.now(UTC) + timedelta(minutes=self.ttl_minutes),
            )
            self.repository.add(job)
            self.repository.commit()
            return job
        except Exception:
            self.repository.rollback()
            shutil.rmtree(directory, ignore_errors=True)
            raise

    def _server_mapping(
        self,
        *,
        records,
        library_id: UUID,
        member_mapping: dict[str, UUID],
        allow_unmapped_personal_data: bool,
    ) -> dict[str, UUID]:
        source_keys = {str(item["member_key"]) for item in records.members}
        destination = self.repository.session.get(Library, library_id)
        if destination is None or (
            destination.geometry_mode != str(records.library.get("geometry_mode") or "MANUAL")
            or destination.coordinate_system_version
            != int(records.library.get("coordinate_system_version") or 2)
        ):
            raise LocalImportStateConflict(
                "The destination map mode is incompatible; restore this ZIP as a new library."
            )
        if set(member_mapping) - source_keys:
            raise LocalImportStateConflict("The member mapping contains an unknown source identity.")
        if len(set(member_mapping.values())) != len(member_mapping):
            raise LocalImportStateConflict("Each destination Owner may receive at most one source identity.")
        owners = self.repository.owner_user_ids(library_id)
        if set(member_mapping.values()) - owners:
            raise LocalImportReadingOwnerInvalid
        personal_keys = {
            *(str(item["user_id"]) for item in records.readings),
            *(str(item["user_id"]) for item in records.personal_book_records),
        }
        if personal_keys - set(member_mapping) and not allow_unmapped_personal_data:
            raise LocalImportStateConflict(
                "Confirm that unmapped personal readings and Goodreads links should be omitted."
            )
        return member_mapping

    def find_ready(self, *, import_id: UUID, library_id: UUID, actor_user_id: UUID) -> LibraryImportJob:
        if self.repository.owner_membership(library_id, actor_user_id) is None:
            raise LocalImportOwnerRequired
        job = self.repository.find(import_id)
        if job is None or job.library_id != library_id:
            raise LocalImportOwnerRequired
        now = datetime.now(UTC)
        expires_at = job.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if job.state == "READY" and expires_at <= now:
            job.state = "EXPIRED"
            shutil.rmtree(self.staging_root / job.staging_key, ignore_errors=True)
            self.repository.commit()
        return job

    def cancel(self, *, import_id: UUID, library_id: UUID, actor_user_id: UUID) -> LibraryImportJob:
        job = self.find_ready(import_id=import_id, library_id=library_id, actor_user_id=actor_user_id)
        if job.state in {"READY", "FAILED", "EXPIRED"}:
            job.state = "EXPIRED"
            shutil.rmtree(self.staging_root / job.staging_key, ignore_errors=True)
            self.repository.commit()
        return job

    def consolidate(
        self,
        *,
        import_id: UUID,
        library_id: UUID,
        actor_user_id: UUID,
        allow_repeated_archive: bool,
        member_mapping: dict[str, UUID] | None = None,
        allow_unmapped_personal_data: bool = False,
        ownership_check: Callable[[], None] | None = None,
        lease_fence: Callable[[Session], None] | None = None,
    ) -> LibraryImportJob:
        if self.repository.owner_membership(library_id, actor_user_id) is None:
            raise LocalImportOwnerRequired
        job = self.repository.lock(import_id)
        if job is None or job.library_id != library_id:
            raise LocalImportOwnerRequired
        expires_at = job.expires_at.replace(tzinfo=job.expires_at.tzinfo or UTC)
        if job.state != "READY" or expires_at <= datetime.now(UTC):
            raise LocalImportStateConflict("This import is no longer ready.")
        if job.source_kind == "LOCAL" and (
            job.reading_owner_user_id is None
            or self.repository.owner_membership(library_id, job.reading_owner_user_id) is None
        ):
            raise LocalImportReadingOwnerInvalid
        repeated = any(item.get("code") == "REPEATED_ARCHIVE" for item in job.warnings)
        if repeated and not allow_repeated_archive:
            raise LocalImportStateConflict("Confirm that this repeated archive should create additional physical copies.")
        if self.object_storage is None or self.settings is None or self.storage_service is None:
            raise RuntimeError("Local import consolidation dependencies are unavailable.")
        extracted = self.staging_root / job.staging_key / "extracted"
        if not extracted.is_dir() or self._staging_fingerprint(extracted) != job.staging_sha256:
            raise LocalImportStateConflict("The validated import staging data changed or expired.")
        if job.source_kind == "SERVER":
            records = adapt_server_v1(extracted)
        else:
            try:
                records = adapt_local_v8(extracted)
            except LocalImportValidationError as exc:
                raise LocalImportStateConflict(str(exc)) from exc
        if records.source_fingerprint != job.source_fingerprint:
            raise LocalImportStateConflict("The canonical import data changed after preflight.")

        stored_keys: list[str] = []
        try:
            if ownership_check is not None:
                ownership_check()
            job.state = "IMPORTING"
            self.repository.flush()
            if job.source_kind == "SERVER":
                mapping = self._server_mapping(
                    records=records, library_id=library_id,
                    member_mapping=member_mapping or {},
                    allow_unmapped_personal_data=allow_unmapped_personal_data,
                )
                counts, stored_keys = consolidate_server_v1(
                    session=self.repository.session, storage=self.object_storage,
                    settings=self.settings, records=records, extracted=extracted,
                    library_id=library_id, member_mapping=mapping,
                    actor_user_id=actor_user_id,
                    ownership_check=ownership_check,
                )
            else:
                counts, stored_keys = consolidate_local_v8(
                    session=self.repository.session,
                    storage=self.object_storage,
                    settings=self.settings,
                    records=records,
                    extracted=extracted,
                    library_id=library_id,
                    reading_owner_user_id=job.reading_owner_user_id,
                    actor_user_id=actor_user_id,
                    ownership_check=ownership_check,
                )
            job.result_counts = counts
            job.state = "IMPORTED"
            job.completed_at = datetime.now(UTC)
            self.storage_service.prepare_owned_library_usage()
            if ownership_check is not None:
                ownership_check()
            if lease_fence is not None:
                lease_fence(self.repository.session)
            self.repository.commit()
        except Exception:
            self.repository.rollback()
            for key in stored_keys:
                try:
                    self.object_storage.delete(key)
                except OSError:
                    pass
            raise
        shutil.rmtree(self.staging_root / job.staging_key, ignore_errors=True)
        return job

    def consolidate_as_new_library(
        self,
        *,
        import_id: UUID,
        source_library_id: UUID,
        actor_user_id: UUID,
        name: str,
        allow_repeated_archive: bool,
        member_mapping: dict[str, UUID] | None = None,
        allow_unmapped_personal_data: bool = False,
        ownership_check: Callable[[], None] | None = None,
        lease_fence: Callable[[Session], None] | None = None,
    ) -> LibraryImportJob:
        """Create the destination and consolidate in one database transaction."""
        if self.repository.owner_membership(source_library_id, actor_user_id) is None:
            raise LocalImportOwnerRequired
        job = self.repository.lock(import_id)
        if job is None or job.library_id != source_library_id:
            raise LocalImportOwnerRequired
        clean_name = " ".join(name.split())
        if not clean_name or len(clean_name) > 160:
            raise LocalImportStateConflict("Library name must contain 1–160 characters.")
        base = slug_base(clean_name)
        slug = base
        if self.repository.slug_exists(slug):
            slug = f"{base}-{token_urlsafe(5).lower().replace('_', 'x').replace('-', 'x')}"
        library = Library(id=uuid4(), name=clean_name, slug=slug, created_by_user_id=actor_user_id)
        membership = LibraryMembership(
            library=library,
            user_id=actor_user_id,
            role="OWNER",
            selected_reading_user_id=actor_user_id,
        )
        self.repository.add_library(library, membership)
        job.library_id = library.id
        job.reading_owner_user_id = actor_user_id
        try:
            self.repository.flush()
            if job.source_kind == "SERVER":
                records = adapt_server_v1(self.staging_root / job.staging_key / "extracted")
                library.geometry_mode = str(records.library.get("geometry_mode") or "MANUAL")
                library.coordinate_system_version = int(records.library.get("coordinate_system_version") or 2)
            return self.consolidate(
                import_id=job.id,
                library_id=library.id,
                actor_user_id=actor_user_id,
                allow_repeated_archive=allow_repeated_archive,
                member_mapping=member_mapping,
                allow_unmapped_personal_data=allow_unmapped_personal_data,
                ownership_check=ownership_check,
                lease_fence=lease_fence,
            )
        except Exception:
            self.repository.rollback()
            raise
