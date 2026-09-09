import { describe, expect, it } from "vitest";

import {
  applyFormatToSelection,
  applyOverlayFlagToSelection,
  applySelectionCommand,
  emptyBatchSelection,
  formatSelectionState,
  hiddenSelectedCount,
  overlayTriState,
  pruneSelectionState,
  removeImagesByPath,
  selectionChangeAnnouncement,
  selectionCommandFromKeyboard,
  selectionCommandFromPointer,
  selectionValueSummary,
  visibleCheckboxState,
  type BatchSelectionState,
} from "../src/upscale/batchItemSelection";
import { itemEffectiveFormat, itemEffectiveScale } from "../src/upscale/batchItemIdentity";
import { moveBatchImage } from "../src/upscale/batchOrder";
import type { PreparedImage } from "../src/upscale/types";

const paths = ["/a.png", "/b.png", "/c.png", "/d.png"];

function image(fileName: string, itemId: string): PreparedImage {
  return {
    path: `/${fileName}`,
    fileName,
    extension: "png",
    sizeBytes: 1,
    itemId,
  };
}

const queue: PreparedImage[] = [
  image("a.png", "item-000001"),
  image("b.png", "item-000002"),
  image("c.png", "item-000003"),
];

function selectedOf(state: BatchSelectionState): string[] {
  return [...state.selected].sort();
}

describe("batch item multi-selection", () => {
  it("replaces the selection with a plain row click", () => {
    const seeded: BatchSelectionState = {
      selected: new Set(["/a.png", "/c.png"]),
      anchor: "/c.png",
      focus: "/c.png",
    };
    const next = applySelectionCommand(
      seeded,
      paths,
      selectionCommandFromPointer(
        "/b.png",
        { shiftKey: false, metaKey: false, ctrlKey: false },
        "row",
      ),
    );
    expect(selectedOf(next)).toEqual(["/b.png"]);
    expect(next.anchor).toBe("/b.png");
  });

  it("toggles only the clicked checkbox without clearing others", () => {
    const seeded: BatchSelectionState = {
      selected: new Set(["/a.png"]),
      anchor: "/a.png",
      focus: "/a.png",
    };
    const next = applySelectionCommand(
      seeded,
      paths,
      selectionCommandFromPointer(
        "/c.png",
        { shiftKey: false, metaKey: false, ctrlKey: false },
        "checkbox",
      ),
    );
    expect(selectedOf(next)).toEqual(["/a.png", "/c.png"]);
  });

  it("selects a visible range with shift-click", () => {
    const seeded: BatchSelectionState = {
      selected: new Set(["/a.png"]),
      anchor: "/a.png",
      focus: "/a.png",
    };
    const next = applySelectionCommand(
      seeded,
      paths,
      selectionCommandFromPointer(
        "/c.png",
        { shiftKey: true, metaKey: false, ctrlKey: false },
        "row",
      ),
    );
    expect(selectedOf(next)).toEqual(["/a.png", "/b.png", "/c.png"]);
  });

  it("keeps a hidden selection when selecting every visible path", () => {
    const seeded: BatchSelectionState = {
      selected: new Set(["/hidden.png"]),
      anchor: "/hidden.png",
      focus: "/hidden.png",
    };
    const next = applySelectionCommand(seeded, ["/a.png", "/c.png"], { type: "select-visible" });
    expect(selectedOf(next)).toEqual(["/a.png", "/c.png", "/hidden.png"]);
    expect(hiddenSelectedCount(next.selected, ["/a.png", "/c.png"])).toBe(1);
    expect(visibleCheckboxState(["/a.png", "/c.png"], next.selected)).toBe(true);
  });

  it("deselects only the visible paths", () => {
    const seeded: BatchSelectionState = {
      selected: new Set(["/a.png", "/hidden.png"]),
      anchor: "/a.png",
      focus: "/a.png",
    };
    const next = applySelectionCommand(seeded, ["/a.png"], { type: "deselect-visible" });
    expect(selectedOf(next)).toEqual(["/hidden.png"]);
  });

  it("extends the selection from the keyboard along the visible order", () => {
    let state = applySelectionCommand(emptyBatchSelection(), paths, {
      type: "click",
      path: "/b.png",
      additive: false,
      range: false,
    });
    state = applySelectionCommand(
      state,
      paths,
      selectionCommandFromKeyboard({
        key: "ArrowDown",
        shiftKey: true,
        metaKey: false,
        ctrlKey: false,
      })!,
    );
    expect(selectedOf(state)).toEqual(["/b.png", "/c.png"]);
    expect(state.focus).toBe("/c.png");
    expect(
      selectionCommandFromKeyboard({
        key: "a",
        shiftKey: false,
        metaKey: true,
        ctrlKey: false,
      }),
    ).toEqual({ type: "select-visible" });
    expect(
      selectionCommandFromKeyboard({
        key: "Escape",
        shiftKey: false,
        metaKey: false,
        ctrlKey: false,
      }),
    ).toEqual({ type: "deselect-all" });
  });

  it("applies format and geometry only to the selected paths", () => {
    const selected = new Set(["/a.png", "/c.png"]);
    const formats = applyFormatToSelection(new Map([["/b.png", "webp"]]), selected, "jpeg", "png");
    const geometry = applyOverlayFlagToSelection(new Set(["/b.png"]), selected, true);
    expect(formats.get("/a.png")).toBe("jpeg");
    expect(formats.get("/b.png")).toBe("webp");
    expect(formats.get("/c.png")).toBe("jpeg");
    expect(formats.has("/d.png")).toBe(false);
    expect([...geometry].sort()).toEqual(["/a.png", "/b.png", "/c.png"]);
  });

  it("reverts inheritance only on the selection", () => {
    const selected = new Set(["/a.png"]);
    const formats = applyFormatToSelection(
      new Map([
        ["/a.png", "jpeg"],
        ["/b.png", "webp"],
      ]),
      selected,
      null,
      "png",
    );
    const geometry = applyOverlayFlagToSelection(new Set(["/a.png", "/b.png"]), selected, false);
    expect(formats.has("/a.png")).toBe(false);
    expect(formats.get("/b.png")).toBe("webp");
    expect([...geometry]).toEqual(["/b.png"]);
  });

  it("does not invent overlays for unselected items when the batch defaults change", () => {
    const overlays = new Map([["/a.png", "jpeg" as const]]);
    const geometry = new Set(["/a.png"]);
    expect(itemEffectiveFormat("/b.png", "webp", overlays)).toBe("webp");
    expect(itemEffectiveFormat("/a.png", "webp", overlays)).toBe("jpeg");
    expect(itemEffectiveScale("/b.png", 4, geometry)).toBe(4);
    expect(itemEffectiveScale("/a.png", 4, geometry)).toBe(2);
    expect(applyFormatToSelection(overlays, new Set(), "tiff", "webp").get("/a.png")).toBe("jpeg");
  });

  it("keeps the same selected paths after a visual reorder", () => {
    const state: BatchSelectionState = {
      selected: new Set(["/b.png"]),
      anchor: "/b.png",
      focus: "/b.png",
    };
    const reordered = moveBatchImage(queue, "/b.png", "up");
    expect(reordered.map((image) => image.fileName)).toEqual(["b.png", "a.png", "c.png"]);
    const pruned = pruneSelectionState(state, new Set(reordered.map((image) => image.path)));
    expect(selectedOf(pruned)).toEqual(["/b.png"]);
    expect(pruned).toBe(state);
  });

  it("drops removed images from the selection without touching the others", () => {
    const selected = new Set(["/a.png", "/c.png"]);
    const remaining = removeImagesByPath(queue, selected);
    expect(remaining.map((image) => image.fileName)).toEqual(["b.png"]);
    const pruned = pruneSelectionState(
      { selected, anchor: "/a.png", focus: "/c.png" },
      new Set(remaining.map((image) => image.path)),
    );
    expect(selectedOf(pruned)).toEqual([]);
  });

  it("reports mixed values and the count of targeted images", () => {
    expect(overlayTriState(["/a.png", "/b.png"], new Set(["/a.png"]))).toBe("mixed");
    expect(formatSelectionState(["/a.png", "/b.png"], new Map([["/a.png", "jpeg"]]))).toEqual({
      kind: "mixed",
    });
    expect(
      selectionValueSummary({
        count: 2,
        geometry: "mixed",
        overlayScaleLabel: "4 ×",
        format: { kind: "override", format: "jpeg" },
        sharpening: "inherit",
        batchFormatLabel: "PNG",
      }),
    ).toBe("2 images visées · facteur mixte · JPEG");
    expect(
      selectionChangeAnnouncement({
        count: 3,
        overlayScaleLabel: "4 ×",
        format: "jpeg",
        batchFormatLabel: "PNG",
        sharpeningLabel: "Accentuer",
      }),
    ).toBe("3 images visées · JPEG");
    expect(
      selectionChangeAnnouncement({
        count: 3,
        inheritAll: true,
        overlayScaleLabel: "4 ×",
        batchFormatLabel: "PNG",
        sharpeningLabel: "Accentuer",
      }),
    ).toBe("3 images visées · héritage du lot");
  });

  it("marks the visible select-all checkbox mixed when the filter hides part of the selection", () => {
    const selected = new Set(["/a.png", "/d.png"]);
    expect(visibleCheckboxState(["/a.png", "/b.png"], selected)).toBe("mixed");
    expect(hiddenSelectedCount(selected, ["/a.png", "/b.png"])).toBe(1);
    expect(hiddenSelectedCount(new Set(["/a.png", "/hidden.png"]), ["/a.png"])).toBe(1);
  });
});
