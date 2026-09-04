import type { OutputGeometry, UpscaleResult } from "./types";

export interface GeometryDraft {
  mode: OutputGeometry["mode"];
  scale: 2 | 4;
  width: string;
  height: string;
  longEdge: string;
  megapixels: string;
  physicalWidth: string;
  physicalHeight: string;
  physicalUnit: "cm" | "mm" | "in";
  ppi: string;
}

export function geometryFromResult(
  result: Pick<UpscaleResult, "geometry" | "scale" | "outputWidth" | "outputHeight">,
): OutputGeometry {
  return (
    result.geometry ??
    (result.scale
      ? { mode: "scale", scale: result.scale }
      : { mode: "dimensions", width: result.outputWidth, height: result.outputHeight })
  );
}

export function geometryDraft(
  geometry: OutputGeometry = { mode: "scale", scale: 2 },
): GeometryDraft {
  const draft: GeometryDraft = {
    mode: geometry.mode,
    scale: 2,
    width: "",
    height: "",
    longEdge: "",
    megapixels: "",
    physicalWidth: "",
    physicalHeight: "",
    physicalUnit: "cm",
    ppi: "300",
  };
  if (geometry.mode === "scale") draft.scale = geometry.scale;
  if (geometry.mode === "dimensions") {
    draft.width = geometry.width?.toString() ?? "";
    draft.height = geometry.height?.toString() ?? "";
  }
  if (geometry.mode === "long-edge") draft.longEdge = String(geometry.long_edge);
  if (geometry.mode === "megapixels") draft.megapixels = String(geometry.megapixels);
  if (geometry.mode === "physical") {
    draft.physicalWidth = geometry.physical_width?.toString() ?? "";
    draft.physicalHeight = geometry.physical_height?.toString() ?? "";
    draft.physicalUnit = geometry.physical_unit;
    draft.ppi = String(geometry.ppi);
  }
  return draft;
}

export function parseGeometryDraft(draft: GeometryDraft): {
  geometry: OutputGeometry | null;
  errors: Partial<Record<keyof GeometryDraft, string>>;
} {
  const errors: Partial<Record<keyof GeometryDraft, string>> = {};
  const number = (field: keyof GeometryDraft, integer = false, optional = false) => {
    const raw = String(draft[field]).trim().replace(",", ".");
    if (!raw && optional) return undefined;
    const value = Number(raw);
    if (
      !raw ||
      !Number.isFinite(value) ||
      value < (integer ? 1 : 0.000001) ||
      (integer && (!Number.isInteger(value) || value > 4_294_967_295))
    ) {
      errors[field] = integer
        ? "Indique un nombre entier de pixels supérieur à zéro."
        : "Indique une valeur positive valide.";
      return undefined;
    }
    return value;
  };
  let geometry: OutputGeometry | null = null;
  switch (draft.mode) {
    case "scale":
      geometry = { mode: "scale", scale: draft.scale };
      break;
    case "restore-1x":
      geometry = { mode: "restore-1x" };
      break;
    case "dimensions": {
      const width = number("width", true, true),
        height = number("height", true, true);
      if (width === undefined && height === undefined && !errors.width && !errors.height)
        errors.width = "Indique une largeur ou une hauteur.";
      geometry = { mode: "dimensions", width, height };
      break;
    }
    case "long-edge":
      geometry = { mode: "long-edge", long_edge: number("longEdge", true) ?? 0 };
      break;
    case "megapixels":
      geometry = { mode: "megapixels", megapixels: number("megapixels") ?? 0 };
      break;
    case "physical": {
      const width = number("physicalWidth", false, true),
        height = number("physicalHeight", false, true);
      if (
        width === undefined &&
        height === undefined &&
        !errors.physicalWidth &&
        !errors.physicalHeight
      )
        errors.physicalWidth = "Indique une largeur ou une hauteur d’impression.";
      geometry = {
        mode: "physical",
        physical_width: width,
        physical_height: height,
        physical_unit: draft.physicalUnit,
        ppi: number("ppi") ?? 0,
      };
      break;
    }
  }
  return { geometry: Object.keys(errors).length ? null : geometry, errors };
}
