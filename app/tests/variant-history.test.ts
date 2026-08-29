import { describe, expect, it } from "vitest";

import type { UpscaleVariant } from "../src/upscale/types";
import { appendUpscaleVariant, MAX_UPSCALE_VARIANTS } from "../src/upscale/variantHistory";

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
});
