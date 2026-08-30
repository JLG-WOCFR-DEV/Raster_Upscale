import { describe, expect, it } from "vitest";

import {
  captureComparisonRoi,
  comparisonRoiScrollPosition,
  parseNamedComparisonRois,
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
