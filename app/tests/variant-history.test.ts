import { describe, expect, it } from "vitest";

import type { UpscaleVariant } from "../src/upscale/types";
import { appendUpscaleVariant, MAX_UPSCALE_VARIANTS } from "../src/upscale/variantHistory";
import {
  parseStoredVariantComparison,
  storedVariantComparison,
} from "../src/upscale/variantPersistence";

function variant(runId: string): UpscaleVariant {
  return {
    previewUrl: `asset://localhost/${runId}.png`,
    result: { runId } as UpscaleVariant["result"],
  };
}

describe("appendUpscaleVariant", () => {
  it("keeps at most four ordered local variants", () => {
    const history = ["one", "two", "three", "four", "five"].reduce<UpscaleVariant[]>(
      (current, runId) => appendUpscaleVariant(current, variant(runId)),
      [],
    );

    expect(history).toHaveLength(MAX_UPSCALE_VARIANTS);
    expect(history.map(({ result }) => result.runId)).toEqual(["one", "two", "three", "four"]);
  });

  it("does not add the same completed run twice", () => {
    const first = variant("same-run");
    const history = appendUpscaleVariant(appendUpscaleVariant([], first), first);

    expect(history).toHaveLength(1);
  });

  it("refuses to persist a synthetic faithful-intermediate pane", () => {
    const history = appendUpscaleVariant([], {
      previewUrl: "asset://localhost/intermediate.png",
      result: {
        runId: "photo-1::faithful-intermediate",
        variantRole: "faithful-intermediate",
      } as UpscaleVariant["result"],
    });
    expect(history).toEqual([]);
  });
});

describe("durable variant comparison index", () => {
  it("stores only source identity and ordered proof directories", () => {
    const stored = storedVariantComparison(
      {
        path: "/images/source.png",
        fileName: "source.png",
        extension: "png",
        sizeBytes: 42,
      },
      [variant("one"), variant("two")].map((item) => ({
        ...item,
        result: { ...item.result, runDirectory: `/proofs/${item.result.runId}` },
      })),
    );

    expect(stored).toEqual({
      schemaVersion: 1,
      sourcePath: "/images/source.png",
      sourceFileName: "source.png",
      runDirectories: ["/proofs/one", "/proofs/two"],
      rois: [],
    });
  });

  it("restores bounded named ROIs without weakening the proof index", () => {
    const stored = parseStoredVariantComparison(
      JSON.stringify({
        schemaVersion: 1,
        sourcePath: "/images/source.png",
        sourceFileName: "source.png",
        runDirectories: ["/proofs/one", "/proofs/two"],
        rois: [
          {
            id: "fine-text",
            label: "Texte fin",
            centerX: 0.62,
            centerY: 0.41,
            zoom: 200,
          },
        ],
      }),
    );

    expect(stored?.rois).toEqual([
      {
        id: "fine-text",
        label: "Texte fin",
        centerX: 0.62,
        centerY: 0.41,
        zoom: 200,
      },
    ]);

    const invalidRois = parseStoredVariantComparison(
      JSON.stringify({
        schemaVersion: 1,
        sourcePath: "/images/source.png",
        sourceFileName: "source.png",
        runDirectories: ["/proofs/one"],
        rois: [{ id: "outside", label: "Hors image", centerX: 2, centerY: 0, zoom: 999 }],
      }),
    );
    expect(invalidRois?.rois).toEqual([]);
  });

  it("fails closed for malformed, duplicate or oversized proof indexes", () => {
    expect(parseStoredVariantComparison("not json")).toBeNull();
    expect(
      parseStoredVariantComparison(
        JSON.stringify({
          schemaVersion: 1,
          sourcePath: "/images/source.png",
          sourceFileName: "source.png",
          runDirectories: ["/proofs/one", "/proofs/one"],
        }),
      ),
    ).toBeNull();
    expect(
      parseStoredVariantComparison(
        JSON.stringify({
          schemaVersion: 1,
          sourcePath: "/images/source.png",
          sourceFileName: "source.png",
          runDirectories: ["1", "2", "3", "4", "5"],
        }),
      ),
    ).toBeNull();
  });
});
