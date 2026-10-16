import { describe, expect, it } from "vitest";

import type { MasterCrop, MasterCropRequest } from "../src/upscale/masterCrop";
import { masterCropsBelongToVariants } from "../src/upscale/masterCrop";
import {
  applyMasterCropPublication,
  createMasterCropSession,
  idleMasterCropPublication,
  masterCropContextKey,
  visibleMasterCropPublication,
  type MasterCropPublication,
  type MasterCropTransport,
} from "../src/upscale/masterCropSession";
import type { UpscaleVariant } from "../src/upscale/types";

function variant(
  outputPath: string,
  extra: Partial<UpscaleVariant["result"]> = {},
): UpscaleVariant {
  return {
    previewUrl: `asset://original/${outputPath}`,
    previewOptimized: true,
    previewWidth: 3_072,
    previewHeight: 2_304,
    previewSourceWidth: 8_000,
    previewSourceHeight: 6_000,
    result: {
      runId: `run-${outputPath}`,
      outputPath,
      outputWidth: 8_000,
      outputHeight: 6_000,
      ...extra,
    } as UpscaleVariant["result"],
  };
}

function crop(sourcePath: string, extra: Partial<MasterCrop> = {}): MasterCrop {
  return {
    cacheHit: false,
    cropHeight: 1_024,
    cropPath: `/cache/${sourcePath}`,
    cropWidth: 1_024,
    cropX: 3_488,
    cropY: 2_488,
    masterBitDepth: 16,
    masterColorSpace: "RGB",
    masterHasAlpha: false,
    masterHeight: 6_000,
    masterWidth: 8_000,
    previewBitDepth: 8,
    previewColorSpace: "RGB",
    previewHasAlpha: false,
    sourcePath,
    ...extra,
  };
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

function request(centerX = 0.5, centerY = 0.5): MasterCropRequest {
  return { centerX, centerY, width: 1_024, height: 1_024 };
}

function sessionHarness() {
  const publications: MasterCropPublication[] = [];
  const session = createMasterCropSession((publication) => {
    publications.push(publication);
  });
  const inspect = (
    variants: UpscaleVariant[],
    cropRequest: MasterCropRequest,
    cropTransport: MasterCropTransport,
    contextKey = "A",
  ) => session.inspect(variants, cropRequest, cropTransport, contextKey);
  const restore = (contextKey = "A") => session.restore(contextKey);
  return { inspect, publications, restore, session };
}

function transport(prepare: MasterCropTransport["prepare"]): MasterCropTransport {
  return {
    imageUrl: (path) => `asset://crop/${path}`,
    prepare,
  };
}

describe("master crop context identity", () => {
  it("keeps the same masters when only the preview URL changes", () => {
    const masters = [variant("/outputs/a.png"), variant("/outputs/b.png")];
    const withPreviewUrl = masters.map((item) => ({
      ...item,
      previewUrl: `asset://preview/${item.result.outputPath}`,
      previewPath: `/preview/${item.result.outputPath}`,
    }));
    expect(masterCropContextKey(withPreviewUrl)).toBe(masterCropContextKey(masters));
  });

  it("changes when run, path, hash, or order changes", () => {
    const a = variant("/outputs/a.png", { outputSha256: "aaa" });
    const b = variant("/outputs/b.png", { outputSha256: "bbb" });
    expect(masterCropContextKey([a, b])).not.toBe(masterCropContextKey([b, a]));
    expect(masterCropContextKey([a])).not.toBe(
      masterCropContextKey([variant("/outputs/a.png", { runId: "other", outputSha256: "aaa" })]),
    );
    expect(masterCropContextKey([a])).not.toBe(
      masterCropContextKey([variant("/outputs/a.png", { outputSha256: "other" })]),
    );
    expect(masterCropContextKey([a])).not.toBe(masterCropContextKey([b]));
  });

  it("does not invent a hash when the master has none", () => {
    expect(masterCropContextKey([variant("/outputs/a.png")])).toBe(
      "run-/outputs/a.png\0/outputs/a.png\0",
    );
  });
});

describe("master crop request session", () => {
  const variantsA = [variant("/outputs/a.png"), variant("/outputs/b.png")];
  const variantsB = [variant("/outputs/c.png"), variant("/outputs/d.png")];
  const cropsA = [crop("/outputs/a.png"), crop("/outputs/b.png")];
  const cropsB = [crop("/outputs/c.png"), crop("/outputs/d.png")];

  it("publishes preparing then ready for the current success", async () => {
    const { inspect, publications } = sessionHarness();
    const pending = deferred<MasterCrop[]>();
    const done = inspect(
      variantsA,
      request(),
      transport(async () => pending.promise),
    );
    expect(publications).toEqual([{ status: "preparing" }]);
    pending.resolve(cropsA);
    await done;
    expect(publications).toHaveLength(2);
    expect(publications[1]?.status).toBe("ready");
    if (publications[1]?.status !== "ready") throw new Error("expected ready");
    expect(publications[1].variants.map(({ result }) => result.outputPath)).toEqual([
      "/outputs/a.png",
      "/outputs/b.png",
    ]);
    expect(publications[1].variants.map(({ previewPath }) => previewPath)).toEqual([
      "/cache//outputs/a.png",
      "/cache//outputs/b.png",
    ]);
  });

  it("publishes preparing then failed for the current error", async () => {
    const { inspect, publications } = sessionHarness();
    const pending = deferred<MasterCrop[]>();
    const done = inspect(
      variantsA,
      request(),
      transport(async () => pending.promise),
    );
    pending.reject(new Error("extraction impossible"));
    await done;
    expect(publications).toEqual([
      { status: "preparing" },
      { status: "failed", message: "extraction impossible" },
    ]);
  });

  it("does not publish A into B after the context changes", async () => {
    const { inspect, publications, session } = sessionHarness();
    const pendingA = deferred<MasterCrop[]>();
    const inspectA = inspect(
      variantsA,
      request(),
      transport(async () => pendingA.promise),
      "A",
    );
    session.invalidate();
    publications.length = 0;
    const pendingB = deferred<MasterCrop[]>();
    const inspectB = inspect(
      variantsB,
      request(),
      transport(async () => pendingB.promise),
      "B",
    );
    expect(publications).toEqual([{ status: "preparing" }]);
    pendingA.resolve(cropsA);
    await inspectA;
    expect(publications).toEqual([{ status: "preparing" }]);
    pendingB.resolve(cropsB);
    await inspectB;
    expect(publications).toHaveLength(2);
    if (publications[1]?.status !== "ready") throw new Error("expected B ready");
    expect(publications[1].variants.map(({ result }) => result.outputPath)).toEqual([
      "/outputs/c.png",
      "/outputs/d.png",
    ]);
  });

  it("does not revive the first A after A → B → A", async () => {
    const { inspect, publications, restore, session } = sessionHarness();
    const firstA = deferred<MasterCrop[]>();
    const inspectFirstA = inspect(
      variantsA,
      request(0.2, 0.2),
      transport(async () => firstA.promise),
      "A",
    );
    session.invalidate();
    const inspectB = inspect(
      variantsB,
      request(),
      transport(async () => [crop("/outputs/c.png"), crop("/outputs/d.png")]),
      "B",
    );
    await inspectB;
    session.invalidate();
    restore("A");
    publications.length = 0;
    firstA.resolve(cropsA);
    await inspectFirstA;
    expect(publications).toEqual([]);
  });

  it("keeps the later inspect when it finishes before the earlier one", async () => {
    const { inspect, publications } = sessionHarness();
    const first = deferred<MasterCrop[]>();
    const second = deferred<MasterCrop[]>();
    const inspect1 = inspect(
      variantsA,
      request(0.2, 0.2),
      transport(async () => first.promise),
    );
    const inspect2 = inspect(
      variantsA,
      request(0.8, 0.8),
      transport(async () => second.promise),
    );
    const secondCrops = [
      crop("/outputs/a.png", { cropX: 100, cropPath: "/cache/a-2.png" }),
      crop("/outputs/b.png", { cropX: 100, cropPath: "/cache/b-2.png" }),
    ];
    second.resolve(secondCrops);
    await inspect2;
    first.resolve(cropsA);
    await inspect1;
    const ready = publications.filter((item) => item.status === "ready");
    expect(ready).toHaveLength(1);
    if (ready[0]?.status !== "ready") throw new Error("expected ready");
    expect(ready[0].variants.map(({ previewPath }) => previewPath)).toEqual([
      "/cache/a-2.png",
      "/cache/b-2.png",
    ]);
    expect(ready[0].variants[0]?.cropX).toBe(100);
  });

  it("stays on the preview when restored before the extract resolves", async () => {
    const { inspect, publications, restore } = sessionHarness();
    const pending = deferred<MasterCrop[]>();
    const inspecting = inspect(
      variantsA,
      request(),
      transport(async () => pending.promise),
    );
    restore();
    expect(publications.at(-1)).toEqual({ status: "idle" });
    pending.resolve(cropsA);
    await inspecting;
    expect(publications.at(-1)).toEqual({ status: "idle" });
    expect(publications.some((item) => item.status === "ready")).toBe(false);
  });

  it("ignores a late error after restore", async () => {
    const { inspect, publications, restore } = sessionHarness();
    const pending = deferred<MasterCrop[]>();
    const inspecting = inspect(
      variantsA,
      request(),
      transport(async () => pending.promise),
    );
    restore();
    pending.reject(new Error("trop tard"));
    await inspecting;
    expect(publications.at(-1)).toEqual({ status: "idle" });
    expect(publications.some((item) => item.status === "failed")).toBe(false);
  });

  it("does not let a closed session publish into a new session", async () => {
    const closed = deferred<MasterCrop[]>();
    const firstPublications: MasterCropPublication[] = [];
    const first = createMasterCropSession((publication) => {
      firstPublications.push(publication);
    });
    const inspecting = first.inspect(
      variantsA,
      request(),
      transport(async () => closed.promise),
      "A",
    );
    first.invalidate();
    const secondPublications: MasterCropPublication[] = [];
    createMasterCropSession((publication) => {
      secondPublications.push(publication);
    });
    closed.resolve(cropsA);
    await inspecting;
    expect(firstPublications.some((item) => item.status === "ready")).toBe(false);
    expect(secondPublications).toEqual([]);
  });

  it("does not extract again when only asked to observe the same masters", () => {
    const { publications, restore } = sessionHarness();
    expect(masterCropContextKey(variantsA)).toBe(
      masterCropContextKey(variantsA.map((item) => ({ ...item, previewUrl: "asset://rerender" }))),
    );
    expect(publications).toEqual([]);
    restore();
    expect(publications).toEqual([{ status: "idle" }]);
  });

  it("keeps the existing refusal when a crop is missing or duplicated", async () => {
    const { inspect, publications } = sessionHarness();
    await inspect(
      variantsA,
      request(),
      transport(async () => [crop("/outputs/a.png"), crop("/outputs/c.png")]),
    );
    expect(publications.at(-1)).toEqual({
      status: "failed",
      message: "Les crops master ne correspondent pas aux versions demandées.",
    });
    publications.length = 0;
    await inspect(
      variantsA,
      request(),
      transport(async () => [crop("/outputs/a.png"), crop("/outputs/a.png")]),
    );
    expect(publications.at(-1)?.status).toBe("failed");
    expect(masterCropsBelongToVariants(cropsA, variantsA)).toBe(true);
    expect(masterCropsBelongToVariants([crop("/outputs/a.png")], variantsA)).toBe(false);
    expect(
      masterCropsBelongToVariants([crop("/outputs/a.png"), crop("/outputs/a.png")], variantsA),
    ).toBe(false);
  });
});

describe("master crop hook publication wiring", () => {
  it("hides an old ready crop on the first render of a new context", () => {
    const ready: MasterCropPublication = {
      status: "ready",
      crops: [crop("/outputs/a.png")],
      notice: "crop",
      variants: [variant("/outputs/a.png")],
    };
    const published = { contextKey: "A", publication: ready };
    expect(visibleMasterCropPublication(published, "B")).toEqual({ status: "idle" });
    expect(visibleMasterCropPublication(published, "A")).toEqual(ready);
  });

  it("drops a late A publication after the view moved to B", () => {
    let published = idleMasterCropPublication("A");
    published = applyMasterCropPublication(published, { status: "preparing" }, "A");
    published = idleMasterCropPublication("B");
    expect(applyMasterCropPublication(published, { status: "failed", message: "A" }, "A")).toEqual(
      published,
    );
    expect(visibleMasterCropPublication(published, "B")).toEqual({ status: "idle" });
  });
});
