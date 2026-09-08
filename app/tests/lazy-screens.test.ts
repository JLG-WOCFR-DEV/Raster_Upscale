import { describe, expect, it } from "vitest";

import {
  bumpLazyGeneration,
  lazyScreenFailureCopy,
  lazyScreenKind,
  replaceLazyScreen,
  createInitialLazyScreens,
} from "../src/lazyScreens";

describe("lazy screen load failure", () => {
  it("maps only deferred screens and keeps Upscale on the eager path", () => {
    expect(lazyScreenKind("upscale")).toBeNull();
    expect(lazyScreenKind("queue")).toBe("queue");
    expect(lazyScreenKind("models")).toBe("models");
    expect(lazyScreenKind("library")).toBe("evidence");
    expect(lazyScreenKind("history")).toBe("evidence");
  });

  it("retries one deferred surface without resetting the others", () => {
    const next = bumpLazyGeneration({ queue: 0, models: 2, evidence: 4 }, "queue");
    expect(next).toEqual({ queue: 1, models: 2, evidence: 4 });
    const screens = createInitialLazyScreens();
    const retried = replaceLazyScreen(screens, "queue");
    expect(retried.queue.generation).toBe(1);
    expect(retried.models.generation).toBe(0);
    expect(retried.queue.Screen).not.toBe(screens.queue.Screen);
  });

  it("explains a failed chunk without exposing loader internals", () => {
    const copy = lazyScreenFailureCopy("File d’attente");
    expect(copy.title).toBe("File d’attente indisponible");
    expect(copy.body).toMatch(/Upscale et la navigation restent disponibles/);
    expect(copy.body).not.toMatch(/chunk|http|Failed to fetch|lazy/i);
    expect(copy.retry).toBe("Réessayer");
  });
});
