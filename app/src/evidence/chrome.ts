export interface EvidenceChromeHint {
  loading: boolean;
  hasIndex: boolean;
  rootPath: string | null;
  rootLabel: string | null;
  scannedAt: string | null;
}

export const EMPTY_EVIDENCE_CHROME: EvidenceChromeHint = {
  loading: false,
  hasIndex: false,
  rootPath: null,
  rootLabel: null,
  scannedAt: null,
};

export interface EvidenceLibraryApi {
  chooseRoot: () => Promise<void>;
  cancelReplay: (options?: { clearHandoff?: boolean }) => void;
  resetConsultation: () => void;
}
