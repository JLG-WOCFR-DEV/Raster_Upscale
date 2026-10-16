import { parseNamedComparisonRois, type NamedComparisonRoi } from "./comparisonRois";

export const SOURCE_FRAMES_KEY = "raster-upscale:source-frames:v1";
export const MAX_SOURCE_FRAMES = 12;
const MAX_SOURCE_PATH_LENGTH = 4096;

export interface SourceFrame {
  sourcePath: string;
  rois: NamedComparisonRoi[];
}

export function parseSourceFrames(raw: string | null): SourceFrame[] {
  if (!raw || raw.length > 80_000) return [];
  try {
    const value = JSON.parse(raw) as { schemaVersion?: unknown; frames?: unknown };
    if (value.schemaVersion !== 1 || !Array.isArray(value.frames)) return [];
    const frames: SourceFrame[] = [];
    for (const candidate of value.frames) {
      if (frames.length >= MAX_SOURCE_FRAMES) break;
      if (!candidate || typeof candidate !== "object") continue;
      const path = (candidate as { sourcePath?: unknown }).sourcePath;
      if (!isSourcePath(path) || frames.some((frame) => frame.sourcePath === path)) continue;
      const rois = parseNamedComparisonRois((candidate as { rois?: unknown }).rois);
      if (!rois.length) continue;
      frames.push({ sourcePath: path, rois });
    }
    return frames;
  } catch {
    return [];
  }
}

export function sourceFrameRois(
  frames: readonly SourceFrame[],
  sourcePath: string,
): NamedComparisonRoi[] {
  return frames.find((frame) => frame.sourcePath === sourcePath)?.rois ?? [];
}

export function rememberSourceFrame(
  frames: readonly SourceFrame[],
  sourcePath: string,
  rois: readonly NamedComparisonRoi[],
): SourceFrame[] {
  if (!isSourcePath(sourcePath)) return [...frames];
  const parsed = parseNamedComparisonRois(rois);
  const rest = frames.filter((frame) => frame.sourcePath !== sourcePath);
  if (!parsed.length) return rest.slice(0, MAX_SOURCE_FRAMES);
  return [{ sourcePath, rois: parsed }, ...rest].slice(0, MAX_SOURCE_FRAMES);
}

function isSourcePath(value: unknown): value is string {
  return (
    typeof value === "string" &&
    value.length > 0 &&
    value.length <= MAX_SOURCE_PATH_LENGTH &&
    !/[\p{C}]/u.test(value)
  );
}
