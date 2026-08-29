export interface PreparedImage {
  path: string;
  fileName: string;
  extension: string;
  sizeBytes: number;
}

export interface RuntimeProbe {
  available: boolean;
  version: string | null;
  interpreter: string | null;
  source: string | null;
  detail: string;
}

export interface UpscaleRuntime {
  status: string;
  runtimeId: string | null;
  framework: string | null;
  provider: string | null;
  device: string | null;
  dtype: string | null;
}

export interface UpscaleResult {
  runId: string;
  runDirectory: string;
  outputPath: string;
  jobJournal: string;
  status: string;
  scale: 2 | 4;
  durationMs: number;
  reproducibilityStatus: string;
  qualityMetrics: Record<string, number>;
  runtime: UpscaleRuntime;
  outputFormat: OutputFormat;
  outputWidth: number;
  outputHeight: number;
  outputSizeBytes: number;
  conflictAction: "use" | "rename" | "overwrite";
  deliveryVerificationStatus: string;
}

export type OutputFormat = "png" | "jpeg" | "webp" | "tiff";

export interface UpscaleRequest {
  inputPath: string;
  outputRoot: string;
  scale: 2 | 4;
  outputFormat: OutputFormat;
}

export interface ImageSource {
  kind: "tauri" | "browser";
  image: PreparedImage;
  previewUrl: string;
}

export type UpscaleSession =
  | { status: "empty" }
  | { status: "preparing" }
  | { status: "ready"; source: ImageSource }
  | { status: "running"; source: ImageSource; outputRoot: string; scale: 2 | 4 }
  | {
      status: "succeeded";
      source: ImageSource;
      outputRoot: string;
      result: UpscaleResult;
      outputPreviewUrl: string;
    }
  | { status: "failed"; source: ImageSource | null; message: string };

export type RuntimeState =
  | { status: "checking" }
  | { status: "ready"; probe: RuntimeProbe }
  | { status: "unavailable"; detail: string };
