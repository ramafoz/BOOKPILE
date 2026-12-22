import { describe, expect, it } from "vitest";
import type { PhysicalLibrary } from "./serverApi";
import { cataloguePageMean, physicalMapGeometry, previewMapLayout, previewPhysicalShelfLayout, proportionalBookSegments, proportionalRearrangementSlots } from "./serverMapGeometry";

const data = {
  library_id: "library",
  role: "OWNER",
  can_edit: true,
  bookcases: [{ id: "case", name: "Case", description: null, height_mm: null, width_mm: null, depth_mm: null, book_count: 2, created_at: "", updated_at: "", shelves: [{ id: "shelf", bookcase_id: "case", shelf_number: 1, usable_height_mm: null, usable_width_mm: null, usable_depth_mm: null, book_count: 2, created_at: "", updated_at: "", containers: [{ id: "row", shelf_id: "shelf", container_type: "ROW", layer: "BACKGROUND", container_number: 1, book_count: 2, created_at: "", updated_at: "" }] }] }],
  books: [
    { id: "thin", title: "Thin", author: "A", page_count: 100, height_mm: 200, width_mm: 140, thickness_mm: 10, container_id: "row", position: 1 },
    { id: "thick", title: "Thick", author: "B", page_count: 300, height_mm: 240, width_mm: 160, thickness_mm: 30, container_id: "row", position: 2 },
  ],
  layout: {
    revision: "revision",
    geometry_mode: "MANUAL",
    coordinate_system_version: 2,
    bookcases: [{ bookcase_id: "case", x_mm: 200, floor_y_mm: 1600, width_mm: 800, height_mm: 1200, shelf_direction: "TOP_TO_BOTTOM", homogeneous_structure: true, frame_left_mm: 20, frame_right_mm: 20, top_closure_mm: 30, bottom_closure_mm: 30, separator_thickness_mm: 20 }],
    shelves: [{ shelf_id: "shelf", height_weight: 1, x_mm: 20, floor_y_mm: 30, width_mm: 760, height_mm: 1140, alignment: "CENTER", offset_mm: 0, width_source: "DERIVED", height_source: "DERIVED", open_top: false, left_frame_mm: 20, right_frame_mm: 20, top_closure_mm: 30, bottom_board_mm: 30, separator_after_mm: null, separator_anchor: "BOTTOM", separator_height_mm: null, separator_source: null }],
    containers: [{ container_id: "row", x: 0, y: 0, width: 100, height: 100, row_anchor: "LEFT", support_kind: "SHELF", support_container_id: null, pile_alignment: "RIGHT" }],
    outside_areas: [{ area_kind: "READING", x_mm: 1200, y_mm: 1400, width_mm: 200, height_mm: 400 }, { area_kind: "LOANED", x_mm: 1500, y_mm: 1400, width_mm: 200, height_mm: 400 }],
    diagnostics: [],
  },
} satisfies PhysicalLibrary;

describe("Server Library Map geometry", () => {
  it("projects shelf-local geometry into world coordinates", () => {
    const geometry = physicalMapGeometry(data);
    expect(geometry.bookcases[0]).toMatchObject({ x: 200, y: -2800, width: 800, height: 1200 });
    expect(geometry.containers[0].width).toBeCloseTo(760);
    expect(geometry.containers[0].height).toBeCloseTo(1140);
  });

  it("lifts only the supported spine on derived shelves, including move targets", () => {
    const rect = physicalMapGeometry(data).containers[0];
    const books = [data.books[0], { ...data.books[1], elevation_mm: 22 }];
    const base = rect.y + rect.height;
    const segments = proportionalBookSegments(rect, books, undefined, true);
    expect(segments[0].y + segments[0].height).toBeCloseTo(base);
    expect(segments[1].y + segments[1].height).toBeCloseTo(base - 22);
    const slots = proportionalRearrangementSlots(rect, books, [], books[0], undefined, true);
    expect(slots[1]).toMatchObject({ ...segments[1], position: 2 });
    expect(slots[2].isEndTarget).toBe(true);
    expect(proportionalBookSegments(rect, books)[1].y).toBe(rect.y);
  });

  it("does not keep a stale lift while editing a container", () => {
    const layout = { ...data.layout, geometry_mode: "PHYSICAL" as const };
    const saved = { ...data, layout, books: [{ ...data.books[0], elevation_mm: 22 }] };
    const draft = { ...layout, containers: [{ ...layout.containers[0], x: 10 }] };
    expect(previewMapLayout(saved, draft).books[0].elevation_mm).toBe(0);
    expect(saved.books[0].elevation_mm).toBe(22);
  });

  it("keeps the short upper book clear of the raised spine", () => {
    const row = physicalMapGeometry(data).containers[0];
    const pile = { ...row, type: "PILE" as const, width: 240, height: 40 };
    const [upper, lower] = proportionalBookSegments(pile, data.books, undefined, true);
    expect(upper.x - lower.x).toBeCloseTo(40);
    expect(lower.y - upper.y).toBeCloseTo(10);
    expect(lower.y + lower.height).toBeCloseTo(pile.y + pile.height);
  });

  it("uses strict page proportionality with the catalogue mean fallback", () => {
    const geometry = physicalMapGeometry(data);
    const mean = cataloguePageMean(data.books);
    const segments = proportionalBookSegments(geometry.containers[0], data.books);
    expect(mean).toBe(200);
    expect(segments[1].width).toBeCloseTo(segments[0].width * 3);
    expect(segments.reduce((sum, segment) => sum + segment.width, 0)).toBeCloseTo(geometry.containers[0].width);
  });

  it("uses real millimetres only when physical geometry is active", () => {
    const physical = {
      ...data,
      bookcases: [{
        ...data.bookcases[0],
        shelves: [{ ...data.bookcases[0].shelves[0], usable_width_mm: 760 }],
      }],
      layout: { ...data.layout, geometry_mode: "PHYSICAL" as const },
    };
    const geometry = physicalMapGeometry(physical);
    const segments = proportionalBookSegments(geometry.containers[0], physical.books, undefined, true);
    expect(segments[0].width).toBeCloseTo(10);
    expect(segments[1].width).toBeCloseTo(30);
  });

  it("fills an editable container envelope when none of its books is measured", () => {
    const geometry = physicalMapGeometry(data);
    const books = data.books.map((book) => ({ ...book, height_mm: null, width_mm: null, thickness_mm: null }));
    const segments = proportionalBookSegments(geometry.containers[0], books, undefined, true);

    expect(segments.reduce((sum, segment) => sum + segment.width, 0)).toBeCloseTo(geometry.containers[0].width);
  });

  it("previews physical shelf placement when structural controls change", () => {
    const physical = {
      ...data,
      bookcases: [{
        ...data.bookcases[0],
        shelves: [{ ...data.bookcases[0].shelves[0], usable_width_mm: 700, usable_height_mm: 200 }],
      }],
      layout: {
        ...data.layout,
        geometry_mode: "PHYSICAL" as const,
        bookcases: [{ ...data.layout.bookcases[0], top_closure_mm: 80 }],
      },
    };
    const preview = previewPhysicalShelfLayout(physical, physical.layout);
    expect(preview.shelves[0]).toMatchObject({ x_mm: 50, floor_y_mm: 920, width_mm: 700, height_mm: 200 });
  });

  it("shares the usable furniture height equally between unmeasured shelves", () => {
    const unmeasuredShelf = { ...data.bookcases[0].shelves[0], containers: [] };
    const physical = {
      ...data,
      bookcases: [{ ...data.bookcases[0], shelves: [
        { ...unmeasuredShelf, id: "shelf-1", shelf_number: 1 },
        { ...unmeasuredShelf, id: "shelf-2", shelf_number: 2 },
      ] }],
      layout: {
        ...data.layout,
        geometry_mode: "PHYSICAL" as const,
        shelves: [
          { ...data.layout.shelves[0], shelf_id: "shelf-1", height_source: "FALLBACK" as const },
          { ...data.layout.shelves[0], shelf_id: "shelf-2", height_source: "FALLBACK" as const },
        ],
      },
    };
    const preview = previewPhysicalShelfLayout(physical, physical.layout);
    expect(preview.shelves.map((item) => item.height_mm)).toEqual([560, 560]);
  });

  it("keeps internal gaps visible and adds a selectable end target", () => {
    const geometry = physicalMapGeometry(data);
    const books = [{ ...data.books[1], position: 2 }];
    const slots = proportionalRearrangementSlots(geometry.containers[0], books, [1], data.books[0]);
    expect(slots.map((slot) => [slot.position, slot.book?.id ?? null, slot.isEndTarget])).toEqual([
      [1, null, false],
      [2, "thick", false],
      [3, null, true],
    ]);
    expect(slots[0].width).toBeGreaterThan(0);
    expect(slots[2].x).toBeCloseTo(geometry.containers[0].x + geometry.containers[0].width);
  });
});
