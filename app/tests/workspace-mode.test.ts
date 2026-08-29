import { describe, expect, it } from "vitest";

import { persistWorkspaceMode, readWorkspaceMode, WORKSPACE_MODE_KEY } from "../src/workspaceMode";

function storageWith(value: string | null) {
  return {
    getItem: () => value,
    setItem: () => undefined,
  };
}

describe("workspace mode preference", () => {
  it("defaults unknown and missing preferences to the simple workflow", () => {
    expect(readWorkspaceMode(storageWith(null))).toBe("simple");
    expect(readWorkspaceMode(storageWith("future-mode"))).toBe("simple");
  });

  it("restores the locally selected lab workflow", () => {
    expect(readWorkspaceMode(storageWith("lab"))).toBe("lab");
  });

  it("persists a valid mode under the versioned key", () => {
    const writes: Array<[string, string]> = [];
    persistWorkspaceMode("lab", {
      getItem: () => null,
      setItem: (key, value) => writes.push([key, value]),
    });
    expect(writes).toEqual([[WORKSPACE_MODE_KEY, "lab"]]);
  });

  it("keeps the interface usable when preference storage is blocked", () => {
    const blocked = {
      getItem: () => {
        throw new Error("blocked");
      },
      setItem: () => {
        throw new Error("blocked");
      },
    };
    expect(readWorkspaceMode(blocked)).toBe("simple");
    expect(() => persistWorkspaceMode("lab", blocked)).not.toThrow();
  });
});
