export type ModelManifestStatus = "ready" | "experimental" | "planned" | "blocked";
export type ModelAssetState =
  | "verified"
  | "installed-unverified"
  | "missing"
  | "unpinned"
  | "external"
  | "corrupt";
export type ModelLicenseStatus = "resolved" | "review-required" | "unknown";

export interface ModelCatalogSnapshot {
  models: ModelCatalogItem[];
  count: number;
  cache: string;
  cacheSizeBytes: number;
  freeSpaceBytes: number;
}

export interface ModelCatalogItem {
  id: string;
  displayName: string;
  status: ModelManifestStatus;
  adapter: string;
  modelContract: ModelContractSummary;
  runtimeContract: ModelRuntimeContractSummary;
  runtimeAvailable: boolean;
  runtimeDetail: string;
  readiness: ModelReadinessSummary;
  appSupported: boolean;
}

export interface ModelContractSummary {
  family: string;
  domains: string[];
  nativeScales: number[];
  arbitraryTargetSize: boolean;
  channels: { input: string[]; output: string[]; alpha: string };
  tiling: { pixel: boolean; latent: boolean; vae: boolean };
  controls: string[];
}

export interface ModelRuntimeContractSummary {
  id: string;
  framework: string;
  execution: string;
  providers: Array<{ id: string; device: string; dtypes: string[] }>;
  conversion: { mode: string; format: string | null; cacheable: boolean };
  cache: { mode: string; scope: string; keyFields: string[] };
}

export interface ModelReadinessSummary {
  schemaVersion: 1;
  modelId: string;
  conditions: string[];
  installed: boolean;
  verified: boolean;
  runtimeReady: boolean;
  runtimeAvailable: boolean;
  runtimeDetail: string;
  licenseResolved: boolean;
  assets: ModelAssetSummary[];
  licenses: ModelLicenseGroups;
  storage: ModelStorageSummary;
}

export interface ModelAssetSummary {
  id: string;
  role: string;
  required: boolean;
  state: ModelAssetState;
  source: string;
  revision: string | null;
  sha256: string | null;
  filename: string | null;
  sizeBytes: number | null;
  installedSizeBytes: number | null;
  serialization: string | null;
  trust: "preferred" | "isolated-only" | "review-required" | "unknown";
  license: string;
  licenseUrl: string | null;
  licenseStatus: ModelLicenseStatus;
  redistributable: boolean | null;
  commercialUse: boolean | null;
  verificationBasis: string | null;
  reason: string | null;
}

export interface ModelLicenseGroups {
  code: ModelLicenseSummary[];
  weights: ModelLicenseSummary[];
  baseModels: ModelLicenseSummary[];
  vae: ModelLicenseSummary[];
  tokenizer: ModelLicenseSummary[];
  data: ModelLicenseSummary[];
  other: ModelLicenseSummary[];
}

export interface ModelLicenseSummary {
  id: string;
  license: string;
  status: ModelLicenseStatus | "resolved";
  repository: string | null;
  revision: string | null;
  licenseUrl: string | null;
  redistributable: boolean | null;
  commercialUse: boolean | null;
}

export interface ModelStorageSummary {
  cacheRoot: string;
  cacheSizeBytes: number;
  freeSpaceBytes: number;
  requiredDownloadBytes: number | null;
  fitsAvailableSpace: boolean | null;
}

export interface ModelVerificationSnapshot {
  modelId: string;
  valid: boolean;
  statuses: ModelVerificationAssetStatus[];
}

export interface ModelVerificationAssetStatus {
  modelId: string;
  assetId: string | null;
  state: "unmanaged" | "missing" | "valid" | "corrupt";
  expectedSha256: string | null;
  actualSha256: string | null;
  expectedSizeBytes: number | null;
  actualSizeBytes: number | null;
  reason: string | null;
}

export interface ModelAssetInstallationSnapshot {
  modelId: string;
  assetId: string;
  status: ModelVerificationAssetStatus;
}

export interface ModelRemovalSnapshot {
  modelId: string;
  removed: boolean;
}
