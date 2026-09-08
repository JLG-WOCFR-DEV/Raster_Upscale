import { describe, expect, it } from "vitest";

import {
  browserDropFile,
  nativeDropPath,
  SINGLE_IMAGE_DROP_MESSAGE,
  UNSUPPORTED_IMAGE_FORMAT_MESSAGE,
} from "../src/upscale/dropSelection";

describe("upscale drop selection", () => {
  it("accepts exactly one native path and refuses a mixed drop", () => {
    expect(nativeDropPath(["/tmp/affiche.png"])).toEqual({ path: "/tmp/affiche.png" });
    expect(nativeDropPath([])).toEqual({ message: SINGLE_IMAGE_DROP_MESSAGE });
    expect(nativeDropPath(["/tmp/a.png", "/tmp/b.png"])).toEqual({
      message: SINGLE_IMAGE_DROP_MESSAGE,
    });
  });

  it("ignores an empty browser drop and names unsupported formats", () => {
    expect(browserDropFile(null)).toBeNull();
    const unsupported = { name: "notes.txt", size: 12 } as File;
    expect(browserDropFile(unsupported)).toEqual({
      message: UNSUPPORTED_IMAGE_FORMAT_MESSAGE,
    });
    const image = { name: "affiche.PNG", size: 40 } as File;
    expect(browserDropFile(image)).toEqual({ file: image });
  });
});
