import { describe, expect, it } from "vitest";

import {
  auditionSelectionSizes,
  centeredAuditionRoi,
  fitAuditionImage,
  moveAuditionRoi,
  resizeAuditionRoi,
  roiFromFittedPoint,
} from "../src/upscale/auditionSelection";

describe("audition ROI geometry", () => {
  it("offers bounded square sizes and centers the default zone", () => {
    expect(auditionSelectionSizes(900, 600)).toEqual([64, 128, 256, 512]);
    expect(auditionSelectionSizes(48, 80)).toEqual([48]);
    expect(centeredAuditionRoi(900, 600, 256)).toEqual({
      x: 322,
      y: 172,
      width: 256,
      height: 256,
    });
  });

  it("clamps direct and keyboard moves inside the source", () => {
    const roi = { x: 10, y: 20, width: 128, height: 128 };
    expect(moveAuditionRoi(roi, -4, 900, 640, 480)).toEqual({
      x: 0,
      y: 352,
      width: 128,
      height: 128,
    });
  });

  it("keeps the zone center when its size changes until an edge is reached", () => {
    expect(resizeAuditionRoi({ x: 300, y: 200, width: 128, height: 128 }, 256, 900, 600)).toEqual({
      x: 236,
      y: 136,
      width: 256,
      height: 256,
    });
  });

  it("maps a point in an object-fit contain image to source pixels", () => {
    const fit = fitAuditionImage(600, 600, 1200, 600);
    expect(fit).toEqual({ left: 0, top: 150, width: 600, height: 300, scale: 0.5 });
    expect(
      roiFromFittedPoint(
        { x: 0, y: 0, width: 100, height: 100 },
        310,
        310,
        { left: 10, top: 10 },
        fit,
        1200,
        600,
      ),
    ).toEqual({ x: 550, y: 250, width: 100, height: 100 });
  });
});
