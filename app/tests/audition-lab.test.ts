import { describe, expect, it } from "vitest";

import {
  auditionCacheHitCopy,
  auditionCandidateLabCopy,
  auditionRoiCopy,
  verifiedAuditionLab,
} from "../src/upscale/auditionLab";
import type { AuditionLabEvidence } from "../src/upscale/types";

const HASH = "a".repeat(64);

function evidence(overrides: Partial<AuditionLabEvidence> = {}): AuditionLabEvidence {
  return {
    planSha256: "f".repeat(64),
    sourceSha256: HASH,
    scale: 2,
    roi: { x: 8, y: 12, width: 32, height: 32 },
    crop: { x: 0, y: 0, width: 48, height: 48 },
    outputRoi: { x: 16, y: 24, width: 64, height: 64 },
    contextPixels: 16,
    cropCacheHit: true,
    cropSha256: "1".repeat(64),
    sourceRoiSha256: "2".repeat(64),
    candidates: [
      {
        candidateId: "candidate-1",
        label: "Fidèle",
        modelId: "lanczos",
        recipeSha256: "b".repeat(64),
        treatmentSha256: "c".repeat(64),
        status: "succeeded",
        cacheHit: true,
        runtimeId: "pillow-lanczos",
        device: "cpu",
        dtype: "uint8",
      },
      {
        candidateId: "candidate-2",
        label: "Net",
        modelId: "lanczos",
        recipeSha256: "d".repeat(64),
        treatmentSha256: "e".repeat(64),
        status: "succeeded",
        cacheHit: false,
      },
    ],
    ...overrides,
  };
}

describe("verifiedAuditionLab", () => {
  it("keeps hashed geometry and cache hits without inventing a score", () => {
    const lab = verifiedAuditionLab(evidence());
    expect(lab?.roi).toEqual({ x: 8, y: 12, width: 32, height: 32 });
    expect(auditionRoiCopy(lab!.roi)).toBe("8, 12 · 32 × 32 px source");
    expect(auditionCacheHitCopy(lab!.cropCacheHit)).toBe("cache");
    expect(auditionCandidateLabCopy(lab!.candidates[0]!)).toBe(
      "Fidèle · cache · pillow-lanczos · cpu · uint8",
    );
    expect(auditionCandidateLabCopy(lab!.candidates[1]!)).toBe("Netteté douce · recalculé");
  });

  it("refuses a truncated plan hash or an undersized ROI", () => {
    expect(verifiedAuditionLab(evidence({ planSha256: "f".repeat(63) }))).toBeNull();
    expect(
      verifiedAuditionLab(evidence({ roi: { x: 0, y: 0, width: 16, height: 32 } })),
    ).toBeNull();
  });
});
