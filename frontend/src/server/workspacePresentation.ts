import type { CatalogueQuery, LibraryMemberSummary, ReadingPerspective } from "./serverApi";

export type ViewingWorkspace = "CATALOGUE" | "MAP" | "STATISTICS" | "LAYOUT";
export type QuickReadingFilter = "ANY" | "PENDING" | "ACTIVE" | "READ";
export type QuickCatalogueSort = "title" | "author" | "physical";

export type MapFilter = { kind: "BOOK" | "CONTAINER"; id: string };
export type CatalogueOrder = Required<Pick<CatalogueQuery, "sort_by" | "sort_order">>;

export function changedCatalogueOrder(current: CatalogueQuery, next: CatalogueQuery): CatalogueOrder | null {
  if (current.container_id || next.container_id || !next.sort_by || next.sort_by === "random") return null;
  const sort_order = next.sort_order ?? "asc";
  if (current.sort_by === next.sort_by && current.sort_order === sort_order) return null;
  return { sort_by: next.sort_by, sort_order };
}

export function catalogueFromMap(filter?: MapFilter, order?: CatalogueOrder): CatalogueQuery {
  const base = { sort_by: "title", sort_order: "asc" as const, ...order };
  if (!filter) return base;
  return filter.kind === "BOOK"
    ? { ...base, book_id: filter.id }
    : { container_id: filter.id, sort_by: "physical", sort_order: "asc" };
}

const FILTER_KEYS: Array<keyof CatalogueQuery> = [
  "book_id", "container_id",
  "search", "isbn", "language", "original_language", "genre", "publisher",
  "series_name", "translation_status", "fiction_category", "binding",
  "publication_type", "series_state", "author_structure", "page_min",
  "page_max", "year_min", "year_max",
  "reading_state", "rereading_state", "reading_date_from", "reading_date_to",
];

export function hasActiveCatalogueFilters(query: CatalogueQuery): boolean {
  return FILTER_KEYS.some((key) => {
    const value = query[key];
    if (Array.isArray(value)) return value.length > 0;
    if (value === undefined || value === null || value === "") return false;
    return value !== "ANY";
  });
}

export function selectedPerspective(
  perspectives: ReadingPerspective[],
): ReadingPerspective | null {
  return perspectives.find((item) => item.selected) ?? perspectives[0] ?? null;
}

export function workspacePerspectiveLabel(
  workspace: ViewingWorkspace,
  signedInUserId: string,
  perspectives: ReadingPerspective[],
): string {
  const view = workspace === "MAP" ? "Map" : workspace === "STATISTICS" ? "Statistics" : "Catalogue";
  const perspective = selectedPerspective(perspectives);
  if (!perspective || perspective.user_id === signedInUserId) return `${view} — self`;
  return `${view} — ${perspective.username}`;
}

export function catalogueTitle(
  signedInUserId: string,
  perspectives: ReadingPerspective[],
): string {
  const perspective = selectedPerspective(perspectives);
  return !perspective || perspective.user_id === signedInUserId
    ? "Your books"
    : `${perspective.username}'s books`;
}

export function cataloguePrivacyLabel(members: LibraryMemberSummary[]): string {
  return members.length > 1 ? "Shared catalogue" : "Private catalogue";
}

export function withDynamicSearch(
  query: CatalogueQuery,
  search: string,
): CatalogueQuery {
  const normalized = search.trim();
  return {
    ...query,
    search: normalized || undefined,
    offset: 0,
  };
}

export function withQuickReadingFilter(
  query: CatalogueQuery,
  readingState: QuickReadingFilter,
): CatalogueQuery {
  return {
    ...query,
    reading_state: readingState,
    offset: 0,
  };
}

export function withQuickCatalogueSort(
  query: CatalogueQuery,
  sortBy: QuickCatalogueSort,
): CatalogueQuery {
  return {
    ...query,
    sort_by: sortBy,
    offset: 0,
  };
}
