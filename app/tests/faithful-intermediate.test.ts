import { describe, expect, it } from "vitest";

import {
  comparisonRecipeLabel,
  expandFaithfulIntermediateVariants,
  FAITHFUL_INTERMEDIATE_RUN_SUFFIX,
  inventionAllowedLabel,
  isFaithfulIntermediateVariant,
  twoPassResultCopy,
  verifiedFaithfulIntermediate,
  verifiedSha256,
} from "../src/upscale/faithfulIntermediate";
import type { UpscaleResult, UpscaleVariant } from "../src/upscale/types";
import { appendUpscaleVariant } from "../src/upscale/variantHistory";
import { storedVariantComparison } from "../src/upscale/variantPersistence";

const HASH = "a".repeat(64);

function result(overrides: Partial<UpscaleResult>): UpscaleResult {
  return {
    runId: "run-1",
    runDirectory: "/proofs/run-1",
    outputPath: "/out/photo.png",
    jobJournal: "/proofs/run-1/job.json",
    status: "succeeded",
    scale: 2,
    durationMs: 1_200,
    reproducibilityStatus: "verified",
    qualityMetrics: { reference_psnr_db: 31 },
    runtime: {
      status: "ready",
      runtimeId: "mlx",
      framework: "MLX",
      provider: "mlx",
      device: "mlx",
      dtype: "fp16",
    },
    outputFormat: "png",
    outputWidth: 320,
    outputHeight: 240,
    outputSizeBytes: 48_000,
    conflictAction: "use",
    deliveryVerificationStatus: "verified",
    engineId: "mflux-seedvr2-3b",
    intent: "creative-experimental",
    domain: "photo",
    ...overrides,
  };
}

function variant(overrides: Partial<UpscaleResult> = {}): UpscaleVariant {
  const next = result(overrides);
  return {
    previewUrl: `asset://localhost/${next.runId}.png`,
    result: next,
  };
}

function photo(runId: string): UpscaleVariant {
  return variant({
    runId,
    runDirectory: `/proofs/${runId}`,
    outputPath: `/out/${runId}.png`,
    faithfulIntermediate: {
      path: `/proofs/${runId}/artifacts/faithful-intermediate.png`,
      sha256: HASH,
      width: 320,
      height: 240,
      sizeBytes: 12_000,
    },
  });
}

describe("expandFaithfulIntermediateVariants", () => {
  it("injects the hashed Lanczos intermediate before Photo IA", () => {
    const panes = expandFaithfulIntermediateVariants([photo("photo-1")]);
    expect(panes).toHaveLength(2);
    expect(isFaithfulIntermediateVariant(panes[0]!)).toBe(true);
    expect(panes[0]?.result.runId).toBe(`photo-1${FAITHFUL_INTERMEDIATE_RUN_SUFFIX}`);
    expect(panes[0]?.result.engineId).toBe("lanczos");
    expect(panes[0]?.result.durationMs).toBe(0);
    expect(comparisonRecipeLabel(panes[0]!)).toBe("Fidèle (intermédiaire)");
    expect(comparisonRecipeLabel(panes[1]!)).toBe("Créatif IA");
  });

  it("refuses a divergent hash or mismatched geometry instead of inventing a pane", () => {
    expect(
      expandFaithfulIntermediateVariants([
        variant({
          faithfulIntermediate: {
            path: "/proofs/run-1/artifacts/faithful-intermediate.png",
            sha256: "b".repeat(63),
            width: 320,
            height: 240,
            sizeBytes: 12_000,
          },
        }),
      ]),
    ).toHaveLength(1);
    expect(
      expandFaithfulIntermediateVariants([
        variant({
          faithfulIntermediate: {
            path: "/proofs/run-1/artifacts/faithful-intermediate.png",
            sha256: HASH,
            width: 321,
            height: 240,
            sizeBytes: 12_000,
          },
        }),
      ]),
    ).toHaveLength(1);
  });

  it("does not invent a pane for a faithful-only run", () => {
    const panes = expandFaithfulIntermediateVariants([
      variant({
        engineId: "lanczos",
        intent: "faithful",
        faithfulIntermediate: {
          path: "/proofs/run-1/artifacts/faithful-intermediate.png",
          sha256: HASH,
          width: 320,
          height: 240,
          sizeBytes: 12_000,
        },
      }),
    ]);
    expect(panes).toHaveLength(1);
    expect(isFaithfulIntermediateVariant(panes[0]!)).toBe(false);
    expect(comparisonRecipeLabel(panes[0]!)).toBe("Fidèle");
  });

  it("keeps the four newest panes when creative pairs would overflow", () => {
    const panes = expandFaithfulIntermediateVariants([photo("one"), photo("two"), photo("three")]);
    expect(panes.map(({ result }) => result.runId)).toEqual([
      `two${FAITHFUL_INTERMEDIATE_RUN_SUFFIX}`,
      "two",
      `three${FAITHFUL_INTERMEDIATE_RUN_SUFFIX}`,
      "three",
    ]);
  });
});

describe("persistence of creative pairs", () => {
  it("stores the Photo IA run only, not the synthetic intermediate pane", () => {
    const expanded = expandFaithfulIntermediateVariants([photo("photo-1")]);
    expect(appendUpscaleVariant([], expanded[0]!)).toEqual([]);
    const stored = storedVariantComparison(
      { path: "/images/source.png", fileName: "source.png", extension: "png", sizeBytes: 42 },
      expanded,
    );
    expect(stored?.runDirectories).toEqual(["/proofs/photo-1"]);
  });
});

describe("two-pass result summary", () => {
  it("names the conserved Lanczos intermediate after Photo IA", () => {
    const creative = photo("photo-1").result;
    expect(twoPassResultCopy(creative)).toBe("2 passes · intermédiaire fidèle conservé");
    expect(verifiedFaithfulIntermediate(creative)?.path).toBe(
      "/proofs/photo-1/artifacts/faithful-intermediate.png",
    );
    expect(inventionAllowedLabel(creative)).toBe("autorisée");
  });

  it("stays silent for a faithful-only run and refuses a truncated hash", () => {
    const faithful = variant({ engineId: "lanczos", intent: "faithful" }).result;
    expect(twoPassResultCopy(faithful)).toBeNull();
    expect(verifiedFaithfulIntermediate(faithful)).toBeNull();
    expect(inventionAllowedLabel(faithful)).toBe("non autorisée");
    expect(inventionAllowedLabel({ ...faithful, inventionAllowed: false })).toBe("non autorisée");
    expect(verifiedSha256("b".repeat(63))).toBeNull();
    expect(verifiedSha256(HASH)).toBe(HASH);
  });
});
