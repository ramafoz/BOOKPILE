import { describe, expect, it } from "vitest";
import {
  cataloguePrivacyLabel,
  catalogueFromMap,
  changedCatalogueOrder,
  catalogueTitle,
  hasActiveCatalogueFilters,
  withDynamicSearch,
  withQuickCatalogueSort,
  withQuickReadingFilter,
  workspacePerspectiveLabel,
} from "./workspacePresentation";

const self = [{ user_id: "self", username: "ramafoz1", selected: true, writable: true }];
const other = [{ user_id: "owner", username: "ramafoz", selected: true, writable: false }];

describe("compact Server workspace presentation", () => {
  it("only saves explicit ordinary sort changes and strips search and scope", () => {
    const order = { sort_by: "author", sort_order: "desc" as const };
    const pile = catalogueFromMap({ kind: "CONTAINER", id: "pile" }, order);
    expect(changedCatalogueOrder(order, pile)).toBeNull();
    expect(changedCatalogueOrder(pile, { ...pile, ...order })).toBeNull();
    expect(changedCatalogueOrder(order, { ...order, search: "Ocean" })).toBeNull();
    expect(changedCatalogueOrder(order, { sort_by: "random" })).toBeNull();
    expect(changedCatalogueOrder({ ...order, sort_order: "asc" },
      { ...order, search: "Ocean", book_id: "one", offset: 50 })).toEqual(order);
    expect(changedCatalogueOrder(order, { sort_by: "physical" }))
      .toEqual({ sort_by: "physical", sort_order: "asc" });
  });

  it("uses physical position for a container without changing the prior order", () => {
    const order = { sort_by: "author", sort_order: "desc" as const };
    const scope = catalogueFromMap({ kind: "CONTAINER", id: "pile" }, order);
    expect(scope).toEqual({ container_id: "pile", sort_by: "physical", sort_order: "asc" });
    expect(hasActiveCatalogueFilters(scope)).toBe(true);
    expect(withDynamicSearch(scope, "Ocean").container_id).toBe("pile");
    expect(catalogueFromMap(undefined, order)).toEqual(order);
  });

  it("targets a single copy by ID and never by title", () => {
    const scope = catalogueFromMap({ kind: "BOOK", id: "copy-two" });
    expect(scope.book_id).toBe("copy-two");
    expect(scope.container_id).toBeUndefined();
    expect(hasActiveCatalogueFilters(scope)).toBe(true);
  });

  it("distinguishes filtering from sorting and pagination", () => {
    expect(hasActiveCatalogueFilters({ sort_by: "title", sort_order: "desc", offset: 50 })).toBe(false);
    expect(hasActiveCatalogueFilters({ search: "Dune" })).toBe(true);
    expect(hasActiveCatalogueFilters({ language: ["Galician"] })).toBe(true);
    expect(hasActiveCatalogueFilters({ series_state: "ANY" })).toBe(false);
  });

  it("labels the active workspace and reading perspective", () => {
    expect(workspacePerspectiveLabel("CATALOGUE", "self", self)).toBe("Catalogue — self");
    expect(workspacePerspectiveLabel("MAP", "viewer", other)).toBe("Map — ramafoz");
    expect(workspacePerspectiveLabel("STATISTICS", "viewer", other)).toBe("Statistics — ramafoz");
    expect(catalogueTitle("self", self)).toBe("Your books");
    expect(catalogueTitle("viewer", other)).toBe("ramafoz's books");
  });

  it("labels catalogue privacy from the safe member projection", () => {
    expect(cataloguePrivacyLabel([{ user_id: "1", username: "one", role: "OWNER", viewer_scope: null }])).toBe("Private catalogue");
    expect(cataloguePrivacyLabel([
      { user_id: "1", username: "one", role: "OWNER", viewer_scope: null },
      { user_id: "2", username: "two", role: "VIEWER", viewer_scope: "CATALOG_ONLY" },
    ])).toBe("Shared catalogue");
  });

  it("applies quick catalogue controls without discarding other filters", () => {
    const filtered = { language: ["Galician"], offset: 50, sort_order: "desc" as const };

    expect(withDynamicSearch(filtered, "  Dune  ")).toEqual({
      language: ["Galician"], offset: 0, sort_order: "desc", search: "Dune",
    });
    expect(withQuickReadingFilter(filtered, "ACTIVE")).toEqual({
      language: ["Galician"], offset: 0, sort_order: "desc", reading_state: "ACTIVE",
    });
    expect(withQuickCatalogueSort(filtered, "physical")).toEqual({
      language: ["Galician"], offset: 0, sort_order: "desc", sort_by: "physical",
    });
  });
});
