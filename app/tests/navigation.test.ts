import { describe, expect, it } from "vitest";

import { isEvidenceScreen, navigationScreens, screenForWorkspaceMode } from "../src/navigation";

describe("application navigation", () => {
  it("keeps the simple macOS path to four product destinations", () => {
    expect(navigationScreens("simple")).toEqual(["upscale", "queue", "library", "models"]);
  });

  it("retains the technical evidence views in Lab", () => {
    expect(navigationScreens("lab")).toEqual([
      "upscale",
      "queue",
      "models",
      "sessions",
      "jobs",
      "compare",
      "history",
    ]);
  });

  it("maps evidence to the Library when leaving Lab", () => {
    expect(screenForWorkspaceMode("sessions", "simple")).toBe("library");
    expect(screenForWorkspaceMode("jobs", "simple")).toBe("library");
    expect(screenForWorkspaceMode("compare", "simple")).toBe("library");
    expect(screenForWorkspaceMode("history", "simple")).toBe("library");
  });

  it("opens the complete history view when entering Lab from the Library", () => {
    expect(screenForWorkspaceMode("library", "lab")).toBe("history");
    expect(isEvidenceScreen("library")).toBe(true);
    expect(isEvidenceScreen("models")).toBe(false);
  });
});
