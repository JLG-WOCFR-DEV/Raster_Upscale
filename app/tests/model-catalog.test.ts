import { describe, expect, it } from "vitest";

import {
  assetStateLabel,
  declaredAssetBytes,
  modelStatus,
  verifiableAssets,
  verificationStateLabel,
  visibleModels,
} from "../src/models/catalog";
import type { ModelCatalogItem } from "../src/models/types";

function model(overrides: Partial<ModelCatalogItem> = {}): ModelCatalogItem {
  return {
    id: "demo",
    displayName: "Demo local",
    status: "experimental",
    adapter: "external",
    appSupported: true,
    modelContract: {
      family: "diffusion-mlx",
      domains: ["photo"],
      nativeScales: [2, 4],
      arbitraryTargetSize: true,
      channels: { input: ["rgb"], output: ["rgb"], alpha: "passthrough" },
      tiling: { pixel: false, latent: false, vae: true },
      controls: [],
    },
    runtimeContract: {
      id: "demo-runtime",
      framework: "mlx",
      execution: "external-persistent",
      providers: [{ id: "mlx-metal", device: "mlx", dtypes: ["fp16"] }],
      conversion: { mode: "load-time", format: "mlx-module", cacheable: true },
      cache: { mode: "hybrid", scope: "session", keyFields: ["weights"] },
    },
    runtimeAvailable: true,
    runtimeDetail: "MLX prêt",
    readiness: {
      schemaVersion: 1,
      modelId: "demo",
      conditions: ["installed", "verified", "runtime-ready"],
      installed: true,
      verified: true,
      runtimeReady: true,
      runtimeAvailable: true,
      runtimeDetail: "MLX prêt",
      licenseResolved: true,
      assets: [],
      licenses: {
        code: [],
        weights: [],
        baseModels: [],
        vae: [],
        tokenizer: [],
        data: [],
        other: [],
      },
      storage: {
        cacheRoot: "/tmp/models",
        cacheSizeBytes: 0,
        freeSpaceBytes: 10,
        requiredDownloadBytes: 0,
        fitsAvailableSpace: true,
      },
    },
    ...overrides,
  };
}

describe("model catalog presentation", () => {
  it("separates app engines from the wider lab catalog and searches domains", () => {
    const appModel = model();
    const labModel = model({ id: "research", displayName: "Research", appSupported: false });

    expect(visibleModels([appModel, labModel], "app", "photo")).toEqual([appModel]);
    expect(visibleModels([appModel, labModel], "lab", "research")).toEqual([labModel]);
  });

  it("prioritizes integrity and licence blockers in status copy", () => {
    expect(modelStatus(model())).toEqual({ label: "Prêt (runtime)", tone: "success" });
    expect(modelStatus(model({ id: "lanczos", displayName: "Lanczos" }))).toEqual({
      label: "Inclus, aucun téléchargement",
      tone: "success",
    });
    expect(modelStatus(model({ appSupported: false }))).toEqual({
      label: "Prêt dans le Lab",
      tone: "success",
    });
    expect(
      modelStatus(
        model({
          readiness: {
            ...model().readiness,
            runtimeReady: false,
            verified: false,
            assets: [
              {
                id: "weights",
                role: "checkpoint",
                required: true,
                state: "corrupt",
                source: "fixture",
                revision: null,
                sha256: "a".repeat(64),
                filename: "weights.safetensors",
                sizeBytes: 4,
                installedSizeBytes: 4,
                serialization: "safetensors",
                trust: "preferred",
                license: "Apache-2.0",
                licenseUrl: null,
                licenseStatus: "resolved",
                redistributable: true,
                commercialUse: true,
                verificationBasis: null,
                reason: "hash mismatch",
              },
            ],
          },
        }),
      ),
    ).toEqual({ label: "À réparer", tone: "failure" });
    expect(assetStateLabel("installed-unverified")).toBe("Installé · à vérifier");
    expect(verificationStateLabel("corrupt")).toBe("Empreinte invalide");
  });

  it("totals only fully declared required asset sizes", () => {
    const fixture = model();
    const asset = {
      id: "weights",
      role: "checkpoint",
      required: true,
      state: "missing" as const,
      source: "fixture",
      revision: null,
      sha256: null,
      filename: null,
      sizeBytes: 42,
      installedSizeBytes: null,
      serialization: "safetensors",
      trust: "preferred" as const,
      license: "Apache-2.0",
      licenseUrl: null,
      licenseStatus: "resolved" as const,
      redistributable: true,
      commercialUse: true,
      verificationBasis: null,
      reason: null,
    };

    expect(
      declaredAssetBytes(model({ readiness: { ...fixture.readiness, assets: [asset] } })),
    ).toBe(42);
    expect(
      declaredAssetBytes(
        model({
          readiness: {
            ...fixture.readiness,
            assets: [{ ...asset, sizeBytes: null }],
          },
        }),
      ),
    ).toBeNull();
    expect(verifiableAssets(model({ readiness: { ...fixture.readiness, assets: [asset] } }))).toBe(
      0,
    );
    expect(
      verifiableAssets(
        model({
          readiness: {
            ...fixture.readiness,
            assets: [{ ...asset, filename: "weights.safetensors", sha256: "a".repeat(64) }],
          },
        }),
      ),
    ).toBe(1);
  });
});
