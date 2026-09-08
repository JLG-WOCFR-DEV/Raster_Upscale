import { getCurrentWebview } from "@tauri-apps/api/webview";
import * as stylex from "@stylexjs/stylex";
import { AlertTriangle, CircleStop, History, ImagePlus, ImageUp, Lock } from "lucide-react";
import {
  type Dispatch,
  type RefObject,
  type SetStateAction,
  useCallback,
  useEffect,
  useMemo,
  useReducer,
  useRef,
  useState,
} from "react";

import { ActivitySpinner } from "../ActivitySpinner";
import { isTauriRuntime } from "../tauriRuntime";
import type { HistoryHandoff } from "../evidence/historyReplay";
import type { WorkspaceMode } from "../workspaceMode";
import {
  acceptsImageName,
  fileExtension,
  fileName,
  outputFileName,
  scaledDimensions,
} from "./format";
import {
  chooseInputImage,
  chooseOutputDirectory,
  cancelUpscale,
  executeUpscale,
  localImageUrl,
  prepareImage,
  revealOutput,
} from "./io";
import { presetIdForRecipe, type UpscalePresetId } from "./presets";
import type {
  ImageSource,
  OutputFormat,
  RuntimeState,
  UpscaleDomain,
  UpscaleEngineId,
  UpscaleProgressEvent,
  UpscaleSession,
  UpscaleTreatmentProfile,
  UpscaleVariant,
} from "./types";
import { LatestResultNotice } from "./LatestResultNotice";
import { CommercialChallengeExport } from "./CommercialChallengeExport";
import { VariantComparisonDialog } from "./VariantComparisonDialog";
import { AuditionDialog } from "./AuditionDialog";
import { UpscaleSettings } from "./UpscaleSettings";
import { type Dimensions, UpscaleStage } from "./UpscaleStage";
import { upscaleStyles as styles } from "./upscaleStyles";
import { upscaleResourceProjection } from "./resourceProjection";
import { RuntimeDiagnostic } from "./RuntimeDiagnostic";
import { StoredComparisonNotice } from "./StoredComparisonNotice";
import { useRuntimeState } from "./useRuntimeState";
import type { LatestResultDiscoveryState } from "./useLatestResultDiscovery";
import { useLatestResultRestoration } from "./useLatestResultRestoration";
import { useApplyRestoredComparison } from "./useApplyRestoredComparison";
import { useStoredComparisonRestoration } from "./useStoredComparisonRestoration";
import { useUpscaleRecipeControls } from "./useUpscaleRecipeControls";
import { useVariantComparison } from "./useVariantComparison";
import {
  geometryDraft,
  geometryFromResult,
  parseGeometryDraft,
  type GeometryDraft,
} from "./outputGeometry";
import { useOutputPlan } from "./useOutputPlan";
import { nameTemplateError, type DeliverySettings } from "./deliveryPresets";
import type { OutputGeometry, UpscaleOutputPlan, UpscaleRequest } from "./types";
import type { StoredVariantComparison } from "./variantPersistence";

function readBrowserPreview(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.addEventListener("load", () => {
      if (typeof reader.result === "string") resolve(reader.result);
      else reject(new Error("Aperçu navigateur illisible."));
    });
    reader.addEventListener("error", () =>
      reject(reader.error ?? new Error("Lecture impossible.")),
    );
    reader.readAsDataURL(file);
  });
}

function errorMessage(reason: unknown): string {
  if (reason instanceof Error) return reason.message;
  if (typeof reason === "string") return reason;
  return "Le traitement local a échoué sans détail exploitable.";
}

function sourceFromSession(session: UpscaleSession): ImageSource | null {
  if (
    session.status === "ready" ||
    session.status === "running" ||
    session.status === "succeeded" ||
    session.status === "cancelled"
  )
    return session.source;
  return session.status === "failed" ? session.source : null;
}

function initialHistorySurface(handoff: HistoryHandoff | null): {
  notice: string | null;
  presetId: UpscalePresetId | undefined;
  session: UpscaleSession;
  variants: UpscaleVariant[];
} {
  if (!handoff) {
    return { notice: null, presetId: undefined, session: { status: "empty" }, variants: [] };
  }
  const { inspection } = handoff;
  const source: ImageSource = {
    kind: "tauri",
    image: inspection.source,
    previewUrl: localImageUrl(inspection.source.path),
  };
  const presetId = presetIdForRecipe(
    inspection.result.engineId,
    inspection.result.domain,
    inspection.result.intent,
  );
  if (handoff.action === "prepare-again") {
    return {
      notice:
        "Recette préparée depuis l’historique. Vérifie les réglages puis lance le traitement manuellement.",
      presetId,
      session: { status: "ready", source },
      variants: [],
    };
  }
  const outputPreviewUrl = localImageUrl(inspection.result.outputPath);
  return {
    notice:
      "Résultat rouvert depuis l’historique après vérification de la source, de la sortie et des empreintes.",
    presetId,
    session: {
      status: "succeeded",
      source,
      outputRoot: inspection.outputRoot,
      result: inspection.result,
      outputPreviewUrl,
    },
    variants: [{ result: inspection.result, previewUrl: outputPreviewUrl }],
  };
}

function useNativeDrop(
  tauri: boolean,
  loadTauriPath: (path: string) => Promise<unknown>,
  setDragging: (active: boolean) => void,
  setSession: Dispatch<SetStateAction<UpscaleSession>>,
  blocked: boolean,
) {
  useEffect(() => {
    if (!tauri) return;
    let disposed = false;
    let unlisten: (() => void) | null = null;
    getCurrentWebview()
      .onDragDropEvent((event) => {
        const payload = event.payload;
        if (payload.type === "enter" || payload.type === "over") setDragging(true);
        if (payload.type === "leave") setDragging(false);
        if (payload.type === "drop") {
          setDragging(false);
          if (blocked) return;
          if (payload.paths.length !== 1) {
            setSession({
              status: "failed",
              source: null,
              message: "Dépose une seule image à la fois.",
            });
            return;
          }
          void loadTauriPath(payload.paths[0]);
        }
      })
      .then((stop) => {
        if (disposed) stop();
        else unlisten = stop;
      })
      .catch((reason: unknown) => {
        setSession({ status: "failed", source: null, message: errorMessage(reason) });
      });
    return () => {
      disposed = true;
      unlisten?.();
    };
  }, [blocked, loadTauriPath, setDragging, setSession, tauri]);
}

function focusPreparedWorkspace(attempt = 0): void {
  window.requestAnimationFrame(() => {
    const title = document.getElementById("upscale-settings-title");
    if (title) {
      title.focus();
      return;
    }
    if (attempt < 7) focusPreparedWorkspace(attempt + 1);
  });
}

function DropSurface({
  active,
  loading,
  onChoose,
  onBrowserDrag,
  onBrowserDrop,
}: {
  active: boolean;
  loading: boolean;
  onChoose: () => void;
  onBrowserDrag: (active: boolean) => void;
  onBrowserDrop: (file: File | null) => void;
}) {
  return (
    <button
      {...stylex.props(styles.dropZone, active && styles.dropActive)}
      id="upscale-drop-zone"
      type="button"
      aria-label="Déposer ou choisir une image à agrandir"
      aria-busy={loading}
      disabled={loading}
      onClick={onChoose}
      onDragEnter={(event) => {
        event.preventDefault();
        onBrowserDrag(true);
      }}
      onDragOver={(event) => event.preventDefault()}
      onDragLeave={(event) => {
        if (event.currentTarget.contains(event.relatedTarget as Node | null)) return;
        onBrowserDrag(false);
      }}
      onDrop={(event) => {
        event.preventDefault();
        onBrowserDrag(false);
        onBrowserDrop(event.dataTransfer.files.item(0));
      }}
    >
      <span {...stylex.props(styles.dropInner)}>
        <span {...stylex.props(styles.dropGlyph)} aria-hidden="true">
          {loading ? <ActivitySpinner size={30} /> : <ImageUp size={30} />}
        </span>
        <span {...stylex.props(styles.dropTitle)}>
          {active ? "Relâche l’image ici" : loading ? "Lecture de l’image…" : "Dépose une image"}
        </span>
        <span {...stylex.props(styles.dropText)}>
          Elle reste sur ce Mac. Tu choisiras ensuite 2× ou 4× et le dossier de destination.
        </span>
        <span {...stylex.props(styles.dropAction)}>
          <ImagePlus aria-hidden="true" size={17} />
          Choisir une image
        </span>
        <span {...stylex.props(styles.dropFormats)}>PNG · JPEG · WebP · TIFF · BMP</span>
      </span>
    </button>
  );
}

function useUpscaleExecution({
  nameTemplate,
  chooseDestination,
  domain,
  engineId,
  treatmentProfile,
  outputFormat,
  outputRoot,
  runtime,
  geometry,
  expectedPlanHash,
  session,
  onSucceeded,
  setOutputDimensions,
  setSession,
  tauri,
}: {
  nameTemplate: string | null;
  chooseDestination: () => Promise<string | null>;
  domain: UpscaleDomain;
  engineId: UpscaleEngineId;
  treatmentProfile: UpscaleTreatmentProfile;
  outputFormat: OutputFormat;
  outputRoot: string | null;
  runtime: RuntimeState;
  geometry: OutputGeometry | null;
  expectedPlanHash: string | null;
  session: UpscaleSession;
  onSucceeded: (variant: UpscaleVariant) => void;
  setOutputDimensions: (dimensions: Dimensions | null) => void;
  setSession: Dispatch<SetStateAction<UpscaleSession>>;
  tauri: boolean;
}) {
  const cancelledOperations = useRef(new Set<string>());

  const run = useCallback(async () => {
    const source = sourceFromSession(session);
    if (!source || !geometry) return;
    const scale = geometry.mode === "scale" ? geometry.scale : null;
    if (!tauri) {
      setSession({
        status: "failed",
        source,
        message: "L’aperçu navigateur ne lance pas de processus local. Ouvre l’app macOS.",
      });
      return;
    }
    if (runtime.status !== "ready") {
      setSession({
        status: "failed",
        source,
        message:
          runtime.status === "checking" ? "Runtime en cours de vérification." : runtime.detail,
      });
      return;
    }
    const destination = outputRoot ?? (await chooseDestination());
    if (!destination) return;
    const operationId = crypto.randomUUID();
    const progress: UpscaleProgressEvent = {
      operationId,
      event: "started",
      phase: "launch",
      current: null,
      total: null,
      unit: null,
      elapsedSeconds: 0,
      phaseElapsedSeconds: 0,
      etaSeconds: null,
      etaIsEstimate: false,
      message: null,
    };
    setSession({
      status: "running",
      source,
      outputRoot: destination,
      scale,
      operationId,
      startedAtMs: Date.now(),
      progress,
      cancelRequested: false,
    });
    try {
      const result = await executeUpscale(
        {
          inputPath: source.image.path,
          outputRoot: destination,
          ...(geometry.mode === "scale" ? { scale: geometry.scale } : { geometry }),
          ...(expectedPlanHash ? { expectedPlanHash } : {}),
          ...(nameTemplate !== null ? { nameTemplate } : {}),
          outputFormat,
          engineId,
          domain,
          treatmentProfile,
        },
        operationId,
        (nextProgress) => {
          setSession((current) =>
            current.status === "running" && current.operationId === operationId
              ? { ...current, progress: nextProgress }
              : current,
          );
        },
      );
      cancelledOperations.current.delete(operationId);
      const outputPreviewUrl = localImageUrl(result.outputPath);
      onSucceeded({ result, previewUrl: outputPreviewUrl });
      setOutputDimensions({ width: result.outputWidth, height: result.outputHeight });
      setSession((current) =>
        current.status === "running" && current.operationId === operationId
          ? {
              status: "succeeded",
              source,
              outputRoot: destination,
              result,
              outputPreviewUrl,
            }
          : current,
      );
    } catch (reason) {
      const cancelled = cancelledOperations.current.has(operationId);
      setSession((current) => {
        if (current.status !== "running" || current.operationId !== operationId) return current;
        return cancelled
          ? { status: "cancelled", source, outputRoot: destination, scale }
          : { status: "failed", source, message: errorMessage(reason) };
      });
      cancelledOperations.current.delete(operationId);
    }
  }, [
    chooseDestination,
    domain,
    engineId,
    outputFormat,
    outputRoot,
    onSucceeded,
    runtime,
    geometry,
    expectedPlanHash,
    nameTemplate,
    session,
    setOutputDimensions,
    setSession,
    tauri,
    treatmentProfile,
  ]);

  const cancel = useCallback(async () => {
    if (session.status !== "running" || session.cancelRequested) return;
    const operationId = session.operationId;
    cancelledOperations.current.add(operationId);
    setSession((current) =>
      current.status === "running" && current.operationId === operationId
        ? { ...current, cancelRequested: true, cancelError: undefined }
        : current,
    );
    try {
      const accepted = await cancelUpscale(operationId);
      if (!accepted) {
        cancelledOperations.current.delete(operationId);
        setSession((current) =>
          current.status === "running" && current.operationId === operationId
            ? { ...current, cancelRequested: false }
            : current,
        );
      }
    } catch (reason) {
      cancelledOperations.current.delete(operationId);
      setSession((current) =>
        current.status === "running" && current.operationId === operationId
          ? { ...current, cancelRequested: false, cancelError: errorMessage(reason) }
          : current,
      );
    }
  }, [session, setSession]);

  return { cancel, run };
}

interface UpscaleControls {
  nameTemplate: string | null;
  confirmDelivery: boolean;
  dragging: boolean;
  inputDimensions: Dimensions | null;
  outputDimensions: Dimensions | null;
  outputFormat: OutputFormat;
  outputRoot: string | null;
  sizing: GeometryDraft;
}

function controlsReducer(
  state: UpscaleControls,
  update: Partial<UpscaleControls>,
): UpscaleControls {
  return { ...state, ...update };
}

function useUpscaleControls(initialHistoryHandoff: HistoryHandoff | null = null) {
  const initialResult = initialHistoryHandoff?.inspection.result;
  const [controls, updateControls] = useReducer(controlsReducer, {
    nameTemplate: initialResult?.nameTemplate ?? null,
    confirmDelivery: false,
    dragging: false,
    inputDimensions: null,
    outputDimensions: null,
    outputFormat: initialResult?.outputFormat ?? "png",
    outputRoot: initialHistoryHandoff?.inspection.outputRoot ?? null,
    sizing: geometryDraft(initialResult ? geometryFromResult(initialResult) : undefined),
  });
  return {
    ...controls,
    setNameTemplate: useCallback(
      (nameTemplate: string | null) => updateControls({ nameTemplate }),
      [],
    ),
    applyDelivery: useCallback(
      (delivery: DeliverySettings) =>
        updateControls({
          sizing: geometryDraft(delivery.geometry),
          outputFormat: delivery.outputFormat,
          outputRoot: delivery.outputRoot,
          nameTemplate: delivery.nameTemplate,
          confirmDelivery: true,
        }),
      [],
    ),
    setDragging: useCallback((dragging: boolean) => updateControls({ dragging }), []),
    setInputDimensions: useCallback(
      (inputDimensions: Dimensions | null) => updateControls({ inputDimensions }),
      [],
    ),
    setOutputDimensions: useCallback(
      (outputDimensions: Dimensions | null) => updateControls({ outputDimensions }),
      [],
    ),
    setOutputFormat: useCallback(
      (outputFormat: OutputFormat) => updateControls({ outputFormat }),
      [],
    ),
    setOutputRoot: useCallback((outputRoot: string | null) => updateControls({ outputRoot }), []),
    setSizing: useCallback((sizing: GeometryDraft) => updateControls({ sizing }), []),
    setGeometry: useCallback(
      (geometry: OutputGeometry) => updateControls({ sizing: geometryDraft(geometry) }),
      [],
    ),
  };
}

function useUpscaleImageSelection({
  blocked,
  clearRestoreState,
  fileInput,
  resetVariants,
  setDragging,
  setInputDimensions,
  setOutputDimensions,
  setSession,
  tauri,
}: {
  blocked: boolean;
  clearRestoreState: () => void;
  fileInput: RefObject<HTMLInputElement | null>;
  resetVariants: () => void;
  setDragging: (active: boolean) => void;
  setInputDimensions: (dimensions: Dimensions | null) => void;
  setOutputDimensions: (dimensions: Dimensions | null) => void;
  setSession: Dispatch<SetStateAction<UpscaleSession>>;
  tauri: boolean;
}) {
  const loadTauriPath = useCallback(
    async (path: string, focusAfterLoad = false): Promise<boolean> => {
      resetVariants();
      clearRestoreState();
      setSession({ status: "preparing" });
      setInputDimensions(null);
      setOutputDimensions(null);
      try {
        const image = await prepareImage(path);
        setSession({
          status: "ready",
          source: { kind: "tauri", image, previewUrl: localImageUrl(image.path) },
        });
        if (focusAfterLoad) focusPreparedWorkspace();
        return true;
      } catch (reason) {
        setSession({ status: "failed", source: null, message: errorMessage(reason) });
        return false;
      }
    },
    [clearRestoreState, resetVariants, setInputDimensions, setOutputDimensions, setSession],
  );
  const loadBrowserFile = useCallback(
    async (file: File | null, focusAfterLoad = false): Promise<boolean> => {
      if (!file) return false;
      if (!acceptsImageName(file.name)) {
        setSession({
          status: "failed",
          source: null,
          message: "Format non pris en charge. Utilise PNG, JPEG, WebP, TIFF ou BMP.",
        });
        return false;
      }
      resetVariants();
      clearRestoreState();
      setSession({ status: "preparing" });
      try {
        const previewUrl = await readBrowserPreview(file);
        setInputDimensions(null);
        setOutputDimensions(null);
        setSession({
          status: "ready",
          source: {
            kind: "browser",
            image: {
              path: file.name,
              fileName: file.name,
              extension: fileExtension(file.name),
              sizeBytes: file.size,
            },
            previewUrl,
          },
        });
        if (focusAfterLoad) focusPreparedWorkspace();
        return true;
      } catch (reason) {
        setSession({ status: "failed", source: null, message: errorMessage(reason) });
        return false;
      }
    },
    [clearRestoreState, resetVariants, setInputDimensions, setOutputDimensions, setSession],
  );
  useNativeDrop(tauri, loadTauriPath, setDragging, setSession, blocked);
  const chooseSource = useCallback(async () => {
    if (!tauri) {
      fileInput.current?.click();
      return;
    }
    try {
      const path = await chooseInputImage();
      if (path) await loadTauriPath(path, true);
    } catch (reason) {
      setSession({ status: "failed", source: null, message: errorMessage(reason) });
    }
  }, [fileInput, loadTauriPath, setSession, tauri]);
  return { chooseSource, loadBrowserFile };
}

function UpscaleStatusStack({
  historyNotice,
  latestResultState,
  onForgetLatestResult,
  onForgetStoredComparison,
  onOpenLatestResult,
  onRelocalize,
  onRestore,
  onRetryLatestResult,
  restoreError,
  relocalizing,
  restoring,
  retryRuntime,
  runtime,
  session,
  showStoredComparison,
  storedComparison,
  tauri,
  workspaceMode,
}: {
  historyNotice: string | null;
  latestResultState: LatestResultDiscoveryState;
  onForgetLatestResult: () => void;
  onForgetStoredComparison: () => void;
  onOpenLatestResult: () => void;
  onRelocalize: () => void;
  onRestore: () => void;
  onRetryLatestResult: () => void;
  restoreError: string | null;
  relocalizing: boolean;
  restoring: boolean;
  retryRuntime: () => void;
  runtime: RuntimeState;
  session: UpscaleSession;
  showStoredComparison: boolean;
  storedComparison: StoredVariantComparison | null;
  tauri: boolean;
  workspaceMode: WorkspaceMode;
}) {
  const runtimeLabel =
    runtime.status === "ready"
      ? `Raster Upscale ${runtime.probe.version ?? ""} · ${runtime.probe.source ?? "runtime local"}`
      : runtime.status === "checking"
        ? runtime.action === "repair"
          ? "Réparation du runtime…"
          : "Vérification du runtime…"
        : "Runtime indisponible";
  return (
    <>
      <output
        {...stylex.props(styles.localNotice)}
        aria-busy={runtime.status === "checking"}
        aria-live="polite"
      >
        <span {...stylex.props(styles.localNoticeLead)}>
          <Lock {...stylex.props(styles.localNoticeIcon)} aria-hidden="true" size={15} />
          Image et résultat restent sur ce Mac. Aucun envoi réseau.
        </span>
        <span {...stylex.props(styles.runtimeText)}>
          {runtime.status === "checking" ? <ActivitySpinner size={12} /> : null}
          {runtimeLabel}
        </span>
      </output>

      {workspaceMode === "lab" || (tauri && runtime.status === "unavailable") ? (
        <RuntimeDiagnostic
          canExport={tauri}
          canRetry={tauri}
          onRetry={retryRuntime}
          runtime={runtime}
        />
      ) : null}

      {workspaceMode === "lab" ? (
        <CommercialChallengeExport
          disabledReason={
            !tauri
              ? "Disponible dans l’app macOS. Rien n’est envoyé depuis cette vue."
              : runtime.status === "checking"
                ? "Attendez la fin de la vérification du runtime local."
                : runtime.status === "unavailable"
                  ? "Le runtime Raster Upscale doit être disponible pour préparer ce dossier."
                  : null
          }
          enabled={tauri && runtime.status === "ready"}
        />
      ) : null}

      {session.status === "failed" ? (
        <div {...stylex.props(styles.errorBar)} role="alert">
          <AlertTriangle aria-hidden="true" size={17} />
          <span>{session.message}</span>
        </div>
      ) : null}

      {session.status === "cancelled" ? (
        <output {...stylex.props(styles.cancelledBar)}>
          <CircleStop aria-hidden="true" size={17} />
          <span>Traitement annulé. Aucun fichier final n’a été livré.</span>
        </output>
      ) : null}

      {historyNotice ? (
        <output {...stylex.props(styles.historyBar)} aria-live="polite">
          <History aria-hidden="true" size={17} />
          <span>{historyNotice}</span>
        </output>
      ) : null}

      <LatestResultNotice
        onForget={onForgetLatestResult}
        onOpen={onOpenLatestResult}
        onRetry={onRetryLatestResult}
        state={latestResultState}
      />

      {showStoredComparison && storedComparison ? (
        <StoredComparisonNotice
          comparison={storedComparison}
          error={restoreError}
          onForget={onForgetStoredComparison}
          onRelocalize={onRelocalize}
          onRestore={onRestore}
          relocalizing={relocalizing}
          restoring={restoring}
        />
      ) : null}
    </>
  );
}

function useUpscalePresentation({
  engineId,
  inputDimensions,
  isRunning,
  outputFormat,
  recipeBusy,
  runtime,
  scale,
  outputPlan,
  session,
  tauri,
}: {
  engineId: UpscaleEngineId;
  inputDimensions: Dimensions | null;
  isRunning: boolean;
  outputFormat: OutputFormat;
  recipeBusy: boolean;
  runtime: RuntimeState;
  scale: 2 | 4 | null;
  outputPlan: UpscaleOutputPlan | null;
  session: UpscaleSession;
  tauri: boolean;
}) {
  const source = sourceFromSession(session);
  const result = session.status === "succeeded" ? session.result : null;
  const outputSource =
    session.status === "succeeded"
      ? {
          image: {
            fileName: fileName(session.result.outputPath),
            path: session.result.outputPath,
          },
          previewUrl: session.outputPreviewUrl,
        }
      : null;
  const expectedOutputName = outputPlan
    ? fileName(outputPlan.outputPath)
    : source && scale
      ? outputFileName(source.image.fileName, scale, outputFormat)
      : null;
  const expectedDimensions = useMemo(
    () =>
      outputPlan
        ? {
            width: outputPlan.geometry.target_width,
            height: outputPlan.geometry.target_height,
            megapixels: outputPlan.geometry.actual_megapixels,
          }
        : scale
          ? scaledDimensions(inputDimensions, scale)
          : null,
    [outputPlan, scale, inputDimensions],
  );
  const sourceBitDepth = source?.image.bitDepth === 16 ? 16 : 8;
  const resourceProjection = useMemo(
    () =>
      upscaleResourceProjection(
        expectedDimensions ? expectedDimensions.width * expectedDimensions.height : 0,
        runtime.status === "ready" ? runtime.probe.totalMemoryBytes : null,
        sourceBitDepth,
      ),
    [expectedDimensions, runtime, sourceBitDepth],
  );
  const engineProbes = runtime.status === "ready" ? runtime.probe.engines : [];
  const selectedEngine = engineProbes.find((engine) => engine.engineId === engineId);
  const actionDisabled =
    !tauri || runtime.status !== "ready" || !selectedEngine?.available || isRunning || recipeBusy;
  const actionExplanation = useMemo(() => {
    if (!tauri) return "Le traitement réel est disponible dans l’app macOS.";
    if (recipeBusy) return "Import ou export de recette locale en cours…";
    if (runtime.status === "checking") return "Vérification du runtime local en cours…";
    if (runtime.status === "unavailable") return runtime.detail;
    if (!selectedEngine?.available) {
      return selectedEngine?.detail ?? "Ce moteur n’est pas disponible sur ce Mac.";
    }
    return null;
  }, [recipeBusy, runtime, selectedEngine, tauri]);
  return {
    actionDisabled,
    actionExplanation,
    engineProbes,
    expectedDimensions,
    expectedOutputName,
    outputSource,
    resourceProjection,
    result,
    source,
  };
}

export function UpscaleScreen({
  initialHistoryHandoff = null,
  workspaceMode,
}: {
  initialHistoryHandoff?: HistoryHandoff | null;
  workspaceMode: WorkspaceMode;
}) {
  const tauri = isTauriRuntime();
  const fileInput = useRef<HTMLInputElement>(null);
  const dialogPortal = useRef<HTMLDivElement>(null);
  const [deliveryOpen, setDeliveryOpen] = useState(false);
  const restoredComparisonTrigger = useRef<HTMLButtonElement>(null);
  const [auditionTrigger, setAuditionTrigger] = useState<HTMLButtonElement | null>(null);
  const historySurface = initialHistorySurface(initialHistoryHandoff);
  const [workspaceNotice, setWorkspaceNotice] = useState<string | null>(historySurface.notice);
  const [session, setSession] = useState<UpscaleSession>(() => historySurface.session);
  const {
    closeComparison,
    comparisonRois,
    comparisonTrigger,
    forgetStoredComparison,
    openComparison,
    rememberVariant,
    relinkVariants,
    resetVariants,
    restoreVariants,
    saveComparisonRois,
    storedComparison,
    variants,
  } = useVariantComparison(historySurface.variants);
  const { retryRuntime, runtime } = useRuntimeState(tauri);
  const {
    domain,
    engineId,
    exportRecipe,
    importRecipe,
    presetId,
    recipeBusy,
    recipeState,
    selectEngine,
    selectPreset,
    selectRecipe,
    treatmentProfile,
  } = useUpscaleRecipeControls({
    initialDomain: initialHistoryHandoff?.inspection.result.domain,
    initialPresetId: historySurface.presetId,
    tauri,
  });
  const {
    dragging,
    inputDimensions,
    outputDimensions,
    outputFormat,
    outputRoot,
    sizing,
    nameTemplate,
    confirmDelivery,
    setNameTemplate,
    applyDelivery,
    setDragging,
    setInputDimensions,
    setOutputDimensions,
    setOutputFormat,
    setOutputRoot,
    setSizing,
    setGeometry,
  } = useUpscaleControls(initialHistoryHandoff);
  const parsedSizing = parseGeometryDraft(sizing);
  const scale = sizing.mode === "scale" ? sizing.scale : null;
  const activeSource = sourceFromSession(session);
  const outputRequest: UpscaleRequest | null =
    activeSource && parsedSizing.geometry
      ? {
          inputPath: activeSource.image.path,
          outputRoot: outputRoot ?? "",
          ...(nameTemplate !== null ? { nameTemplate } : {}),
          outputFormat,
          engineId,
          domain,
          treatmentProfile,
          ...(parsedSizing.geometry.mode === "scale"
            ? { scale: parsedSizing.geometry.scale }
            : { geometry: parsedSizing.geometry }),
        }
      : null;
  const outputPlanning = useOutputPlan(outputRequest, session.status);
  useEffect(() => {
    const image = activeSource?.image;
    if (!image || image.bitDepth !== 16) return;
    if (engineId !== "lanczos") selectEngine("lanczos");
    if (outputFormat === "jpeg" || outputFormat === "webp") setOutputFormat("png");
    if (sizing.mode === "physical") setSizing(geometryDraft({ mode: "scale", scale: 2 }));
  }, [activeSource, engineId, outputFormat, selectEngine, setOutputFormat, setSizing, sizing.mode]);
  const applyRestoredComparison = useApplyRestoredComparison({
    setNameTemplate,
    selectRecipe,
    setInputDimensions,
    setOutputDimensions,
    setOutputFormat,
    setOutputRoot,
    setGeometry,
    setSession,
  });
  const { clearRestoreState, relocalize, relocalizing, restore, restoreError, restoring } =
    useStoredComparisonRestoration({
      comparisonButtonRef: restoredComparisonTrigger,
      onOpenComparison: openComparison,
      onRestored: applyRestoredComparison,
      relinkVariants,
      restoreVariants,
      storedComparison,
    });
  const latestResult = useLatestResultRestoration({
    applyRestoredComparison,
    candidatePath: storedComparison?.runDirectories.at(-1) ?? null,
    enabled:
      tauri &&
      initialHistoryHandoff === null &&
      sourceFromSession(session) === null &&
      (storedComparison?.runDirectories.length ?? 0) <= 1,
    onForgotten: forgetStoredComparison,
    restoreVariants,
  });
  const isRunning = session.status === "running";
  const { chooseSource, loadBrowserFile } = useUpscaleImageSelection({
    blocked: isRunning || deliveryOpen,
    clearRestoreState,
    fileInput,
    resetVariants,
    setDragging,
    setInputDimensions,
    setOutputDimensions,
    setSession,
    tauri,
  });

  const chooseDestination = useCallback(async (): Promise<string | null> => {
    if (!tauri) return null;
    try {
      const directory = await chooseOutputDirectory();
      if (directory) setOutputRoot(directory);
      return directory;
    } catch (reason) {
      const source = sourceFromSession(session);
      setSession({ status: "failed", source, message: errorMessage(reason) });
      return null;
    }
  }, [session, setOutputRoot, tauri]);

  const rememberCompletedVariant = useCallback(
    (variant: UpscaleVariant) => {
      const activeSource = sourceFromSession(session);
      if (activeSource) rememberVariant(activeSource.image, variant);
    },
    [rememberVariant, session],
  );

  const { cancel, run } = useUpscaleExecution({
    nameTemplate,
    chooseDestination,
    domain,
    engineId,
    treatmentProfile,
    outputFormat,
    outputRoot,
    runtime,
    geometry: parsedSizing.geometry,
    expectedPlanHash: outputPlanning.plan?.canExecute ? outputPlanning.plan.planHash : null,
    session,
    onSucceeded: rememberCompletedVariant,
    setOutputDimensions,
    setSession,
    tauri,
  });

  const runOrPreview = async () => {
    if (
      isRunning ||
      outputPlanning.checking ||
      !outputRequest ||
      actionDisabled ||
      nameTemplateError(nameTemplate)
    )
      return;
    if ((scale && nameTemplate === null && !confirmDelivery) || outputPlanning.plan?.canExecute) {
      await run();
      return;
    }
    const destination = outputRoot ?? (await chooseDestination());
    if (destination) await outputPlanning.verify({ ...outputRequest, outputRoot: destination });
  };

  const reset = useCallback(() => {
    if (fileInput.current) fileInput.current.value = "";
    setInputDimensions(null);
    setOutputDimensions(null);
    resetVariants();
    clearRestoreState();
    setAuditionTrigger(null);
    setWorkspaceNotice(null);
    setSession({ status: "empty" });
  }, [clearRestoreState, resetVariants, setInputDimensions, setOutputDimensions]);

  const forgetComparisonShortcut = useCallback(() => {
    forgetStoredComparison();
    clearRestoreState();
  }, [clearRestoreState, forgetStoredComparison]);

  const prepareAnotherVersion = useCallback(() => {
    const source = sourceFromSession(session);
    if (!source) return;
    setOutputDimensions(null);
    setSession({ status: "ready", source });
  }, [session, setOutputDimensions]);

  const prepareAuditionTreatment = useCallback(
    (profile: UpscaleTreatmentProfile, label: string) => {
      const currentSource = sourceFromSession(session);
      if (!currentSource) return;
      const nextEngine = profile === "seedvr2-balanced" ? "mflux-seedvr2-3b" : "lanczos";
      const nextIntent =
        profile === "lanczos-crisp"
          ? "restore"
          : profile === "seedvr2-balanced"
            ? "creative-experimental"
            : "faithful";
      selectRecipe(nextEngine, domain, nextIntent, profile);
      setOutputDimensions(null);
      setSession({ status: "ready", source: currentSource });
      setAuditionTrigger(null);
      setWorkspaceNotice(
        `Traitement « ${label} » préparé depuis la zone testée. Vérifie les réglages puis lance l’image complète manuellement.`,
      );
      focusPreparedWorkspace();
    },
    [domain, selectRecipe, session, setOutputDimensions],
  );

  const {
    actionDisabled,
    actionExplanation,
    engineProbes,
    expectedDimensions,
    expectedOutputName,
    outputSource,
    resourceProjection,
    result,
    source,
  } = useUpscalePresentation({
    engineId,
    inputDimensions,
    isRunning,
    outputFormat,
    recipeBusy,
    runtime,
    scale,
    outputPlan: outputPlanning.plan,
    session,
    tauri,
  });

  return (
    <div {...stylex.props(styles.screen)}>
      <input
        ref={fileInput}
        id="upscale-file-input"
        type="file"
        hidden
        accept=".bmp,.jpeg,.jpg,.png,.tif,.tiff,.webp,image/*"
        tabIndex={-1}
        onChange={(event) => void loadBrowserFile(event.target.files?.item(0) ?? null, true)}
      />
      <UpscaleStatusStack
        historyNotice={workspaceNotice}
        latestResultState={latestResult.state}
        onForgetLatestResult={() => void latestResult.forget()}
        onForgetStoredComparison={forgetComparisonShortcut}
        onOpenLatestResult={latestResult.open}
        onRelocalize={() => void relocalize()}
        onRestore={() => void restore()}
        onRetryLatestResult={() => void latestResult.discover()}
        restoreError={restoreError}
        relocalizing={relocalizing}
        restoring={restoring}
        retryRuntime={retryRuntime}
        runtime={runtime}
        session={session}
        showStoredComparison={
          !source && tauri && (storedComparison?.runDirectories.length ?? 0) >= 2
        }
        storedComparison={storedComparison}
        tauri={tauri}
        workspaceMode={workspaceMode}
      />

      {!source ? (
        <DropSurface
          active={dragging}
          loading={session.status === "preparing"}
          onChoose={() => void chooseSource()}
          onBrowserDrag={setDragging}
          onBrowserDrop={(file) => void loadBrowserFile(file)}
        />
      ) : (
        <section {...stylex.props(styles.workspace)} aria-busy={isRunning}>
          <UpscaleStage
            canAudition={
              tauri &&
              runtime.status === "ready" &&
              !isRunning &&
              scale !== null &&
              inputDimensions !== null &&
              Math.min(inputDimensions.width, inputDimensions.height) >= 32
            }
            inputDimensions={inputDimensions}
            isRunning={isRunning}
            cancelError={session.status === "running" ? session.cancelError : undefined}
            cancelRequested={session.status === "running" && session.cancelRequested}
            onCancel={() => void cancel()}
            onInputDimensions={setInputDimensions}
            onOpenAudition={setAuditionTrigger}
            onOutputDimensions={setOutputDimensions}
            onReset={reset}
            outputDimensions={
              outputDimensions ??
              (result ? { width: result.outputWidth, height: result.outputHeight } : null)
            }
            outputSource={outputSource}
            progress={session.status === "running" ? session.progress : null}
            startedAtMs={session.status === "running" ? session.startedAtMs : null}
            resultScale={result?.scale ?? null}
            scale={scale}
            source={source}
          />

          <UpscaleSettings
            deliveryPortal={dialogPortal}
            onDeliveryOpenChange={setDeliveryOpen}
            actionDisabled={
              actionDisabled ||
              outputPlanning.checking ||
              parsedSizing.geometry === null ||
              !!nameTemplateError(nameTemplate)
            }
            actionExplanation={
              actionExplanation ??
              (outputPlanning.checking
                ? "Vérification locale des dimensions et du fichier de sortie…"
                : null) ??
              Object.values(parsedSizing.errors)[0] ??
              nameTemplateError(nameTemplate) ??
              outputPlanning.error ??
              outputPlanning.plan?.checks
                .filter((check) => check.status === "failed")
                .map((check) => check.detail)
                .join(" ") ??
              null
            }
            comparisonButtonRef={restoredComparisonTrigger}
            domain={domain}
            engineId={engineId}
            engineProbes={engineProbes}
            expectedDimensions={expectedDimensions}
            expectedOutputName={expectedOutputName}
            isRunning={isRunning}
            onChooseDestination={() => void chooseDestination()}
            onCompareVariants={openComparison}
            onCreateAnother={prepareAnotherVersion}
            onExportRecipe={() => void exportRecipe()}
            onImportRecipe={() => void importRecipe()}
            onPresetSelect={selectPreset}
            onReveal={() => {
              if (result) void revealOutput(result.outputPath);
            }}
            onRun={() => void runOrPreview()}
            outputFormat={outputFormat}
            outputRoot={outputRoot}
            presetId={presetId}
            resourceProjection={resourceProjection}
            recipeBusy={recipeBusy}
            recipeState={recipeState}
            result={result}
            geometryDraft={sizing}
            outputPlan={outputPlanning.plan}
            nameTemplate={nameTemplate}
            onNameTemplate={setNameTemplate}
            onApplyDelivery={applyDelivery}
            deliverySettings={
              parsedSizing.geometry
                ? { geometry: parsedSizing.geometry, outputRoot, outputFormat, nameTemplate }
                : null
            }
            requiresPreview={nameTemplate !== null || confirmDelivery || sizing.mode !== "scale"}
            checkingOutput={outputPlanning.checking}
            cancellingOutput={outputPlanning.cancelling}
            onCancelOutput={() => void outputPlanning.cancel()}
            setOutputFormat={setOutputFormat}
            setEngineId={selectEngine}
            setGeometryDraft={setSizing}
            tauri={tauri}
            treatmentProfile={treatmentProfile}
            variantCount={variants.length}
            workspaceMode={workspaceMode}
            sourceBitDepth={source?.image.bitDepth ?? outputPlanning.plan?.sourceBitDepth ?? null}
            sourceIcc={outputPlanning.plan?.sourceIccProfileSha256 ?? null}
            native16Admissible={Boolean(source?.image.native16Admissible)}
            native16Reason={source?.image.native16UnavailableReason ?? null}
          />
        </section>
      )}
      <VariantComparisonDialog
        key={
          comparisonTrigger ? variants.map(({ result: item }) => item.runId).join(":") : "closed"
        }
        namedRois={comparisonRois}
        onClose={closeComparison}
        onNamedRoisChange={saveComparisonRois}
        portalContainer={dialogPortal}
        sourceFileName={source?.image.fileName ?? "image"}
        trigger={comparisonTrigger}
        variants={variants}
        workspaceMode={workspaceMode}
      />
      {auditionTrigger && inputDimensions && source && scale ? (
        <AuditionDialog
          key={`${source.image.path}:${scale}`}
          dimensions={inputDimensions}
          domain={domain}
          onClose={() => setAuditionTrigger(null)}
          onPrepareTreatment={prepareAuditionTreatment}
          portalContainer={dialogPortal}
          runtime={runtime}
          scale={scale}
          source={source}
          trigger={auditionTrigger}
        />
      ) : null}
      <div ref={dialogPortal} />
    </div>
  );
}
