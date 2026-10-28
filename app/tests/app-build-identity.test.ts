import { describe, expect, it } from "vitest";

import { appBuildIdentityCopy } from "../src/upscale/appBuildIdentity";

describe("app build identity copy", () => {
  it("shows the Rust label verbatim", () => {
    // Same literal as build_identity.rs and tests/test_support_diagnostic.py.
    const label = "0.2.0 · 0123456789ab · 2026-10-28 14:03 UTC · arbre modifié";

    expect(
      appBuildIdentityCopy({
        status: "ready",
        identity: {
          version: "0.2.0",
          revision: "0123456789abcdef0123456789abcdef01234567",
          treeState: "dirty",
          buildDateUtc: "2026-10-28T14:03:09Z",
          label,
        },
      }),
    ).toBe(label);
  });

  it("never invents an identity outside the app or after a failed read", () => {
    expect(appBuildIdentityCopy({ status: "outside-app" })).toBe("Disponible dans l’app macOS");
    expect(appBuildIdentityCopy({ status: "loading" })).toBe("Lecture…");
    expect(appBuildIdentityCopy({ status: "unavailable" })).toBe("non lisible");
  });
});
