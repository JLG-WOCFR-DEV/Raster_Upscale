export interface PreparedImage {
  path: string;
  fileName: string;
  extension: string;
  sizeBytes: number;
  itemId?: string;
  width?: number;
  height?: number;
  bitDepth?: number;
  mode?: string;
  native16Admissible?: boolean;
  native16UnavailableReason?: string | null;
  relativeSource?: string;
}

export interface RuntimeProbe {
  available: boolean;
  version: string | null;
  interpreter: string | null;
  source: string | null;
  totalMemoryBytes: number | null;
  detail: string;
  controller: DesktopControllerProbe;
  engines: UpscaleEngineProbe[];
}

export interface DesktopControllerProbe {
  available: boolean;
  protocolVersion: number;
  coreVersion: string | null;
  generation: number;
  restartCount: number;
  recovered: boolean;
}

export interface AppBuildIdentity {
  version: string;
  revision: string | null;
  treeState: "clean" | "dirty" | "unknown";
  buildDateUtc: string;
  label: string;
}

export interface SupportDiagnosticExport {
  path: string;
  fileName: string;
  diagnosticId: string;
  privacyProfile: "support-safe-v1";
  omittedFieldCount: number;
}

export interface CommercialChallengeExport {
  path: string;
  folderName: string;
  manifestPath: string;
  caseCount: number;
  corpusId: string;
  challengeId: string;
  corpusSha256: string;
  conflictAction: "use" | "rename";
}

export type CommercialExecutionMode = "local" | "cloud";

export interface CommercialChallengeImportRequest {
  application: string;
  applicationVersion: string;
  modelName: string;
  preset: string;
  executionMode: CommercialExecutionMode;
  outputColorSpace: string;
}

export interface CommercialChallengeImport {
  sessionId: string;
  sessionPath: string;
  folderName: string;
  modelId: string;
  challengeId: string;
  application: string;
  applicationVersion: string;
  modelName: string;
  preset: string;
  executionMode: CommercialExecutionMode;
  outputColorSpace: string;
  caseCount: number;
  receiptPath: string;
}

export type UpscaleEngineId = "lanczos" | "mflux-seedvr2-3b";
export type UpscaleIntent = "faithful" | "restore" | "creative-experimental";
export type UpscaleTreatmentProfile = "lanczos-faithful" | "lanczos-crisp" | "seedvr2-balanced";
export type UpscaleDomain =
  | "photo"
  | "portrait"
  | "document-text"
  | "illustration-screen"
  | "archive";

export interface UpscaleEngineProbe {
  source?: "environment" | "managed" | "development";
  engineId: UpscaleEngineId;
  label: string;
  available: boolean;
  experimental: boolean;
  runtimeId: string;
  provider: string;
  device: string;
  dtype: string;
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

export interface FaithfulIntermediate {
  path: string;
  sha256: string;
  width: number;
  height: number;
  sizeBytes: number;
}

export type UpscaleVariantRole = "delivery" | "faithful-intermediate";

export interface UpscaleResult {
  runId: string;
  runDirectory: string;
  outputPath: string;
  jobJournal: string;
  status: string;
  scale: 2 | 4 | null;
  geometry?: OutputGeometry;
  nameTemplate?: string | null;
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
  engineId: UpscaleEngineId;
  intent: UpscaleIntent | null;
  domain: UpscaleDomain | null;
  outputBitDepth?: 8 | 16;
  variantRole?: UpscaleVariantRole;
  faithfulIntermediate?: FaithfulIntermediate | null;
  recipeHash?: string | null;
  outputSha256?: string | null;
  inventionAllowed?: boolean;
  auditionLab?: AuditionLabEvidence | null;
  difficultyMap?: DifficultyMap | null;
  tileSeams?: TileSeams | null;
  createdFileFacts?: CreatedFileFacts | null;
}

export type CreatedFileColor = "absent" | "same" | "different";

export type CreatedFileOrientation = "reading-order" | "tag-remains" | "unknown";

export interface CreatedFileFacts {
  color: CreatedFileColor;
  sourceIccProfileSha256?: string | null;
  outputIccProfileSha256?: string | null;
  orientation: CreatedFileOrientation;
  sourceOrientation?: number | null;
  outputOrientation?: number | null;
}

export interface UpscaleVariant {
  result: UpscaleResult;
  cropX?: number;
  cropY?: number;
  masterBitDepth?: number;
  masterColorSpace?: string;
  previewBitDepth?: number;
  previewColorSpace?: string;
  previewHeight?: number;
  previewMasterCrop?: boolean;
  previewOptimized?: boolean;
  previewPath?: string;
  previewSourceHeight?: number;
  previewSourceWidth?: number;
  previewUrl: string;
  previewWidth?: number;
}

export interface UpscaleInspection {
  source: PreparedImage;
  outputRoot: string;
  result: UpscaleResult;
}

export interface UpscaleRecipeSummary {
  path: string;
  recipeId: string;
  recipeHash: string;
  intent: UpscaleIntent;
  domain: UpscaleDomain;
  modelId: UpscaleEngineId;
  treatmentProfile: UpscaleTreatmentProfile;
  qualificationStatus: "unqualified" | "experimental";
  recommendationStatus: "not-evaluated";
}

export type OutputFormat = "png" | "jpeg" | "webp" | "tiff";

export type OutputGeometry =
  | { mode: "scale"; scale: 2 | 4 }
  | { mode: "dimensions"; width?: number | null; height?: number | null }
  | { mode: "long-edge"; long_edge: number }
  | { mode: "megapixels"; megapixels: number }
  | {
      mode: "physical";
      physical_width?: number | null;
      physical_height?: number | null;
      physical_unit: "cm" | "mm" | "in";
      ppi: number;
    }
  | { mode: "restore-1x" };

export interface UpscaleOutputPlan {
  planHash: string;
  canExecute: boolean;
  outputPath: string;
  conflictAction: string;
  geometry: {
    source_width: number;
    source_height: number;
    target_width: number;
    target_height: number;
    effective_scale_x: number;
    effective_scale_y: number;
    actual_megapixels: number;
    aspect_ratio_changed: boolean;
    requested: OutputGeometry;
  };
  checks: Array<{ code: string; status: string; detail: string }>;
  sourceBitDepth?: number | null;
  sourceIccProfileSha256?: string | null;
}

export interface UpscaleRequest {
  nameTemplate?: string;
  inputPath: string;
  outputRoot: string;
  scale?: 2 | 4;
  geometry?: OutputGeometry;
  expectedPlanHash?: string;
  outputFormat: OutputFormat;
  engineId: UpscaleEngineId;
  domain: UpscaleDomain;
  treatmentProfile: UpscaleTreatmentProfile;
}

export type UpscaleBatchStatus = "succeeded" | "partial" | "paused" | "interrupted" | "failed";

export interface UpscaleBatchItem {
  itemId: string;
  sourcePath: string;
  fileName: string;
  sourceWidth: number;
  sourceHeight: number;
  targetWidth: number;
  targetHeight: number;
  status: "pending" | "running" | "succeeded" | "failed" | "skipped";
  outputPath: string | null;
  outputSizeBytes: number | null;
  outputWidth: number | null;
  outputHeight: number | null;
  outputFormat?: OutputFormat;
  outputBitDepth?: number | null;
  deliverySource?: "override" | "inherit" | "inherited-batch";
  conflictAction: "use" | "skip" | "rename" | "overwrite";
  deliveryVerificationStatus: string | null;
  error: string | null;
  attemptCount: number;
}

export interface UpscaleBatchResult {
  batchId: string;
  batchDirectory: string;
  jobJournal: string;
  status: UpscaleBatchStatus;
  scale: 2 | 4;
  outputFormat: OutputFormat;
  outputRoot: string;
  engineId: UpscaleEngineId;
  intent: UpscaleIntent | null;
  domain: UpscaleDomain | null;
  durationMs: number;
  reproducibilityStatus: string;
  runtime: UpscaleRuntime;
  succeeded: number;
  failed: number;
  skipped: number;
  attempts: number;
  items: UpscaleBatchItem[];
}

export interface NewUpscaleBatchRequest {
  inputPaths: string[];
  outputRoot: string;
  scale: 2 | 4;
  outputFormat: OutputFormat;
  engineId: UpscaleEngineId;
  domain: UpscaleDomain;
  treatmentProfile: UpscaleTreatmentProfile;
  itemParameterOverlays?: string[];
  itemGeometryOverlays?: string[];
  itemFormatOverlays?: string[];
  itemModelOverlays?: string[];
  itemOrder?: string[];
  resumeBatch?: never;
  rerunItemIds?: never;
}

export interface ResumeUpscaleBatchRequest {
  inputPaths?: never;
  outputRoot?: never;
  scale?: never;
  outputFormat?: never;
  engineId?: never;
  domain?: never;
  resumeBatch: string;
  rerunItemIds: string[];
}

export type UpscaleBatchRequest = NewUpscaleBatchRequest | ResumeUpscaleBatchRequest;

export interface UpscaleProgressEvent {
  operationId: string;
  event: "started" | "progress";
  phase: string | null;
  current: number | null;
  total: number | null;
  unit: string | null;
  elapsedSeconds: number | null;
  phaseElapsedSeconds: number | null;
  etaSeconds: number | null;
  etaIsEstimate: boolean;
  message: string | null;
}

export type AuditionProfile = UpscaleTreatmentProfile;

export interface AuditionPixelRect {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface AuditionLabCandidate {
  candidateId: string;
  label: string;
  modelId: string;
  recipeSha256: string;
  treatmentSha256: string;
  status: string;
  cacheHit: boolean;
  runtimeId?: string | null;
  provider?: string | null;
  device?: string | null;
  dtype?: string | null;
}

export interface AuditionLabEvidence {
  planSha256: string;
  sourceSha256: string;
  scale: 2 | 4;
  roi: AuditionPixelRect;
  crop: AuditionPixelRect;
  outputRoi: AuditionPixelRect;
  contextPixels: number;
  cropCacheHit: boolean;
  cropSha256: string;
  sourceRoiSha256: string;
  candidates: AuditionLabCandidate[];
}

export interface DifficultyRoiReading {
  signalId: string;
  valueLabel: string;
}

export interface DifficultySignal {
  signalId: string;
  category: "clipping" | "redgradation" | "face_art" | string;
  label: string;
  valueLabel: string;
  unit: string;
  protocol: string;
  calibration: "uncalibrated" | "descriptive" | "human-calibrated" | string;
  availability: "observed" | string;
  limitation: string;
}

export interface DifficultyRoi {
  roiId: string;
  label: string;
  x: number;
  y: number;
  width: number;
  height: number;
  readings: DifficultyRoiReading[];
}

export interface DifficultyMap {
  signals: DifficultySignal[];
  rois: DifficultyRoi[];
}

export interface TileSeams {
  verticalPx: number[];
  horizontalPx: number[];
  tileCount?: number | null;
  protocol: string;
  limitation: string;
}

export interface AuditionCandidateRequest {
  label: string;
  profile: AuditionProfile;
  domain: UpscaleDomain;
}

export interface AuditionRequest {
  inputPath: string;
  scale: 2 | 4;
  roi: AuditionPixelRect;
  contextPixels?: number;
  candidates: AuditionCandidateRequest[];
}

export interface AuditionRuntime {
  runtimeId: string;
  provider: string;
  device: string;
  dtype: string;
  fingerprintSha256: string;
}

export interface AuditionCandidateResult {
  candidateId: string;
  label: string;
  modelId: UpscaleEngineId;
  recipeSha256: string;
  treatmentSha256: string;
  planSha256: string;
  status: "succeeded" | "failed";
  cacheHit: boolean;
  cacheKey: string | null;
  outputPath: string | null;
  outputSha256: string | null;
  outputWidth: number | null;
  outputHeight: number | null;
  runDirectory: string | null;
  runtime: AuditionRuntime | null;
  reproducibilityStatus: string | null;
  durationMs: number;
  error: string | null;
}

export interface AuditionResult {
  schemaVersion: 1;
  documentType: "audition-roi-result";
  auditionId: string;
  auditionDirectory: string;
  status: "succeeded" | "partial" | "failed";
  plan: {
    scale: 2 | 4;
    roi: AuditionPixelRect;
    outputRoi: AuditionPixelRect;
    contextPixels: number;
    planSha256: string;
  };
  crop: {
    path: string;
    sourceRoiPath: string;
    sourceSha256: string;
    planSha256: string;
    cropSha256: string;
    sourceRoiSha256: string;
    width: number;
    height: number;
    hasAlpha: boolean;
    iccProfileSha256: string | null;
    orientationApplied: boolean;
    metadataPolicy: "icc-only-exif-stripped";
  };
  cropCacheHit: boolean;
  candidates: AuditionCandidateResult[];
  durationMs: number;
  warnings: string[];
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
  | {
      status: "running";
      source: ImageSource;
      outputRoot: string;
      scale: 2 | 4 | null;
      operationId: string;
      startedAtMs: number;
      progress: UpscaleProgressEvent;
      cancelRequested: boolean;
      cancelError?: string;
    }
  | {
      status: "succeeded";
      source: ImageSource;
      outputRoot: string;
      result: UpscaleResult;
      outputPreviewUrl: string;
    }
  | { status: "cancelled"; source: ImageSource; outputRoot: string; scale: 2 | 4 | null }
  | { status: "failed"; source: ImageSource | null; message: string };

export type RuntimeState =
  | { status: "checking"; action: "check" | "repair" }
  | { status: "ready"; probe: RuntimeProbe }
  | { status: "unavailable"; detail: string };
