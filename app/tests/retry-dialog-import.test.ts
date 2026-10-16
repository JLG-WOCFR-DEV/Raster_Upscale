import { describe, expect, it } from "vitest";

import { failedDialogChunk } from "../src/retryDialogImport";

describe("retry of a failed local dialog module", () => {
  const page = "http://localhost:1422/";
  it("allows only the expected built chunk and strips prior query state", () => {
    expect(
      failedDialogChunk(
        new Error(
          "Failed to fetch dynamically imported module: http://localhost:1422/assets/AuditionDialog-Ab_c123.js?dialog-retry=1",
        ),
        "AuditionDialog",
        page,
      )?.href,
    ).toBe("http://localhost:1422/assets/AuditionDialog-Ab_c123.js");
  });
  it.each([
    "https://evil.test/assets/AuditionDialog-123.js",
    "http://localhost:1423/assets/AuditionDialog-123.js",
    "http://localhost:1422/assets/OtherDialog-123.js",
    "http://localhost:1422/source/AuditionDialog-123.js",
    "http://localhost:1422/assets/AuditionDialog-123.tsx",
    "No URL in this failure",
  ])("never imports an unrelated error URL: %s", (message) => {
    expect(failedDialogChunk(message, "AuditionDialog", page)).toBeNull();
  });
});
