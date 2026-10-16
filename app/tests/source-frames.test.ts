import { describe, expect, it } from "vitest";

import type { NamedComparisonRoi } from "../src/upscale/comparisonRois";
import {
  MAX_SOURCE_FRAMES,
  parseSourceFrames,
  rememberSourceFrame,
  sourceFrameRois,
} from "../src/upscale/sourceFrames";

function roi(id: string, label: string): NamedComparisonRoi {
  return { id, label, centerX: 0.25, centerY: 0.75, zoom: 200 };
}

describe("source frames", () => {
  it("keeps the zones of an earlier image after another source is remembered", () => {
    const first = rememberSourceFrame([], "/images/a.png", [roi("a", "Cils")]);
    const both = rememberSourceFrame(first, "/images/b.png", [roi("b", "Texte")]);
    expect(sourceFrameRois(both, "/images/a.png").map((item) => item.label)).toEqual(["Cils"]);
    expect(sourceFrameRois(both, "/images/b.png").map((item) => item.label)).toEqual(["Texte"]);
  });

  it("moves the updated image in front and drops the oldest past the cap", () => {
    let frames = rememberSourceFrame([], "/images/a.png", [roi("a", "A")]);
    for (let index = 1; index < MAX_SOURCE_FRAMES; index += 1) {
      frames = rememberSourceFrame(frames, `/images/${index}.png`, [
        roi(`id-${index}`, `Zone ${index}`),
      ]);
    }
    frames = rememberSourceFrame(frames, "/images/a.png", [roi("a", "A")]);
    expect(frames[0]?.sourcePath).toBe("/images/a.png");
    expect(frames).toHaveLength(MAX_SOURCE_FRAMES);
    frames = rememberSourceFrame(frames, "/images/new.png", [roi("new", "Nouvelle")]);
    expect(frames).toHaveLength(MAX_SOURCE_FRAMES);
    expect(sourceFrameRois(frames, "/images/1.png")).toEqual([]);
    expect(sourceFrameRois(frames, "/images/a.png")).toHaveLength(1);
  });

  it("forgets an image whose zones were all removed", () => {
    const frames = rememberSourceFrame(
      rememberSourceFrame([], "/images/a.png", [roi("a", "Cils")]),
      "/images/a.png",
      [],
    );
    expect(frames).toEqual([]);
  });

  it("rejects a damaged registry and a path with a control character", () => {
    expect(parseSourceFrames("{")).toEqual([]);
    expect(parseSourceFrames(JSON.stringify({ schemaVersion: 1, frames: [] }))).toEqual([]);
    const stored = JSON.stringify({
      schemaVersion: 1,
      frames: [{ sourcePath: "/images/a.png", rois: [roi("a", "Cils")] }],
    });
    expect(parseSourceFrames(stored)[0]?.rois[0]?.label).toBe("Cils");
    expect(rememberSourceFrame([], "/images/a.png\n", [roi("a", "Cils")])).toEqual([]);
  });
});
