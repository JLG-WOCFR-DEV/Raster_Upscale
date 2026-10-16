import { describe, expect, it } from "vitest";

import {
  fitZoomPercent,
  inspectorArrowScroll,
  imagePixelAtPoint,
  intrinsicDisplaySize,
  navigatorRect,
  nextZoomStep,
  normalizedViewportCenter,
  relativeLuminance,
  scrollPositionForCenter,
} from "../src/upscale/imageInspector";

describe("image inspector geometry", () => {
  it("moves one image pixel with the arrows, ten with shift, and a wide step with option", () => {
    expect(inspectorArrowScroll(100, {})).toBe(1);
    expect(inspectorArrowScroll(200, {})).toBe(2);
    expect(inspectorArrowScroll(200, { shiftKey: true })).toBe(20);
    expect(inspectorArrowScroll(50, {})).toBe(1);
    expect(inspectorArrowScroll(100, { altKey: true })).toBe(40);
    expect(inspectorArrowScroll(100, { altKey: true, shiftKey: true })).toBe(160);
  });

  it("maps one image pixel to one logical CSS pixel at DPR 1 and 2", () => {
    expect(intrinsicDisplaySize({ width: 800, height: 600 }, 100, 1)).toEqual({
      width: 800,
      height: 600,
      physicalWidth: 800,
      physicalHeight: 600,
    });
    expect(intrinsicDisplaySize({ width: 800, height: 600 }, 100, 2)).toEqual({
      width: 800,
      height: 600,
      physicalWidth: 1600,
      physicalHeight: 1200,
    });
  });

  it("fits landscape and portrait images without changing their aspect ratio", () => {
    expect(fitZoomPercent({ width: 1000, height: 500 }, { width: 2000, height: 1000 })).toBe(50);
    expect(fitZoomPercent({ width: 1000, height: 500 }, { width: 500, height: 1000 })).toBe(50);
  });

  it("preserves the same normalized ROI when the rendered scale changes", () => {
    const center = normalizedViewportCenter({
      clientWidth: 400,
      clientHeight: 300,
      scrollWidth: 1600,
      scrollHeight: 1200,
      scrollLeft: 680,
      scrollTop: 450,
    });
    expect(center).toEqual({ x: 0.55, y: 0.5 });
    const restored = scrollPositionForCenter(center, {
      clientWidth: 400,
      clientHeight: 300,
      scrollWidth: 3200,
      scrollHeight: 2400,
      scrollLeft: 0,
      scrollTop: 0,
    });
    expect(restored.left).toBeCloseTo(1560);
    expect(restored.top).toBeCloseTo(1050);
  });

  it("moves through explicit zoom steps and bounds custom zoom", () => {
    expect(nextZoomStep(100, 1)).toBe(125);
    expect(nextZoomStep(100, -1)).toBe(75);
    expect(nextZoomStep(777, 1)).toBe(800);
    expect(nextZoomStep(25, -1)).toBe(10);
  });

  it("maps pointer coordinates and navigator bounds deterministically", () => {
    expect(
      imagePixelAtPoint({
        image: { left: 100, top: 50, width: 400, height: 200 },
        imageWidth: 800,
        imageHeight: 400,
        pointerX: 300,
        pointerY: 150,
      }),
    ).toEqual({ x: 400, y: 200 });
    expect(
      navigatorRect({
        clientWidth: 400,
        clientHeight: 300,
        scrollWidth: 1600,
        scrollHeight: 1200,
        scrollLeft: 800,
        scrollTop: 300,
      }),
    ).toEqual({ x: 0.5, y: 0.25, width: 0.25, height: 0.25 });
  });

  it("reports linear sRGB luminance", () => {
    expect(relativeLuminance(0, 0, 0)).toBe(0);
    expect(relativeLuminance(255, 255, 255)).toBe(1);
    expect(relativeLuminance(255, 0, 0)).toBeCloseTo(0.2126, 4);
  });
});
