import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties, type PointerEvent as ReactPointerEvent } from "react";
import { ArrowLeft, BookOpen, Boxes, Check, ChevronDown, ChevronUp, Eye, Focus, Minus, Move, Plus, RotateCcw, Settings2, Undo2, X } from "lucide-react";
import { BookDetails } from "./CatalogueWorkspace";
import { GeometryDialog, type GeometrySelection } from "./PhysicalLibraryWorkspace";
import { serverApi, type BookLoans, type BookReading, type GoodreadsReview, type LoanOverview, type PhysicalBook, type PhysicalLibrary, type ReadingCatalogueOverview, type ReadingPerspective, type RearrangementMessage, type RearrangementOperation, type RearrangementRequest, type RearrangementResult, type ServerBook, type VisualLayout } from "./serverApi";
import {
  boundsForRects,
  cataloguePageMean,
  catalogueBookVisualDefaults,
  physicalMapGeometry,
  previewMapLayout,
  previewPhysicalShelfLayout,
  proportionalBookSegments,
  proportionalRearrangementSlots,
  type WorldRect,
} from "./serverMapGeometry";
import { buildMapColourScale, MAP_COLOUR_OPTIONS, mapColourOptionLabel, type MapColourMode } from "./serverMapColour";
import { intlLocale, type AppLocale } from "./locale";
import { mapCopy, type MapCopy } from "./mapCopy";
import type { MapFilter } from "./workspacePresentation";

interface Camera {
  x: number;
  y: number;
  width: number;
  height: number;
}

type Selection =
  | { kind: "BOOK"; book: PhysicalBook }
  | { kind: "CONTAINER"; containerId: string }
  | null;

type LayoutDrag = {
  pointerId: number;
  action: "MOVE" | "RESIZE";
  selection: GeometrySelection;
  start: { x: number; y: number };
  draft: VisualLayout;
};

function fitCamera(bounds: WorldRect, aspect: number): Camera {
  const padding = Math.max(2, Math.max(bounds.width, bounds.height) * 0.06);
  let width = bounds.width + padding * 2;
  let height = bounds.height + padding * 2;
  if (width / height > aspect) height = width / aspect;
  else width = height * aspect;
  return {
    x: bounds.x + bounds.width / 2 - width / 2,
    y: bounds.y + bounds.height / 2 - height / 2,
    width,
    height,
  };
}

function zoomCamera(camera: Camera, factor: number, anchorX?: number, anchorY?: number): Camera {
  const nextWidth = Math.max(.5, camera.width * factor);
  const nextHeight = nextWidth * camera.height / camera.width;
  const xRatio = anchorX === undefined ? .5 : (anchorX - camera.x) / camera.width;
  const yRatio = anchorY === undefined ? .5 : (anchorY - camera.y) / camera.height;
  return {
    x: (anchorX ?? camera.x + camera.width / 2) - nextWidth * xRatio,
    y: (anchorY ?? camera.y + camera.height / 2) - nextHeight * yRatio,
    width: nextWidth,
    height: nextHeight,
  };
}

function containerLocationLabel(data: PhysicalLibrary, containerId: string, position: number | null, copy: MapCopy): string | null {
  for (const bookcase of data.bookcases) {
    for (const shelf of bookcase.shelves) {
      const container = shelf.containers.find((item) => item.id === containerId);
      if (!container) continue;
      const layer = copy(container.layer === "BACKGROUND" ? "background" : "foreground");
      const type = copy(container.container_type === "ROW" ? "row" : "pile");
      const base = `${bookcase.name} · ${copy("shelf")} ${shelf.shelf_number} · ${layer} ${type} ${container.container_number}`;
      return position === null ? base : `${base} · ${copy("position")} ${position}`;
    }
  }
  return null;
}

function retainedLocationLabel(data: PhysicalLibrary, bookId: string, copy: MapCopy): string | null {
  const book = data.books.find((item) => item.id === bookId);
  return book?.container_id && book.position
    ? containerLocationLabel(data, book.container_id, book.position, copy)
    : null;
}

function rearrangementMessageLabel(message: RearrangementMessage, data: PhysicalLibrary, copy: MapCopy): string {
  const values = message.values;
  const container = (key = "container_id") => containerLocationLabel(data, String(values[key] ?? ""), null, copy) ?? copy("destinationContainer");
  switch (message.code) {
    case "BOOK_MOVED":
      return copy("bookMoved", {
        title: String(values.title ?? ""),
        source: containerLocationLabel(data, String(values.source_container_id ?? ""), Number(values.source_position), copy) ?? copy("oldPosition"),
        destination: containerLocationLabel(data, String(values.destination_container_id ?? ""), Number(values.destination_position), copy) ?? copy("newPosition"),
      });
    case "BOOKS_SHIFTED": {
      const count = Number(values.count);
      const reason = values.reason === "OCCUPY_GAP" ? copy("occupyGap") : values.reason === "FILL_GAP_AND_MAKE_ROOM" ? copy("fillGapAndMakeRoom") : copy("makeRoom");
      return copy(count === 1 ? "bookShifted" : "booksShifted", { count, reason });
    }
    case "CONTINUE_WITH_BOOK": return copy("continueWithBook", { title: String(values.title ?? "") });
    case "NO_STACKING_CAPACITY": return copy("noStackingCapacity", { container: container() });
    case "BOOKS_COMPRESSED": return copy("booksCompressed", { container: container(), percent: Number(values.percent) });
    case "INSUFFICIENT_CAPACITY": return copy("insufficientCapacity", { container: container(), needed: Number(values.needed), available: Number(values.available) });
    case "UNKNOWN_SCALE": return copy("unknownScale", { container: container() });
    case "LAYOUT_CONFLICT": return copy("layoutConflict");
    default: return copy("rearrangementWarning");
  }
}

export default function ServerLibraryMap({ libraryId, perspective, locale, onBack, initialBookId, onCatalogue }: {
  libraryId: string; perspective: ReadingPerspective | null; locale: AppLocale;
  onBack: () => void; initialBookId?: string; onCatalogue: (target: MapFilter) => void;
}) {
  const copy = useMemo(() => mapCopy(locale), [locale]);
  const perspectiveUserId = perspective?.user_id ?? null;
  const [data, setData] = useState<PhysicalLibrary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selection, setSelection] = useState<Selection>(null);
  const [inspectionMode, setInspectionMode] = useState<"BOOK" | "CONTAINER">("BOOK");
  const [details, setDetails] = useState<ServerBook | null>(null);
  const [detailsReading, setDetailsReading] = useState<BookReading | null>(null);
  const [detailsReviews, setDetailsReviews] = useState<GoodreadsReview[]>([]);
  const [detailsLoans, setDetailsLoans] = useState<BookLoans | null>(null);
  const [readingOverview, setReadingOverview] = useState<ReadingCatalogueOverview | null>(null);
  const [loanOverview, setLoanOverview] = useState<LoanOverview | null>(null);
  const [colourMode, setColourMode] = useState<MapColourMode>("status");
  const [colourFocus, setColourFocus] = useState("");
  const [colourLegendExpanded, setColourLegendExpanded] = useState(false);
  const [detailsBusy, setDetailsBusy] = useState(false);
  const [rearranging, setRearranging] = useState(false);
  const [moveBookId, setMoveBookId] = useState("");
  const [oldPositionMode, setOldPositionMode] = useState<"COLLAPSE" | "LEAVE_GAP">("COLLAPSE");
  const [newPositionMode, setNewPositionMode] = useState<"SQUEEZE" | "SWAP" | "CONTINUE">("SQUEEZE");
  const [releaseShelfSpace, setReleaseShelfSpace] = useState(false);
  const [moveSteps, setMoveSteps] = useState<RearrangementOperation["steps"]>([]);
  const [completedMoves, setCompletedMoves] = useState<RearrangementOperation[]>([]);
  const [destinationContainer, setDestinationContainer] = useState("");
  const [destinationPosition, setDestinationPosition] = useState("");
  const [rearrangement, setRearrangement] = useState<RearrangementResult | null>(null);
  const [rearrangementBusy, setRearrangementBusy] = useState(false);
  const [rearrangementError, setRearrangementError] = useState("");
  const [rearrangementPanelCollapsed, setRearrangementPanelCollapsed] = useState(false);
  const [layoutEditing, setLayoutEditing] = useState(false);
  const [layoutPanelCollapsed, setLayoutPanelCollapsed] = useState(false);
  const [layoutSelection, setLayoutSelection] = useState<GeometrySelection | null>(null);
  const [layoutDraft, setLayoutDraft] = useState<VisualLayout | null>(null);
  const [layoutEditorEpoch, setLayoutEditorEpoch] = useState(0);
  const [camera, setCamera] = useState<Camera>({ x: 0, y: 0, width: 100, height: 100 });
  const [cameraReady, setCameraReady] = useState(false);
  const svgRef = useRef<SVGSVGElement>(null);
  const inspectorRef = useRef<HTMLElement>(null);
  const dragRef = useRef<{ pointerId: number; x: number; y: number; camera: Camera } | null>(null);
  const pointersRef = useRef(new Map<number, { x: number; y: number }>());
  const pinchRef = useRef<{
    camera: Camera;
    distance: number;
    midpoint: { x: number; y: number };
    anchor: { x: number; y: number };
  } | null>(null);
  const gestureMovedRef = useRef(false);
  const layoutDragRef = useRef<LayoutDrag | null>(null);

  useEffect(() => {
    setData(null);
    setError(null);
    setSelection(null);
    setLayoutEditing(false);
    setLayoutSelection(null);
    setLayoutDraft(null);
    cancelRearrangement();
    setCameraReady(false);
    let active = true;
    void Promise.all([
      serverApi.physicalLibrary(libraryId),
      perspectiveUserId ? serverApi.readingOverview(libraryId, perspectiveUserId) : Promise.resolve(null),
      serverApi.loanOverview(libraryId),
    ])
      .then(([physical, overview, loans]) => {
        if (!active) return;
        setData(physical); setReadingOverview(overview); setLoanOverview(loans);
        const book = physical.books.find((item) => item.id === initialBookId);
        if (book) {
          setInspectionMode("BOOK");
          setSelection({ kind: "BOOK", book });
        }
      })
      .catch(() => { if (active) setError(copy("unavailable")); });
    return () => { active = false; };
  }, [copy, initialBookId, libraryId, perspectiveUserId]);

  useEffect(() => {
    const element = svgRef.current;
    if (!element) return;
    const handleWheel = (event: WheelEvent) => {
      event.preventDefault();
      event.stopPropagation();
      const anchor = pointInWorld(event.clientX, event.clientY);
      setCamera((current) => zoomCamera(current, event.deltaY > 0 ? 1.12 : .89, anchor.x, anchor.y));
    };
    element.addEventListener("wheel", handleWheel, { passive: false });
    return () => element.removeEventListener("wheel", handleWheel);
  });

  const displayData = useMemo(() => {
    if (!data || !rearrangement) return data;
    const placements = new Map(rearrangement.placements.map((item) => [item.book_id, item]));
    const layouts = new Map(rearrangement.container_layouts.map((item) => [item.container_id, item]));
    return {
      ...data,
      books: data.books.map((book) => ({
        ...book, ...placements.get(book.id),
        elevation_mm: rearrangement.elevations_mm?.[book.id] ?? 0,
      })),
      layout: { ...data.layout, diagnostics: rearrangement.diagnostics ?? data.layout.diagnostics,
        containers: data.layout.containers.map((item) => layouts.get(item.container_id) ?? item) },
    };
  }, [data, rearrangement]);
  const mapPresentationData = useMemo(() => (
    displayData && layoutEditing && layoutDraft
      ? previewMapLayout(displayData, layoutDraft)
      : displayData
  ), [displayData, layoutDraft, layoutEditing]);
  const geometry = useMemo(() => mapPresentationData ? physicalMapGeometry(mapPresentationData) : null, [mapPresentationData]);
  const meanPages = useMemo(() => data ? cataloguePageMean(data.books) : 200, [data]);
  const visualDefaults = useMemo(() => data ? catalogueBookVisualDefaults(data.books) : { thicknessMm: 20, heightMm: 220, thicknessPerPage: null }, [data]);
  const geometryWarnings = useMemo(() => new Map(
    (mapPresentationData?.layout.diagnostics ?? [])
      .filter((item) => item.entity_id)
      .map((item) => [item.entity_id as string, item.message]),
  ), [mapPresentationData]);
  const worldBounds = useMemo(
    () => boundsForRects([...(geometry?.bookcases ?? []), ...((data?.layout.outside_areas ?? []).map((area) => ({ x: area.x_mm, y: -area.y_mm - area.height_mm, width: area.width_mm, height: area.height_mm })))]),
    [data, geometry],
  );

  const reset = useCallback(() => {
    const element = svgRef.current;
    const height = element?.clientHeight || 0;
    const panel = inspectorRef.current;
    // Fit the whole library above the selected book's inspector.
    const available = element && panel && height
      ? Math.min(height, Math.max(height * .25, panel.getBoundingClientRect().top - element.getBoundingClientRect().top))
      : height;
    const aspect = element && available ? element.clientWidth / available : 16 / 9;
    const fit = fitCamera(worldBounds, Math.max(.25, aspect));
    setCamera(available ? { ...fit, height: fit.height * height / available } : fit);
    setCameraReady(true);
  }, [worldBounds]);

  useEffect(() => {
    if (data && !cameraReady) reset();
  }, [cameraReady, data, reset]);

  function pointInWorld(clientX: number, clientY: number) {
    const rect = svgRef.current?.getBoundingClientRect();
    if (!rect) return { x: camera.x, y: camera.y };
    return {
      x: camera.x + (clientX - rect.left) / rect.width * camera.width,
      y: camera.y + (clientY - rect.top) / rect.height * camera.height,
    };
  }

  function pointInCamera(clientX: number, clientY: number, value: Camera) {
    const rect = svgRef.current?.getBoundingClientRect();
    if (!rect) return { x: value.x, y: value.y };
    return {
      x: value.x + (clientX - rect.left) / rect.width * value.width,
      y: value.y + (clientY - rect.top) / rect.height * value.height,
    };
  }

  function enterLayoutEditing() {
    if (!data) return;
    cancelRearrangement();
    setSelection(null);
    setLayoutDraft(structuredClone(data.layout));
    setLayoutSelection(null);
    setLayoutPanelCollapsed(false);
    setLayoutEditorEpoch((value) => value + 1);
    setLayoutEditing(true);
  }

  function cancelLayoutEditing() {
    setLayoutEditing(false);
    setLayoutSelection(null);
    setLayoutDraft(null);
    setLayoutPanelCollapsed(false);
    layoutDragRef.current = null;
  }

  const acceptEditorDraft = useCallback((value: VisualLayout) => {
    setLayoutDraft(structuredClone(value));
  }, []);

  function beginLayoutDrag(event: ReactPointerEvent<SVGElement>, action: "MOVE" | "RESIZE") {
    if (!layoutDraft || !layoutSelection || event.button !== 0) return;
    event.stopPropagation();
    event.currentTarget.setPointerCapture(event.pointerId);
    layoutDragRef.current = {
      pointerId: event.pointerId,
      action,
      selection: layoutSelection,
      start: pointInWorld(event.clientX, event.clientY),
      draft: structuredClone(layoutDraft),
    };
    gestureMovedRef.current = true;
  }

  function updateLayoutDrag(event: ReactPointerEvent<SVGSVGElement>) {
    const drag = layoutDragRef.current;
    if (!drag || drag.pointerId !== event.pointerId) return false;
    const point = pointInWorld(event.clientX, event.clientY);
    const dx = point.x - drag.start.x;
    const dy = point.y - drag.start.y;
    const base = drag.draft;
    const minimum = Math.max(1, camera.width / Math.max(1, svgRef.current?.clientWidth ?? 1) * 12);
    if (drag.selection.kind === "BOOKCASE") {
      const record = data?.bookcases.find((item) => item.id === drag.selection.id);
      setLayoutDraft({
        ...base,
        bookcases: base.bookcases.map((item) => {
          if (item.bookcase_id !== drag.selection.id) return item;
          if (drag.action === "MOVE") return { ...item, x_mm: item.x_mm + dx, floor_y_mm: item.floor_y_mm - dy };
          return {
            ...item,
            width_mm: base.geometry_mode === "PHYSICAL" && record?.width_mm ? item.width_mm : Math.max(minimum, item.width_mm + dx),
            height_mm: base.geometry_mode === "PHYSICAL" && record?.height_mm ? item.height_mm : Math.max(minimum, item.height_mm - dy),
          };
        }),
      });
    } else if (drag.selection.kind === "SHELF") {
      if (base.geometry_mode === "PHYSICAL") {
        if (!data) return true;
        const shelfRecord = data.bookcases.flatMap((item) => item.shelves).find((item) => item.id === drag.selection.id);
        const bookcaseRecord = data.bookcases.find((item) => item.id === shelfRecord?.bookcase_id);
        const furniture = base.bookcases.find((item) => item.bookcase_id === shelfRecord?.bookcase_id);
        const projectedShelf = previewPhysicalShelfLayout(data, base).shelves.find((item) => item.shelf_id === drag.selection.id);
        if (!shelfRecord || !bookcaseRecord || !furniture || !projectedShelf) return true;
        const ordered = [...bookcaseRecord.shelves].sort((a, b) => a.shelf_number - b.shelf_number);
        const index = ordered.findIndex((item) => item.id === shelfRecord.id);
        const previousShelfId = index > 0 ? ordered[index - 1].id : null;
        const vertical = furniture.shelf_direction === "TOP_TO_BOTTOM" || furniture.shelf_direction === "BOTTOM_TO_TOP";
        const nextFurniture = { ...furniture };
        const nextShelves = base.shelves.map((item) => ({ ...item }));
        const selected = nextShelves.find((item) => item.shelf_id === shelfRecord.id)!;
        if (drag.action === "RESIZE") {
          if (!shelfRecord.usable_width_mm) {
            selected.width_mm = Math.max(minimum, projectedShelf.width_mm + dx);
            selected.width_source = "ENTERED";
          }
          if (!shelfRecord.usable_height_mm) {
            selected.height_mm = Math.max(minimum, projectedShelf.height_mm - dy);
            selected.height_source = "ENTERED";
          }
          setLayoutDraft({ ...base, shelves: nextShelves });
          return true;
        }
        if (vertical) {
          selected.alignment = "LEFT";
          selected.offset_mm = Math.max(0, Math.min(furniture.width_mm - projectedShelf.width_mm, projectedShelf.x_mm + dx));
          const structuralDelta = furniture.shelf_direction === "TOP_TO_BOTTOM" ? dy : -dy;
          if (index === 0) {
            if (furniture.shelf_direction === "TOP_TO_BOTTOM") nextFurniture.top_closure_mm = Math.max(0, furniture.top_closure_mm + structuralDelta);
            else nextFurniture.bottom_closure_mm = Math.max(5, furniture.bottom_closure_mm + structuralDelta);
          } else if (furniture.homogeneous_structure) {
            nextFurniture.separator_thickness_mm = Math.max(5, furniture.separator_thickness_mm + structuralDelta / index);
          } else if (previousShelfId) {
            const previous = nextShelves.find((item) => item.shelf_id === previousShelfId);
            if (previous) previous.separator_after_mm = Math.max(5, (previous.separator_after_mm ?? furniture.separator_thickness_mm) + structuralDelta);
          }
        } else {
          const nextFloor = Math.max(0, projectedShelf.floor_y_mm - dy);
          if (furniture.homogeneous_structure) nextFurniture.bottom_closure_mm = nextFloor;
          else selected.bottom_board_mm = nextFloor;
          const structuralDelta = furniture.shelf_direction === "LEFT_TO_RIGHT" ? dx : -dx;
          if (index === 0) {
            if (furniture.shelf_direction === "LEFT_TO_RIGHT") nextFurniture.frame_left_mm = Math.max(0, furniture.frame_left_mm + structuralDelta);
            else nextFurniture.frame_right_mm = Math.max(0, furniture.frame_right_mm + structuralDelta);
          } else if (furniture.homogeneous_structure) {
            nextFurniture.separator_thickness_mm = Math.max(5, furniture.separator_thickness_mm + structuralDelta / index);
          } else if (previousShelfId) {
            const previous = nextShelves.find((item) => item.shelf_id === previousShelfId);
            if (previous) previous.separator_after_mm = Math.max(5, (previous.separator_after_mm ?? furniture.separator_thickness_mm) + structuralDelta);
          }
        }
        setLayoutDraft({
          ...base,
          bookcases: base.bookcases.map((item) => item.bookcase_id === nextFurniture.bookcase_id ? nextFurniture : item),
          shelves: nextShelves,
        });
        return true;
      }
      setLayoutDraft({
        ...base,
        shelves: base.shelves.map((item) => {
          if (item.shelf_id !== drag.selection.id) return item;
          if (drag.action === "MOVE") return { ...item, x_mm: item.x_mm + dx, floor_y_mm: item.floor_y_mm - dy };
          return { ...item, width_mm: Math.max(minimum, item.width_mm + dx), height_mm: Math.max(minimum, item.height_mm - dy), width_source: "ENTERED", height_source: "ENTERED" };
        }),
      });
    } else {
      const context = geometry?.containers.find((item) => item.containerId === drag.selection.id);
      if (!context) return true;
      const physicalRecord = data?.bookcases.flatMap((item) => item.shelves).flatMap((item) => item.containers).find((item) => item.id === drag.selection.id);
      const lockSize = base.geometry_mode === "PHYSICAL" && Boolean(physicalRecord?.book_count) && Boolean(data?.books.some((book) => book.container_id === drag.selection.id && [book.height_mm, book.width_mm, book.thickness_mm].some((value) => value !== null)));
      const dxPercent = dx / context.shelfWorldWidth * 100;
      const dyPercent = dy / context.shelfWorldHeight * 100;
      setLayoutDraft({
        ...base,
        containers: base.containers.map((item) => {
          if (item.container_id !== drag.selection.id) return item;
          if (drag.action === "MOVE") {
            const verticalMoveAllowed = item.support_kind === "SHELF" && physicalRecord?.layer === "BACKGROUND";
            return { ...item, x: item.x + dxPercent, y: verticalMoveAllowed ? item.y + dyPercent : item.y };
          }
          if (lockSize) return item;
          const nextHeight = Math.max(.1, item.height - dyPercent);
          return { ...item, width: Math.max(.1, item.width + dxPercent), y: item.y + item.height - nextHeight, height: nextHeight };
        }),
      });
    }
    return true;
  }

  function finishLayoutDrag(event: ReactPointerEvent<SVGSVGElement>) {
    if (!layoutDragRef.current || layoutDragRef.current.pointerId !== event.pointerId) return false;
    layoutDragRef.current = null;
    setLayoutEditorEpoch((value) => value + 1);
    window.setTimeout(() => { gestureMovedRef.current = false; }, 0);
    return true;
  }

  function beginPinch() {
    const points = [...pointersRef.current.values()];
    if (points.length !== 2) { pinchRef.current = null; return; }
    const midpoint = { x: (points[0].x + points[1].x) / 2, y: (points[0].y + points[1].y) / 2 };
    pinchRef.current = {
      camera,
      distance: Math.max(1, Math.hypot(points[1].x - points[0].x, points[1].y - points[0].y)),
      midpoint,
      anchor: pointInCamera(midpoint.x, midpoint.y, camera),
    };
    dragRef.current = null;
  }

  function focus(rect: WorldRect) {
    const element = svgRef.current;
    const aspect = element && element.clientHeight ? element.clientWidth / element.clientHeight : 16 / 9;
    setCamera(fitCamera(rect, Math.max(.25, aspect)));
  }

  async function showDetails(book: PhysicalBook) {
    setDetailsBusy(true);
    setError(null);
    try {
      const [record, reading, reviews, loans] = await Promise.all([
        serverApi.book(libraryId, book.id),
        perspectiveUserId ? serverApi.bookReading(libraryId, book.id, perspectiveUserId) : Promise.resolve(null),
        serverApi.goodreadsReviews(libraryId, book.id),
        serverApi.bookLoans(libraryId, book.id),
      ]);
      setDetails(record); setDetailsReading(reading); setDetailsReviews(reviews); setDetailsLoans(loans);
    }
    catch { setError(copy("bookUnavailable")); }
    finally { setDetailsBusy(false); }
  }

  function cancelRearrangement() {
    setRearranging(false); setMoveBookId(""); setMoveSteps([]); setCompletedMoves([]);
    setDestinationContainer(""); setDestinationPosition(""); setRearrangement(null);
    setRearrangementError(""); setReleaseShelfSpace(false);
    setRearrangementPanelCollapsed(false);
  }

  function rearrangementRequest(steps = moveSteps): RearrangementRequest {
    return {
      book_id: moveBookId,
      old_position_mode: newPositionMode === "SWAP" ? "LEAVE_GAP" : oldPositionMode,
      release_shelf_space: releaseShelfSpace,
      steps,
      completed_operations: completedMoves,
    };
  }

  function selectMoveBook(bookId: string) {
    if (moveSteps.length || (rearrangement && !rearrangement.complete)) return;
    setMoveBookId(bookId); setMoveSteps([]); setDestinationContainer("");
    setDestinationPosition(""); setRearrangementError("");
  }

  async function previewDestination(containerId = destinationContainer, positionText = destinationPosition) {
    const position = Number.parseInt(positionText, 10);
    if (!moveBookId || !containerId || !Number.isInteger(position) || position < 1) return;
    const steps = [...moveSteps, { container_id: containerId, position, new_position_mode: newPositionMode }];
    setRearrangementBusy(true); setRearrangementError("");
    try {
      const result = await serverApi.previewRearrangement(libraryId, rearrangementRequest(steps));
      setMoveSteps(steps); setRearrangement(result); setDestinationContainer(""); setDestinationPosition("");
    } catch {
      setRearrangementError(copy("previewFailed"));
    } finally { setRearrangementBusy(false); }
  }

  function addAnotherMove() {
    if (!moveBookId || !rearrangement?.complete) return;
    setCompletedMoves([...completedMoves, {
      book_id: moveBookId,
      old_position_mode: newPositionMode === "SWAP" ? "LEAVE_GAP" : oldPositionMode,
      release_shelf_space: releaseShelfSpace,
      steps: moveSteps,
    }]);
    setMoveBookId(""); setMoveSteps([]); setDestinationContainer(""); setDestinationPosition("");
    setReleaseShelfSpace(false); setRearrangementError("");
  }

  function requestReadyToApply(): RearrangementRequest | null {
    if (moveBookId) return rearrangementRequest();
    if (!completedMoves.length) return null;
    const current = completedMoves.at(-1)!;
    return { ...current, completed_operations: completedMoves.slice(0, -1) };
  }

  async function undoLast() {
    if (moveSteps.length) {
      const steps = moveSteps.slice(0, -1);
      setMoveSteps(steps); setRearrangementError("");
      if (!steps.length && !completedMoves.length) { setRearrangement(null); return; }
      try { setRearrangement(await serverApi.previewRearrangement(libraryId, rearrangementRequest(steps))); }
      catch { setRearrangementError(copy("undoFailed")); }
      return;
    }
    if (!completedMoves.length) return;
    const remaining = completedMoves.slice(0, -1);
    const restored = completedMoves.at(-1)!;
    setCompletedMoves(remaining); setMoveBookId(restored.book_id); setOldPositionMode(restored.old_position_mode);
    setReleaseShelfSpace(restored.release_shelf_space); setMoveSteps(restored.steps);
    try { setRearrangement(await serverApi.previewRearrangement(libraryId, { ...restored, completed_operations: remaining })); }
    catch { setRearrangementError(copy("undoFailed")); }
  }

  async function applyRearrangement() {
    const request = requestReadyToApply();
    if (!rearrangement?.valid_to_apply || !request) return;
    setRearrangementBusy(true); setRearrangementError("");
    try {
      await serverApi.applyRearrangement(libraryId, request, rearrangement.revision);
      setData(await serverApi.physicalLibrary(libraryId));
      cancelRearrangement();
    } catch {
      setRearrangementError(copy("applyFailed"));
    } finally { setRearrangementBusy(false); }
  }

  if (!data || !geometry) return <section className="server-map-loading"><p>{error ?? copy("loading")}</p></section>;
  const mapData = mapPresentationData ?? data;

  const readingByBook = new Map((readingOverview?.items ?? []).map((item) => [item.book_id, item]));
  const activeBookIds = new Set((readingOverview?.items ?? []).filter((item) => item.active_reader_present).map((item) => item.book_id));
  const loanedBookIds = new Set((loanOverview?.loans ?? []).filter((item) => item.state === "ACTIVE").map((item) => item.book_id));
  const moveActiveCopiesOutside = !rearranging && !layoutEditing;
  const colourScale = buildMapColourScale(colourMode, mapData.books, readingByBook, colourFocus, locale);
  const focusOptions = colourMode === "genre"
    ? [...new Set(mapData.books.flatMap((book) => (book.genre_text ?? "").split(",").map((value) => value.trim()).filter(Boolean)))].sort()
    : colourMode === "publisher"
      ? [...new Set(mapData.books.map((book) => book.publisher).filter((value): value is string => Boolean(value)))].sort()
      : colourMode === "author"
        ? [...new Set(mapData.books.map((book) => book.author).filter(Boolean))].sort()
        : [];

  const booksByContainer = new Map<string, PhysicalBook[]>();
  const physical = mapData.layout.geometry_mode === "PHYSICAL";
  const raisedRows = new Set(mapData.books.flatMap((book) =>
    physical && book.elevation_mm && book.container_id ? [book.container_id] : []));
  const supportedShelves = new Set(geometry.containers.filter((rect) =>
    raisedRows.has(rect.containerId)).map((rect) => rect.shelfId));
  const preserveSlots = new Set(geometry.containers.filter((rect) =>
    supportedShelves.has(rect.shelfId)).map((rect) => rect.containerId));
  const outside = (book: PhysicalBook) => moveActiveCopiesOutside
    && (activeBookIds.has(book.id) || loanedBookIds.has(book.id));
  mapData.books.forEach((book) => {
    if (!book.container_id) return;
    if (!preserveSlots.has(book.container_id) && outside(book)) return;
    booksByContainer.set(book.container_id, [...(booksByContainer.get(book.container_id) ?? []), book]);
  });
  const selectedContainer = selection?.kind === "CONTAINER"
    ? geometry.containers.find((item) => item.containerId === selection.containerId)
    : null;
  const selectedBooks = selectedContainer ? (booksByContainer.get(selectedContainer.containerId) ?? []).filter((book) => !outside(book)) : [];
  const layoutSelectionRect = layoutSelection?.kind === "BOOKCASE"
    ? geometry.bookcases.find((item) => item.bookcaseId === layoutSelection.id)
    : layoutSelection?.kind === "SHELF"
      ? geometry.shelves.find((item) => item.shelfId === layoutSelection.id)
      : layoutSelection?.kind === "CONTAINER"
        ? geometry.containers.find((item) => item.containerId === layoutSelection.id)
        : null;
  const coarsePointer = typeof window !== "undefined" && window.matchMedia("(pointer: coarse)").matches;
  const handleSize = camera.width / Math.max(1, svgRef.current?.clientWidth ?? 1) * (coarsePointer ? 18 : 13);
  const selectedLayoutContainer = layoutSelection?.kind === "CONTAINER"
    ? data.bookcases.flatMap((item) => item.shelves).flatMap((item) => item.containers).find((item) => item.id === layoutSelection.id)
    : null;
  const selectedLayoutContainerHasMeasurements = Boolean(layoutSelection?.kind === "CONTAINER" && data.books.some((book) => book.container_id === layoutSelection.id && [book.height_mm, book.width_mm, book.thickness_mm].some((value) => value !== null)));
  const selectedLayoutShelf = layoutSelection?.kind === "SHELF"
    ? data.bookcases.flatMap((item) => item.shelves).find((item) => item.id === layoutSelection.id)
    : null;
  const layoutMoveAllowed = true;
  const layoutResizeAllowed = layoutSelection?.kind === "BOOKCASE"
    ? true
    : layoutSelection?.kind === "SHELF"
      ? layoutDraft?.geometry_mode === "MANUAL" || !selectedLayoutShelf?.usable_width_mm || !selectedLayoutShelf?.usable_height_mm
      : layoutSelection?.kind === "CONTAINER"
        ? layoutDraft?.geometry_mode === "MANUAL" || !selectedLayoutContainer?.book_count || !selectedLayoutContainerHasMeasurements
        : false;

  return <section className="server-library-map">
    <header><div><p className="server-card-eyebrow">{copy("visualIndex")}</p><h3>{copy("libraryMap")}</h3></div><div className="server-map-mode"><button className="server-map-back" type="button" onClick={onBack} title={copy("backCatalogue")} aria-label={copy("backCatalogue")}><ArrowLeft size={16} /> <span>{copy("catalogue")}</span></button>{data.can_edit && <button type="button" className={rearranging ? "active" : ""} disabled={layoutEditing} onClick={() => rearranging ? cancelRearrangement() : setRearranging(true)}><Move size={16} /> {copy("reorganize")}</button>}{data.can_edit && <button type="button" className={layoutEditing ? "active" : ""} disabled={rearranging} onClick={() => layoutEditing ? cancelLayoutEditing() : enterLayoutEditing()}><Settings2 size={16} /> {copy("editLayout")}</button>}<span>{copy("chooseInspection")}</span><button className={`server-map-inspection-option ${inspectionMode === "BOOK" ? "active" : ""}`} type="button" disabled={rearranging || layoutEditing} onClick={() => { setInspectionMode("BOOK"); setSelection(null); }}><BookOpen size={16} /> {copy("books")}</button><button className={`server-map-inspection-option ${inspectionMode === "CONTAINER" ? "active" : ""}`} type="button" disabled={rearranging || layoutEditing} onClick={() => { setInspectionMode("CONTAINER"); setSelection(null); }}><Boxes size={16} /> {copy("containers")}</button><button className="server-map-inspection-toggle active" type="button" disabled={rearranging || layoutEditing} onClick={() => { setInspectionMode(inspectionMode === "BOOK" ? "CONTAINER" : "BOOK"); setSelection(null); }} aria-label={copy("inspectionMode", { mode: copy(inspectionMode === "BOOK" ? "books" : "containers").toLocaleLowerCase(intlLocale(locale)) })}>{inspectionMode === "BOOK" ? <BookOpen size={16} /> : <Boxes size={16} />} {copy(inspectionMode === "BOOK" ? "books" : "containers")}</button></div></header>
    {error && <div className="server-map-error">{error}</div>}
    <div className="server-map-stage">
      {perspective && <div className={`server-map-colour-legend ${colourLegendExpanded ? "expanded" : "collapsed"}`}>
        <button type="button" className="server-map-colour-summary" onClick={() => setColourLegendExpanded((value) => !value)}><b>{colourFocus && ["genre", "publisher", "author"].includes(colourMode) ? colourFocus : colourScale.label}</b>{colourLegendExpanded ? <ChevronUp size={15} /> : <ChevronDown size={15} />}</button>
        {colourLegendExpanded && <div className="server-map-colour-body"><label>{copy("colourBy")}<select value={colourMode} onChange={(event) => { setColourMode(event.target.value as MapColourMode); setColourFocus(""); }}>{MAP_COLOUR_OPTIONS.map((option) => <option key={option.value} value={option.value}>{mapColourOptionLabel(option.value, locale)}</option>)}</select></label>
          {focusOptions.length > 0 && <label>{copy(colourMode === "genre" ? "genre" : colourMode === "publisher" ? "publisher" : "author")}<select value={colourFocus} onChange={(event) => setColourFocus(event.target.value)}><option value="">{copy("choose")}</option>{focusOptions.map((value) => <option key={value}>{value}</option>)}</select></label>}
          {colourScale.continuous && <div className="server-map-gradient-legend"><span>{colourScale.lowLabel}</span><i /><span>{colourScale.highLabel}</span></div>}
          <div className="server-map-legend-items">{colourScale.legendItems.map((item) => <span key={item.label}><i style={{ background: item.colour }} />{item.label}</span>)}</div>
          <small>{copy("perspectiveColours", { username: perspective.username })}</small>
        </div>}
      </div>}
      <svg
        ref={svgRef}
        viewBox={`${camera.x} ${camera.y} ${camera.width} ${camera.height}`}
        preserveAspectRatio="xMidYMid meet"
        onPointerDown={(event) => {
          const target = event.target as SVGElement;
          if (event.button !== 0 || target.closest(".server-layout-handle, .server-map-reading-book") || (event.pointerType === "mouse" && target.closest(layoutEditing ? ".server-map-container, .server-map-book, .server-map-shelf, .server-map-bookcase" : ".server-map-container, .server-map-book"))) return;
          event.currentTarget.setPointerCapture(event.pointerId);
          pointersRef.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
          gestureMovedRef.current = false;
          if (pointersRef.current.size === 2) beginPinch();
          else dragRef.current = { pointerId: event.pointerId, x: event.clientX, y: event.clientY, camera };
        }}
        onPointerMove={(event) => {
          if (updateLayoutDrag(event)) return;
          if (pointersRef.current.has(event.pointerId)) pointersRef.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
          const pinch = pinchRef.current;
          const points = [...pointersRef.current.values()];
          if (pinch && points.length === 2) {
            const distance = Math.max(1, Math.hypot(points[1].x - points[0].x, points[1].y - points[0].y));
            const midpoint = { x: (points[0].x + points[1].x) / 2, y: (points[0].y + points[1].y) / 2 };
            const zoomed = zoomCamera(pinch.camera, pinch.distance / distance, pinch.anchor.x, pinch.anchor.y);
            const underFinger = pointInCamera(midpoint.x, midpoint.y, zoomed);
            setCamera({ ...zoomed, x: zoomed.x + pinch.anchor.x - underFinger.x, y: zoomed.y + pinch.anchor.y - underFinger.y });
            gestureMovedRef.current = true;
            return;
          }
          const drag = dragRef.current;
          const rect = svgRef.current?.getBoundingClientRect();
          if (!drag || !rect || drag.pointerId !== event.pointerId) return;
          if (Math.hypot(event.clientX - drag.x, event.clientY - drag.y) > 4) gestureMovedRef.current = true;
          setCamera({
            ...drag.camera,
            x: drag.camera.x - (event.clientX - drag.x) / rect.width * drag.camera.width,
            y: drag.camera.y - (event.clientY - drag.y) / rect.height * drag.camera.height,
          });
        }}
        onPointerUp={(event) => {
          if (finishLayoutDrag(event)) return;
          pointersRef.current.delete(event.pointerId);
          pinchRef.current = null;
          dragRef.current = null;
          window.setTimeout(() => { gestureMovedRef.current = false; }, 0);
        }}
        onPointerCancel={(event) => {
          if (finishLayoutDrag(event)) return;
          pointersRef.current.delete(event.pointerId);
          pinchRef.current = null;
          dragRef.current = null;
          gestureMovedRef.current = false;
        }}
        onClick={(event) => {
          if (gestureMovedRef.current) return;
          const target = event.target as SVGElement;
          if (!target.closest(".server-map-container, .server-map-book, .server-map-reading-book, .server-map-shelf, .server-map-bookcase, .server-layout-handle")) {
            if (layoutEditing) setLayoutSelection(null);
            else setSelection(null);
          }
        }}
      >
        <rect className="server-map-world" x={camera.x} y={camera.y} width={camera.width} height={camera.height} />
        {geometry.bookcases.map((bookcase) => <g key={bookcase.bookcaseId}>
          <rect className={`server-map-bookcase ${layoutSelection?.kind === "BOOKCASE" && layoutSelection.id === bookcase.bookcaseId ? "layout-selected" : ""}`} x={bookcase.x} y={bookcase.y} width={bookcase.width} height={bookcase.height} rx=".5" onClick={(event) => { if (!layoutEditing) return; event.stopPropagation(); setLayoutSelection({ kind: "BOOKCASE", id: bookcase.bookcaseId }); }} />
          {geometry.shelves.filter((shelf) => shelf.bookcaseId === bookcase.bookcaseId).map((shelf) =>
            <rect key={shelf.shelfId} className={`server-map-shelf ${layoutSelection?.kind === "SHELF" && layoutSelection.id === shelf.shelfId ? "layout-selected" : ""}`} x={shelf.x} y={shelf.y} width={shelf.width} height={shelf.height} onClick={(event) => { if (!layoutEditing) return; event.stopPropagation(); setLayoutSelection({ kind: "SHELF", id: shelf.shelfId }); }} />)}
        </g>)}
        {[...geometry.containers].sort((a, b) => a.layer.localeCompare(b.layer)
          || Number(raisedRows.has(a.containerId)) - Number(raisedRows.has(b.containerId))).map((container) => {
          const selected = selection?.kind === "CONTAINER" && selection.containerId === container.containerId;
          const containerBooks = booksByContainer.get(container.containerId) ?? [];
          const segments = proportionalBookSegments(
            container,
            containerBooks,
            visualDefaults,
            physical,
          ).filter(({ book }) => !outside(book));
          const gapPositions = rearrangement?.gaps.find((gap) => gap.container_id === container.containerId)?.positions ?? [];
          const activeBook = mapData.books.find((book) => book.id === (rearrangement?.next_active_book_id ?? moveBookId)) ?? null;
          const rearrangementSlots = rearranging && moveBookId
            ? proportionalRearrangementSlots(container, containerBooks, gapPositions, activeBook, visualDefaults, physical)
            : [];
          const warning = geometryWarnings.get(container.containerId);
          return <g key={container.containerId} className={`server-map-container ${selected ? "selected" : ""} ${layoutSelection?.kind === "CONTAINER" && layoutSelection.id === container.containerId ? "layout-selected" : ""} ${rearranging ? "rearranging" : ""} ${warning ? "geometry-warning" : ""}`} onClick={(event) => { event.stopPropagation(); if (gestureMovedRef.current) return; if (layoutEditing) setLayoutSelection({ kind: "CONTAINER", id: container.containerId }); else if (rearranging && moveBookId && (!rearrangement || !rearrangement.complete)) { const count = (booksByContainer.get(container.containerId) ?? []).length; void previewDestination(container.containerId, String(count + 1)); } else if (!rearranging && inspectionMode === "CONTAINER") setSelection({ kind: "CONTAINER", containerId: container.containerId }); }}>
            {warning && <title>{warning}</title>}
            <rect x={container.x} y={container.y} width={container.width} height={container.height} rx=".2"
              style={raisedRows.has(container.containerId) ? { fill: "none", pointerEvents: "none" } : undefined} />
            {(rearranging && moveBookId ? rearrangementSlots.filter((slot) => slot.book).map((slot) => ({ ...slot, book: slot.book! })) : segments).map((segment) => <rect
              key={segment.book.id}
              className={`server-map-book ${selection?.kind === "BOOK" && selection.book.id === segment.book.id ? "selected" : ""}`}
              style={{ "--map-book-colour": colourScale.colour(segment.book) } as CSSProperties}
              x={segment.x} y={segment.y} width={segment.width} height={segment.height}
              onClick={(event) => { event.stopPropagation(); if (gestureMovedRef.current) return; if (layoutEditing) setLayoutSelection({ kind: "CONTAINER", id: container.containerId }); else if (rearranging) { if (!moveBookId) selectMoveBook(segment.book.id); else if (!rearrangement?.complete) void previewDestination(container.containerId, String(segment.book.position)); } else setSelection(inspectionMode === "BOOK" ? { kind: "BOOK", book: segment.book } : { kind: "CONTAINER", containerId: container.containerId }); }}
            ><title>{segment.book.title} — {segment.book.author} · {colourScale.detail(segment.book)}</title></rect>)}
            {rearrangementSlots.filter((slot) => !slot.book).map((slot) => <rect
              key={`${container.containerId}-target-${slot.position}`}
              className={`server-map-rearrangement-target ${slot.isEndTarget ? "end" : "gap"}`}
              x={slot.x} y={slot.y} width={slot.width} height={slot.height}
              onClick={(event) => { event.stopPropagation(); if (!rearrangement?.complete) void previewDestination(container.containerId, String(slot.position)); }}
            ><title>{slot.isEndTarget ? `New end position ${slot.position}` : `Empty position ${slot.position}`}</title></rect>)}
            {warning && <rect className="server-map-geometry-warning-overlay" x={container.x} y={container.y} width={container.width} height={container.height} rx=".2"><title>{warning}</title></rect>}
          </g>;
        })}
        {data.layout.outside_areas.map((area) => <g key={area.area_kind} className={`server-map-outside ${area.area_kind.toLowerCase()}`}>
          <rect x={area.x_mm} y={-area.y_mm - area.height_mm} width={area.width_mm} height={area.height_mm} rx="2" />
          <text x={area.x_mm + area.width_mm / 2} y={-area.y_mm - area.height_mm / 2}>{copy(area.area_kind === "READING" ? "reading" : "onLoan")}</text>
          {moveActiveCopiesOutside && (() => {
            const activeBooks = mapData.books.filter((book) => area.area_kind === "LOANED"
              ? loanedBookIds.has(book.id)
              : activeBookIds.has(book.id) && !loanedBookIds.has(book.id));
            const columns = Math.max(1, Math.ceil(Math.sqrt(activeBooks.length * area.width_mm / Math.max(1, area.height_mm))));
            const rows = Math.max(1, Math.ceil(activeBooks.length / columns));
            const cellWidth = area.width_mm / columns;
            const cellHeight = area.height_mm / rows;
            return activeBooks.map((book, index) => {
              const width = cellWidth * .62;
              const height = Math.min(cellHeight * .62, width * .72);
              const x = area.x_mm + (index % columns) * cellWidth + (cellWidth - width) / 2;
              const y = -area.y_mm - area.height_mm + Math.floor(index / columns) * cellHeight + (cellHeight - height) / 2;
              const colour = colourScale.colour(book);
              return <g key={book.id} className={`server-map-reading-book physically-active ${area.area_kind === "LOANED" ? "on-loan" : ""} ${selection?.kind === "BOOK" && selection.book.id === book.id ? "selected" : ""}`} onClick={(event) => { event.stopPropagation(); setInspectionMode("BOOK"); setSelection({ kind: "BOOK", book }); }}>
                <path style={{ "--map-book-colour": colour } as CSSProperties} d={`M ${x + width / 2} ${y + height * .18} Q ${x + width * .27} ${y} ${x} ${y + height * .12} L ${x} ${y + height} Q ${x + width * .27} ${y + height * .82} ${x + width / 2} ${y + height} Z`} />
                <path style={{ "--map-book-colour": colour } as CSSProperties} d={`M ${x + width / 2} ${y + height * .18} Q ${x + width * .73} ${y} ${x + width} ${y + height * .12} L ${x + width} ${y + height} Q ${x + width * .73} ${y + height * .82} ${x + width / 2} ${y + height} Z`} />
                <title>{book.title} — {book.author} · {colourScale.detail(book)} · {copy(area.area_kind === "LOANED" ? "physicalCopyOnLoan" : "physicalCopyReading")}</title>
              </g>;
            });
          })()}
        </g>)}
        {layoutEditing && layoutSelectionRect && <g className="server-layout-selection">
          <rect className="server-layout-selection-outline" x={layoutSelectionRect.x} y={layoutSelectionRect.y} width={layoutSelectionRect.width} height={layoutSelectionRect.height} />
          {layoutMoveAllowed && <circle className="server-layout-handle move" cx={layoutSelectionRect.x + layoutSelectionRect.width / 2} cy={layoutSelectionRect.y + layoutSelectionRect.height / 2} r={handleSize * .55} onPointerDown={(event) => beginLayoutDrag(event, "MOVE")}><title>{copy("dragObject")}</title></circle>}
          {layoutResizeAllowed && <rect className="server-layout-handle resize" x={layoutSelectionRect.x + layoutSelectionRect.width - handleSize / 2} y={layoutSelectionRect.y - handleSize / 2} width={handleSize} height={handleSize} rx={handleSize * .18} onPointerDown={(event) => beginLayoutDrag(event, "RESIZE")}><title>{copy("resizeObject")}</title></rect>}
        </g>}
      </svg>
      <div className="server-map-controls" aria-label={copy("cameraControls")}>
        <button type="button" title={copy("resetView")} onClick={reset}><RotateCcw size={17} /></button>
        <button type="button" title={copy("zoomIn")} onClick={() => setCamera((value) => zoomCamera(value, .8))}><Plus size={17} /></button>
        <button type="button" title={copy("zoomOut")} onClick={() => setCamera((value) => zoomCamera(value, 1.25))}><Minus size={17} /></button>
      </div>
    </div>
    {layoutEditing && layoutDraft && <GeometryDialog
      key={layoutEditorEpoch}
      libraryId={libraryId}
      data={{ ...data, layout: layoutDraft }}
      locale={locale}
      baselineLayout={data.layout}
      presentation="PANEL"
      collapsed={layoutPanelCollapsed}
      onToggleCollapsed={() => setLayoutPanelCollapsed((value) => !value)}
      initialSelection={layoutSelection}
      onSelectionChange={setLayoutSelection}
      onDraftChange={acceptEditorDraft}
      onClose={cancelLayoutEditing}
      onSaved={(value) => {
        setData(value);
        setError(null);
        cancelLayoutEditing();
        setCameraReady(false);
      }}
      onError={(value) => setError(value)}
    />}
    {rearranging && <aside className={`server-rearrangement-panel ${rearrangementPanelCollapsed ? "collapsed" : ""}`}>
      <header><div><p className="server-card-eyebrow">{copy("draftMovement")}</p><h4>{moveBookId ? (mapData.books.find((book) => book.id === (rearrangement?.next_active_book_id ?? moveBookId))?.title ?? copy("chooseBook")) : copy("chooseBookMap")}</h4></div><span><button type="button" onClick={() => setRearrangementPanelCollapsed((value) => !value)} title={copy(rearrangementPanelCollapsed ? "expandDraft" : "collapseDraft")}>{rearrangementPanelCollapsed ? <ChevronDown size={17} /> : <ChevronUp size={17} />} {copy(rearrangementPanelCollapsed ? "expand" : "collapse")}</button><button type="button" onClick={cancelRearrangement}><X size={17} /> {copy("cancelDraft")}</button></span></header>
      {!rearrangementPanelCollapsed && <>
      <div className="server-rearrangement-modes"><label>{copy("oldPosition")}<select disabled={moveSteps.length > 0 || newPositionMode === "SWAP"} value={newPositionMode === "SWAP" ? "LEAVE_GAP" : oldPositionMode} onChange={(event) => setOldPositionMode(event.target.value as "COLLAPSE" | "LEAVE_GAP")}><option value="COLLAPSE">{copy("collapsePosition")}</option><option value="LEAVE_GAP">{copy("leaveGap")}</option></select></label><label>{copy("newPosition")}<select disabled={moveSteps.length > 0} value={newPositionMode} onChange={(event) => { const value = event.target.value as "SQUEEZE" | "SWAP" | "CONTINUE"; setNewPositionMode(value); if (value === "SWAP") setOldPositionMode("LEAVE_GAP"); }}><option value="SQUEEZE">{copy("squeeze")}</option><option value="SWAP">{copy("swap")}</option><option value="CONTINUE">{copy("continue")}</option></select></label></div>
      <label className="server-rearrangement-release"><input type="checkbox" disabled={moveSteps.length > 0} checked={releaseShelfSpace} onChange={(event) => setReleaseShelfSpace(event.target.checked)} /> {copy("releaseSpace")}</label>
      <div className="server-rearrangement-destination"><label>{copy("book")}<select disabled={moveSteps.length > 0} value={moveBookId} onChange={(event) => selectMoveBook(event.target.value)}><option value="">{copy("chooseMapHere")}</option>{mapData.books.filter((book) => book.container_id && book.position).map((book) => <option key={book.id} value={book.id}>{book.title} — {book.author}</option>)}</select></label><label>{copy("destinationContainer")}<select value={destinationContainer} onChange={(event) => setDestinationContainer(event.target.value)}><option value="">{copy("chooseMapHere")}</option>{data.bookcases.flatMap((bookcase) => bookcase.shelves.flatMap((shelf) => shelf.containers.map((container) => <option key={container.id} value={container.id}>{bookcase.name} · {copy("shelf")} {shelf.shelf_number} · {copy(container.layer === "BACKGROUND" ? "background" : "foreground")} {copy(container.container_type === "ROW" ? "row" : "pile")} {container.container_number}</option>)))}</select></label><label>{copy("position")}<input type="number" min="1" value={destinationPosition} onChange={(event) => setDestinationPosition(event.target.value)} /></label><button type="button" disabled={rearrangementBusy || !moveBookId || !destinationContainer || !destinationPosition || Boolean(rearrangement?.complete)} onClick={() => void previewDestination()}><Move size={16} /> {copy("previewDestination")}</button></div>
      {rearrangementError && <div className="server-message error">{rearrangementError}</div>}
      {rearrangement && <div className="server-rearrangement-summary">{(rearrangement.movement_message_groups?.length ? rearrangement.movement_message_groups : rearrangement.movement_groups).map((group, index) => <section key={index}><b>{copy("moveNumber", { number: index + 1 })}</b><ul>{group.map((line, lineIndex) => <li key={lineIndex}>{typeof line === "string" ? line : rearrangementMessageLabel(line, data, copy)}</li>)}</ul></section>)}{(rearrangement.warning_messages?.length ? rearrangement.warning_messages.map((message) => rearrangementMessageLabel(message, data, copy)) : rearrangement.warnings).map((warning, index) => <p key={`${index}-${warning}`}>{warning}</p>)}{!rearrangement.valid_to_apply && rearrangement.complete && !rearrangement.gaps.length && !rearrangement.geometry_errors.length && <p>{copy("unchangedDraft")}</p>}</div>}
      <footer><button type="button" disabled={rearrangementBusy || (!moveSteps.length && !completedMoves.length)} onClick={() => void undoLast()}><Undo2 size={16} /> {copy("undo")}</button><button type="button" disabled={rearrangementBusy || !rearrangement?.complete || !moveBookId} onClick={addAnotherMove}><Plus size={16} /> {copy("addMove")}</button><button className="confirm" type="button" disabled={rearrangementBusy || !rearrangement?.valid_to_apply || (!moveBookId && !completedMoves.length)} onClick={() => void applyRearrangement()}><Check size={16} /> {copy("apply")}</button></footer>
      </>}
    </aside>}
    {selection && <aside ref={inspectorRef} className="server-map-inspector">
      <button type="button" className="server-map-inspector-close" onClick={() => setSelection(null)} title={copy("clearSelection")}><X size={17} /></button>
      {selection.kind === "BOOK" ? <><p className="server-card-eyebrow">{copy("selectedBook")}</p><h4>{selection.book.title}</h4><p>{selection.book.author}</p><small>{selection.book.page_count ? copy("pages", { count: selection.book.page_count }) : copy("unknownPages", { count: Math.round(meanPages) })}</small></> : <><p className="server-card-eyebrow">{copy("selectedContainer")}</p><h4>{copy(selectedBooks.length === 1 ? "bookCount" : "booksCount", { count: selectedBooks.length })}</h4><ol>{selectedBooks.sort((a, b) => (a.position ?? 0) - (b.position ?? 0)).map((book) => <li key={book.id}><button type="button" onClick={() => { setInspectionMode("BOOK"); setSelection({ kind: "BOOK", book }); }}>{book.title}<small>{book.author}</small></button></li>)}</ol></>}
      <div><span className="server-map-inspector-actions">{selectedContainer && <button type="button" onClick={() => focus(selectedContainer)}><Focus size={16} /> {copy("focusContainer")}</button>}{selection.kind === "BOOK" && <button type="button" onClick={() => void showDetails(selection.book)} disabled={detailsBusy}><Eye size={16} /> {copy(detailsBusy ? "loadingDetails" : "completeInformation")}</button>}
        <button type="button" onClick={() => onCatalogue({
          kind: selection.kind, id: selection.kind === "BOOK" ? selection.book.id : selection.containerId,
        })}><BookOpen size={16} /> {copy("catalogue")}</button>
      </span><span><Move size={15} /> {copy("readOnlyInspection")}</span></div>
    </aside>}
    {details && <BookDetails libraryId={libraryId} book={details} location={retainedLocationLabel(data, details.id, copy)} reading={detailsReading} perspectiveName={perspective?.username} reviews={detailsReviews} loans={detailsLoans} locale={locale} onClose={() => setDetails(null)} onEdit={null} />}
  </section>;
}
