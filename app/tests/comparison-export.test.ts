import { describe, expect, it } from "vitest";

import {
  comparisonExportFileName,
  comparisonExportGrid,
  comparisonPaneLabel,
} from "../src/upscale/comparisonExport";

describe("comparison view export", () => {
  it("keeps the contact sheet layout legible for two to four candidates", () => {
    expect(comparisonExportGrid(2)).toEqual({ columns: 2, rows: 1 });
    expect(comparisonExportGrid(3)).toEqual({ columns: 3, rows: 1 });
    expect(comparisonExportGrid(4)).toEqual({ columns: 2, rows: 2 });
  });

  it("builds a portable PNG name without confusing the export with evidence", () => {
    expect(comparisonExportFileName("Affiche été.PNG", "differences")).toBe(
      "affiche-ete-comparaison-differences.png",
    );
    expect(comparisonExportFileName("..", "versions")).toBe("image-comparaison-versions.png");
  });

  it("names the first pane as the reference in difference mode", () => {
    expect(comparisonPaneLabel(0, "differences")).toBe("Version 1 · Référence");
    expect(comparisonPaneLabel(2, "differences")).toBe("Version 3 · Différence avec version 1");
    expect(comparisonPaneLabel(1, "versions")).toBe("Version 2");
  });
});
