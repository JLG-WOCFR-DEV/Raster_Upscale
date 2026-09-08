import { describe, expect, it } from "vitest";

import type { HistoryHandoff } from "../src/evidence/historyReplay";
import {
  errorMessage,
  initialHistorySurface,
  sourceFromSession,
} from "../src/upscale/historySurface";
import type { PreparedImage, UpscaleInspection, UpscaleResult } from "../src/upscale/types";

function sourceImage(): PreparedImage {
  return {
    path: "/images/affiche.png",
    fileName: "affiche.png",
    extension: "png",
    sizeBytes: 128,
    width: 100,
    height: 50,
  };
}

function result(): UpscaleResult {
  return {
    runId: "run-1",
    runDirectory: "/proofs/run-1",
    outputPath: "/out/affiche-upscaled-2x.png",
    jobJournal: "/proofs/run-1/job.json",
    status: "succeeded",
    scale: 2,
    durationMs: 12,
    reproducibilityStatus: "recorded",
    qualityMetrics: {},
    runtime: {
      status: "ready",
      runtimeId: "local",
      framework: null,
      provider: null,
      device: null,
      dtype: null,
    },
    outputFormat: "png",
    outputWidth: 200,
    outputHeight: 100,
    outputSizeBytes: 256,
    conflictAction: "use",
    deliveryVerificationStatus: "verified",
    engineId: "lanczos",
    intent: "faithful",
    domain: "document-text",
  };
}

function inspection(): UpscaleInspection {
  return {
    source: sourceImage(),
    outputRoot: "/out",
    result: result(),
  };
}

function handoff(action: HistoryHandoff["action"]): HistoryHandoff {
  return { requestId: "req-1", action, inspection: inspection() };
}

describe("history surface after a verified local treatment", () => {
  it("explains opaque failures without inventing a session", () => {
    expect(errorMessage(new Error("destination refusée"))).toBe("destination refusée");
    expect(errorMessage("espace insuffisant")).toBe("espace insuffisant");
    expect(errorMessage({ unexpected: true })).toBe(
      "Le traitement local a échoué sans détail exploitable.",
    );
  });

  it("keeps a failed session's source when one exists", () => {
    const image = {
      kind: "tauri" as const,
      image: sourceImage(),
      previewUrl: "asset://localhost/affiche.png",
    };
    expect(sourceFromSession({ status: "empty" })).toBeNull();
    expect(sourceFromSession({ status: "preparing" })).toBeNull();
    expect(sourceFromSession({ status: "ready", source: image })).toEqual(image);
    expect(sourceFromSession({ status: "failed", source: null, message: "x" })).toBeNull();
    expect(sourceFromSession({ status: "failed", source: image, message: "x" })).toEqual(image);
  });

  it("prepares again without auto-running, and reopens a verified result with its preset", () => {
    const imageUrl = (path: string) => `asset://localhost${path}`;

    expect(initialHistorySurface(null, imageUrl)).toEqual({
      notice: null,
      presetId: undefined,
      session: { status: "empty" },
      variants: [],
    });

    const prepared = initialHistorySurface(handoff("prepare-again"), imageUrl);
    expect(prepared.presetId).toBe("text-illustration");
    expect(prepared.session.status).toBe("ready");
    expect(prepared.variants).toEqual([]);
    expect(prepared.notice).toMatch(/lance le traitement manuellement/);

    const opened = initialHistorySurface(handoff("open-result"), imageUrl);
    expect(opened.presetId).toBe("text-illustration");
    expect(opened.session).toMatchObject({
      status: "succeeded",
      outputRoot: "/out",
      outputPreviewUrl: "asset://localhost/out/affiche-upscaled-2x.png",
    });
    expect(opened.variants).toHaveLength(1);
    expect(opened.notice).toMatch(/vérification de la source/);
  });
});
