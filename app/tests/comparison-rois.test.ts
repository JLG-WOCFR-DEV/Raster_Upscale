import { describe, expect, it } from "vitest";

import { moveAuditionRoi } from "../src/upscale/auditionSelection";
import {
  AUDITION_COMPARISON_ROI_ZOOM,
  captureComparisonRoi,
  comparisonRoiScrollPosition,
  DEFAULT_AUDITION_COMPARISON_ROI_LABEL,
  MAX_NAMED_COMPARISON_ROIS,
  namedComparisonRoiFromAudition,
  namedComparisonRoisForSource,
  parseNamedComparisonRois,
  retainAuditionComparisonRoi,
} from "../src/upscale/comparisonRois";

describe("named comparison ROIs", () => {
  it("captures a relative center and recalls it across viewport sizes", () => {
    const roi = captureComparisonRoi("fine-text", "  Texte fin  ", 200, {
      clientHeight: 400,
      clientWidth: 400,
      scrollHeight: 800,
      scrollLeft: 300,
      scrollTop: 200,
      scrollWidth: 1000,
    });

    expect(roi).toEqual({
      id: "fine-text",
      label: "Texte fin",
      centerX: 0.5,
      centerY: 0.5,
      zoom: 200,
    });
    expect(
      comparisonRoiScrollPosition(roi, {
        clientHeight: 450,
        clientWidth: 600,
        scrollHeight: 900,
        scrollLeft: 0,
        scrollTop: 0,
        scrollWidth: 1200,
      }),
    ).toEqual({ left: 300, top: 225 });
  });

  it("drops the annotation list when any ROI is unsafe", () => {
    expect(
      parseNamedComparisonRois([
        { id: "safe", label: "Centre", centerX: 0.5, centerY: 0.5, zoom: 200 },
        { id: "unsafe", label: "Hors image", centerX: -1, centerY: 0.5, zoom: 200 },
      ]),
    ).toEqual([]);
  });
});

describe("audition ROI retained as a named comparison zone", () => {
  it("maps a 32 px edge crop to a relative center at 1:1 zoom", () => {
    const edge = moveAuditionRoi({ x: 4, y: 4, width: 32, height: 32 }, -10, -10, 200, 120);
    expect(edge).toEqual({ x: 0, y: 0, width: 32, height: 32 });
    expect(
      namedComparisonRoiFromAudition({
        id: "edge-32",
        label: DEFAULT_AUDITION_COMPARISON_ROI_LABEL,
        roi: edge,
        sourceHeight: 120,
        sourceWidth: 200,
      }),
    ).toEqual({
      id: "edge-32",
      label: "Zone testée",
      centerX: 16 / 200,
      centerY: 16 / 120,
      zoom: AUDITION_COMPARISON_ROI_ZOOM,
    });
  });

  it("maps a 1024 px crop and the opposite edge", () => {
    expect(
      namedComparisonRoiFromAudition({
        id: "full-1024",
        label: "Zone testée",
        roi: { x: 0, y: 0, width: 1024, height: 1024 },
        sourceHeight: 1024,
        sourceWidth: 2048,
      }),
    ).toEqual({
      id: "full-1024",
      label: "Zone testée",
      centerX: 0.25,
      centerY: 0.5,
      zoom: 100,
    });
    const opposite = moveAuditionRoi(
      { x: 0, y: 0, width: 32, height: 32 },
      10_000,
      10_000,
      200,
      120,
    );
    expect(opposite).toEqual({ x: 168, y: 88, width: 32, height: 32 });
    expect(
      namedComparisonRoiFromAudition({
        id: "opposite-edge",
        label: "Zone testée",
        roi: opposite,
        sourceHeight: 120,
        sourceWidth: 200,
      }),
    ).toMatchObject({
      centerX: 184 / 200,
      centerY: 104 / 120,
      zoom: 100,
    });
  });

  it("defaults to Zone testée and never invents a cils label from the crop", () => {
    const retained = retainAuditionComparisonRoi([], {
      id: "audition-1",
      roi: { x: 48, y: 28, width: 64, height: 64 },
      sourceHeight: 120,
      sourceWidth: 160,
    });
    expect(retained).toMatchObject({
      status: "retained",
      roi: {
        id: "audition-1",
        label: "Zone testée",
        centerX: 0.5,
        centerY: 0.5,
        zoom: 100,
      },
    });
    expect(retained.status === "retained" ? retained.roi.label : "").not.toMatch(
      /cils|Fidèle|Net/i,
    );
  });

  it("rejects an undersized crop, a duplicate name, and a ninth zone", () => {
    expect(
      retainAuditionComparisonRoi([], {
        roi: { x: 0, y: 0, width: 31, height: 32 },
        sourceHeight: 120,
        sourceWidth: 160,
      }),
    ).toEqual({ status: "invalid" });
    const first = retainAuditionComparisonRoi([], {
      id: "one",
      label: "Zone testée",
      roi: { x: 0, y: 0, width: 32, height: 32 },
      sourceHeight: 120,
      sourceWidth: 160,
    });
    expect(first.status).toBe("retained");
    const current = first.status === "retained" ? first.rois : [];
    expect(
      retainAuditionComparisonRoi(current, {
        label: "zone testée",
        roi: { x: 40, y: 0, width: 32, height: 32 },
        sourceHeight: 120,
        sourceWidth: 160,
      }),
    ).toEqual({ status: "duplicate" });
    const full = Array.from({ length: MAX_NAMED_COMPARISON_ROIS }, (_, index) => ({
      id: `roi-${index}`,
      label: `Zone ${index + 1}`,
      centerX: 0.5,
      centerY: 0.5,
      zoom: 100,
    }));
    expect(
      retainAuditionComparisonRoi(full, {
        roi: { x: 0, y: 0, width: 32, height: 32 },
        sourceHeight: 120,
        sourceWidth: 160,
      }),
    ).toEqual({ status: "full" });
  });

  it("drops pending audition rois when the source path changes", () => {
    const pending = [
      {
        id: "pending",
        label: "Zone testée",
        centerX: 0.5,
        centerY: 0.5,
        zoom: 100,
      },
    ];
    expect(
      namedComparisonRoisForSource(
        "/mock/source/a.png",
        pending,
        "/mock/source/a.png",
        pending,
        "/mock/source/b.png",
      ),
    ).toEqual([]);
    expect(
      namedComparisonRoisForSource(
        "/mock/source/a.png",
        [{ id: "stored", label: "Ancienne", centerX: 0.2, centerY: 0.2, zoom: 200 }],
        "/mock/source/b.png",
        pending,
        "/mock/source/b.png",
      ),
    ).toEqual(pending);
  });
});
