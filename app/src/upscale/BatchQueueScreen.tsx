import * as stylex from "@stylexjs/stylex";
import { AlertTriangle, Lock } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { ActivitySpinner } from "../ActivitySpinner";
import { isTauriRuntime } from "../tauriRuntime";
import type { WorkspaceMode } from "../workspaceMode";
import { batchProjection } from "./batchProjection";
import { moveBatchImage } from "./batchOrder";
import { batchDraftPreflight, blockingPreflightReason } from "./batchDraftPreflight";
import {
  applyFormatToSelection,
  applyOverlayFlagToSelection,
  omitPathsFromMap,
  omitPathsFromSet,
} from "./batchItemSelection";
import { BatchQueuePane } from "./BatchQueuePane";
import { BatchQueueSidebar } from "./BatchQueueSidebar";
import { BatchRestoreNotice } from "./BatchRestoreNotice";
import {
  applyRestorePicker,
  classifyBatchRestoreFailure,
  forgetLastBatchShortcut,
  rememberLastBatchShortcut,
  type BatchRestoreIssue,
} from "./batchRestore";
import { formatFrenchCount, progressPercentage, progressPhase } from "./format";
import {
  cancelUpscale,
  chooseBatchDirectory,
  chooseInputDirectory,
  chooseInputImages,
  chooseOutputDirectory,
  inspectUpscaleBatch,
  inventoryBatchFolder,
  pauseUpscale,
  revealOutput,
} from "./io";
import { batchQueueStyles as styles } from "./batchQueueStyles";
import { upscaleResourceProjection } from "./resourceProjection";
import { RuntimeDiagnostic } from "./RuntimeDiagnostic";
import { useBatchImageSelection } from "./useBatchImageSelection";
import {
  batchQueueErrorMessage,
  LAST_BATCH_KEY,
  type QueueState,
  useBatchRunRequest,
} from "./useBatchRunRequest";
import { useUpscaleRecipeControls } from "./useUpscaleRecipeControls";
import { useRuntimeState } from "./useRuntimeState";
import type {
  OutputFormat,
  RuntimeState,
  UpscaleBatchResult,
  UpscaleEngineProbe,
  UpscaleProgressEvent,
} from "./types";

function currentItemId(message: string | null): string | null {
  return message?.match(/\[?(item-\d{6})\]?/)?.[1] ?? null;
}

function runDisabledReason(
  tauri: boolean,
  busy: boolean,
  runtime: RuntimeState,
  selectedEngine: UpscaleEngineProbe | null,
): string {
  if (!tauri) return "Ouvre l’app macOS pour lancer le traitement.";
  if (busy) return "Opération locale en cours.";
  if (runtime.status === "checking") return "Runtime local en cours de vérification.";
  if (runtime.status === "unavailable") return runtime.detail;
  return selectedEngine?.available
    ? "Ajoute au moins une image."
    : (selectedEngine?.detail ?? "Moteur local indisponible.");
}

function useBatchQueuePresentation({
  busy,
  engineId,
  imageCount,
  progress,
  result,
  runtime,
  tauri,
}: {
  busy: boolean;
  engineId: UpscaleEngineProbe["engineId"];
  imageCount: number;
  progress: UpscaleProgressEvent | null;
  result: UpscaleBatchResult | null;
  runtime: RuntimeState;
  tauri: boolean;
}) {
  const selectedEngine =
    runtime.status === "ready"
      ? runtime.probe.engines.find((engine) => engine.engineId === engineId)
      : null;
  const { failedIds, remaining } = useMemo(() => {
    const next = { failedIds: [] as string[], remaining: 0 };
    for (const item of result?.items ?? []) {
      if (item.status === "failed") next.failedIds.push(item.itemId);
      if (item.status === "failed" || item.status === "pending") next.remaining += 1;
    }
    return next;
  }, [result]);
  const summary = useMemo(() => {
    if (!result) return null;
    if (result.status === "succeeded") {
      return formatFrenchCount(result.succeeded, "image terminée", "images terminées");
    }
    if (result.status === "paused") {
      return `En pause · ${formatFrenchCount(remaining, "image", "images")} à reprendre`;
    }
    if (result.status === "interrupted") {
      return `Interrompue · ${formatFrenchCount(remaining, "image", "images")} à reprendre`;
    }
    return `${formatFrenchCount(result.succeeded, "terminée", "terminées")} · ${formatFrenchCount(result.failed, "échec", "échecs")}`;
  }, [remaining, result]);
  return {
    activeItem: currentItemId(progress?.message ?? null),
    canRun:
      tauri &&
      imageCount > 0 &&
      !busy &&
      runtime.status === "ready" &&
      Boolean(selectedEngine?.available),
    disabledReason: runDisabledReason(tauri, busy, runtime, selectedEngine ?? null),
    failedIds,
    percent: progressPercentage(progress?.current ?? null, progress?.total ?? null),
    phase: progressPhase(progress?.phase ?? null),
    remaining,
    runtimeLabel:
      runtime.status === "ready"
        ? `Raster Upscale ${runtime.probe.version ?? ""} · ${runtime.probe.source ?? "runtime local"}`
        : runtime.status === "checking"
          ? runtime.action === "repair"
            ? "Réparation du runtime…"
            : "Vérification du runtime…"
          : "Runtime indisponible",
    summary,
  };
}

export function BatchQueueScreen({ workspaceMode }: { workspaceMode: WorkspaceMode }) {
  const tauri = isTauriRuntime();
  const fileInput = useRef<HTMLInputElement>(null);
  const dialogPortal = useRef<HTMLDivElement>(null);
  const [lastBatchOnMount] = useState(() =>
    tauri ? window.localStorage.getItem(LAST_BATCH_KEY) : null,
  );
  const { retryRuntime, runtime } = useRuntimeState(tauri);
  const [state, setState] = useState<QueueState>(lastBatchOnMount ? "preparing" : "idle");
  const [scale, setScale] = useState<2 | 4>(2);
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
    treatmentProfile,
  } = useUpscaleRecipeControls({ tauri });
  const [outputFormat, setOutputFormat] = useState<OutputFormat>("png");
  const [outputRoot, setOutputRoot] = useState<string | null>(null);
  const [result, setResult] = useState<UpscaleBatchResult | null>(null);
  const [operationId, setOperationId] = useState<string | null>(null);
  const [progress, setProgress] = useState<UpscaleProgressEvent | null>(null);
  const [error, setError] = useState<string | null>(null);
  const operationBusy =
    state === "running" || state === "pausing" || state === "cancelling" || state === "preparing";
  const busy = operationBusy || recipeBusy;
  const handlePreparingChange = useCallback(
    (preparing: boolean) => setState(preparing ? "preparing" : "idle"),
    [],
  );
  const resetResult = useCallback(() => setResult(null), []);
  const {
    images,
    setImages,
    dragging,
    setDragging,
    rememberDimensions,
    addNativePaths,
    addFromInventory,
    addBrowserFiles,
    preparationProgress,
    preparationReport,
    clearPreparationReport,
    retryPreparationIssues,
  } = useBatchImageSelection({
    tauri,
    busy,
    onPreparingChange: handlePreparingChange,
    onResetResult: resetResult,
    onError: setError,
  });
  const [itemOverlayPaths, setItemOverlayPaths] = useState<Set<string>>(() => new Set());
  const [itemGeometryOverlayPaths, setItemGeometryOverlayPaths] = useState<Set<string>>(
    () => new Set(),
  );
  const [itemFormatOverlays, setItemFormatOverlays] = useState<Map<string, OutputFormat>>(
    () => new Map(),
  );
  const [restoreIssue, setRestoreIssue] = useState<BatchRestoreIssue | null>(null);
  const [restoreBusy, setRestoreBusy] = useState(false);
  const [relocating, setRelocating] = useState(false);
  const liveOverlayPaths = useMemo(() => {
    const live = new Set(images.map((image) => image.path));
    const next = new Set<string>();
    for (const path of itemOverlayPaths) {
      if (live.has(path)) next.add(path);
    }
    return next;
  }, [images, itemOverlayPaths]);
  const liveGeometryOverlayPaths = useMemo(() => {
    const live = new Set(images.map((image) => image.path));
    const next = new Set<string>();
    for (const path of itemGeometryOverlayPaths) {
      if (live.has(path)) next.add(path);
    }
    return next;
  }, [images, itemGeometryOverlayPaths]);
  const liveFormatOverlays = useMemo(() => {
    const live = new Set(images.map((image) => image.path));
    const next = new Map<string, OutputFormat>();
    for (const [path, format] of itemFormatOverlays) {
      if (live.has(path) && format !== outputFormat) next.set(path, format);
    }
    return next;
  }, [images, itemFormatOverlays, outputFormat]);
  const preflightIssues = useMemo(
    () =>
      batchDraftPreflight({
        images,
        batchScale: scale,
        batchFormat: outputFormat,
        formatOverlays: liveFormatOverlays,
      }),
    [images, liveFormatOverlays, outputFormat, scale],
  );
  const preflightReason = blockingPreflightReason(preflightIssues);
  const projection = useMemo(
    () => batchProjection(images, scale, liveGeometryOverlayPaths),
    [images, liveGeometryOverlayPaths, scale],
  );
  const resourceProjection = useMemo(
    () =>
      upscaleResourceProjection(
        projection.largestTargetPixels,
        runtime.status === "ready" ? runtime.probe.totalMemoryBytes : null,
      ),
    [projection.largestTargetPixels, runtime],
  );

  useEffect(() => {
    if (!lastBatchOnMount) return;
    inspectUpscaleBatch(lastBatchOnMount)
      .then((inspected) => {
        setResult(inspected);
        rememberLastBatchShortcut(inspected.batchDirectory);
      })
      .catch((reason) => {
        setRestoreIssue(classifyBatchRestoreFailure(lastBatchOnMount, reason));
      })
      .finally(() => setState("idle"));
  }, [lastBatchOnMount]);

  const chooseImages = useCallback(async () => {
    if (!tauri) {
      fileInput.current?.click();
      return;
    }
    try {
      await addNativePaths(await chooseInputImages());
    } catch (reason) {
      setError(batchQueueErrorMessage(reason));
    }
  }, [addNativePaths, tauri]);

  const chooseFolder = useCallback(
    async (recursive: boolean) => {
      if (!tauri) return;
      try {
        const folder = await chooseInputDirectory();
        if (!folder) return;
        await addFromInventory(await inventoryBatchFolder(folder, recursive));
      } catch (reason) {
        setError(batchQueueErrorMessage(reason));
      }
    },
    [addFromInventory, tauri],
  );

  const chooseDestination = useCallback(async () => {
    if (!tauri) return null;
    try {
      const path = await chooseOutputDirectory();
      if (path) setOutputRoot(path);
      return path;
    } catch (reason) {
      setError(batchQueueErrorMessage(reason));
      return null;
    }
  }, [tauri]);

  const runRequest = useBatchRunRequest({
    busy,
    chooseDestination,
    domain,
    engineId,
    treatmentProfile,
    images,
    itemOverlayPaths: liveOverlayPaths,
    itemGeometryOverlayPaths: liveGeometryOverlayPaths,
    itemFormatOverlays: liveFormatOverlays,
    setOperationId,
    outputFormat,
    outputRoot,
    scale,
    setError,
    setImages,
    setProgress,
    setResult,
    setState,
    tauri,
  });

  const cancel = useCallback(async () => {
    if (!operationId || (state !== "running" && state !== "pausing")) return;
    const previousState = state;
    setState("cancelling");
    try {
      const accepted = await cancelUpscale(operationId);
      if (!accepted) setError("Le traitement local était déjà terminé.");
    } catch (reason) {
      setError(batchQueueErrorMessage(reason));
      setState(previousState);
    }
  }, [operationId, state]);

  const pause = useCallback(async () => {
    if (!operationId || state !== "running") return;
    setState("pausing");
    try {
      const accepted = await pauseUpscale(operationId);
      if (!accepted) {
        setError("Le traitement local était déjà terminé.");
        setState("running");
      }
    } catch (reason) {
      setError(batchQueueErrorMessage(reason));
      setState("running");
    }
  }, [operationId, state]);

  const openBatch = useCallback(async () => {
    if (!tauri || busy) return;
    try {
      const path = await chooseBatchDirectory();
      if (!path) return;
      setState("preparing");
      try {
        const inspected = await inspectUpscaleBatch(path);
        setResult(inspected);
        setImages([]);
        setError(null);
        setRestoreIssue(null);
        rememberLastBatchShortcut(inspected.batchDirectory);
      } finally {
        setState("idle");
      }
    } catch (reason) {
      setError(batchQueueErrorMessage(reason));
    }
  }, [busy, setImages, tauri]);

  const retryRestore = useCallback(async () => {
    if (!restoreIssue || restoreBusy) return;
    setRestoreBusy(true);
    try {
      const inspected = await inspectUpscaleBatch(restoreIssue.path);
      setResult(inspected);
      setImages([]);
      setRestoreIssue(null);
      rememberLastBatchShortcut(inspected.batchDirectory);
    } catch (reason) {
      setRestoreIssue(classifyBatchRestoreFailure(restoreIssue.path, reason));
    } finally {
      setRestoreBusy(false);
    }
  }, [restoreBusy, restoreIssue, setImages]);

  const relocateRestore = useCallback(async () => {
    if (!restoreIssue || restoreBusy) return;
    setRestoreBusy(true);
    setRelocating(true);
    try {
      const picked = applyRestorePicker(restoreIssue, await chooseBatchDirectory());
      if (picked.action === "cancelled") return;
      try {
        const inspected = await inspectUpscaleBatch(picked.path);
        setResult(inspected);
        setImages([]);
        setRestoreIssue(null);
        rememberLastBatchShortcut(inspected.batchDirectory);
      } catch (reason) {
        setRestoreIssue(classifyBatchRestoreFailure(picked.path, reason));
      }
    } finally {
      setRestoreBusy(false);
      setRelocating(false);
    }
  }, [restoreBusy, restoreIssue, setImages]);

  const forgetRestore = useCallback(() => {
    forgetLastBatchShortcut();
    setRestoreIssue(null);
  }, []);

  const {
    activeItem,
    canRun,
    disabledReason,
    failedIds,
    percent,
    phase,
    remaining,
    runtimeLabel,
    summary,
  } = useBatchQueuePresentation({
    busy,
    engineId,
    imageCount: images.length,
    progress,
    result,
    runtime,
    tauri,
  });
  const launchBlockedReason = busy ? disabledReason : (preflightReason ?? disabledReason);
  const canLaunch = canRun && !preflightReason;

  return (
    <div {...stylex.props(styles.screen)}>
      <input
        ref={fileInput}
        type="file"
        hidden
        multiple
        accept=".bmp,.jpeg,.jpg,.png,.tif,.tiff,.webp,image/*"
        onChange={(event) => addBrowserFiles(event.target.files)}
      />
      <output
        {...stylex.props(styles.localNotice)}
        aria-busy={runtime.status === "checking"}
        aria-live="polite"
      >
        <span {...stylex.props(styles.noticeLead)}>
          <Lock aria-hidden="true" size={15} />
          File d’attente persistante sur ce Mac · aucun service cloud.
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

      {restoreIssue ? (
        <BatchRestoreNotice
          busy={restoreBusy || busy}
          issue={restoreIssue}
          relocating={relocating}
          onForget={forgetRestore}
          onRelocate={() => void relocateRestore()}
          onRetry={() => void retryRestore()}
        />
      ) : null}

      {error ? (
        <div {...stylex.props(styles.errorBar)} role="alert">
          <AlertTriangle aria-hidden="true" size={17} />
          <span>{error}</span>
        </div>
      ) : null}

      <section {...stylex.props(styles.workspace)} aria-busy={busy}>
        <BatchQueuePane
          state={state}
          busy={busy}
          tauri={tauri}
          images={images}
          result={result}
          summary={summary}
          dragging={dragging}
          scale={scale}
          progress={progress}
          percent={percent}
          phase={phase}
          activeItem={activeItem}
          preparationProgress={preparationProgress}
          preparationReport={preparationReport}
          onOpenBatch={() => void openBatch()}
          onChooseImages={() => void chooseImages()}
          onChooseFolder={(recursive) => void chooseFolder(recursive)}
          onPause={() => void pause()}
          onCancel={() => void cancel()}
          onDraggingChange={setDragging}
          onBrowserFiles={addBrowserFiles}
          onRememberDimensions={rememberDimensions}
          onDismissPreparationReport={clearPreparationReport}
          onRetryPreparation={() => void retryPreparationIssues()}
          onRemoveImage={(path) =>
            setImages((current) => current.filter((entry) => entry.path !== path))
          }
          onRemoveImages={(paths) => {
            const drop = new Set(paths);
            setImages((current) => current.filter((entry) => !drop.has(entry.path)));
            setItemOverlayPaths((current) => omitPathsFromSet(current, drop));
            setItemGeometryOverlayPaths((current) => omitPathsFromSet(current, drop));
            setItemFormatOverlays((current) => omitPathsFromMap(current, drop));
          }}
          onToggleItemOverride={(path, enabled) => {
            setItemOverlayPaths((current) => {
              const next = new Set(current);
              if (enabled) next.add(path);
              else next.delete(path);
              return next;
            });
          }}
          overlayPaths={liveOverlayPaths}
          onToggleItemGeometry={(path, enabled) => {
            setItemGeometryOverlayPaths((current) => {
              const next = new Set(current);
              if (enabled) next.add(path);
              else next.delete(path);
              return next;
            });
          }}
          geometryOverlayPaths={liveGeometryOverlayPaths}
          outputFormat={outputFormat}
          formatOverlays={liveFormatOverlays}
          preflightIssues={preflightIssues}
          onItemFormatChange={(path, format) => {
            setItemFormatOverlays((current) => {
              const next = new Map(current);
              if (format === null) next.delete(path);
              else next.set(path, format);
              return next;
            });
          }}
          onApplySelectionOverlays={({ paths, geometry, format, sharpening }) => {
            const selected = new Set(paths);
            if (geometry !== undefined) {
              setItemGeometryOverlayPaths((current) =>
                applyOverlayFlagToSelection(current, selected, geometry),
              );
            }
            if (format !== undefined) {
              setItemFormatOverlays((current) =>
                applyFormatToSelection(current, selected, format, outputFormat),
              );
            }
            if (sharpening !== undefined) {
              setItemOverlayPaths((current) =>
                applyOverlayFlagToSelection(current, selected, sharpening),
              );
            }
          }}
          engineId={engineId}
          treatmentProfile={treatmentProfile}
          onMoveImage={(path, direction) =>
            setImages((current) => moveBatchImage(current, path, direction))
          }
          onReveal={(path) =>
            void revealOutput(path).catch((reason) => setError(batchQueueErrorMessage(reason)))
          }
          onRetry={(itemId) => {
            if (result) void runRequest(result.batchDirectory, [itemId]);
          }}
          portalContainer={dialogPortal}
        />

        <BatchQueueSidebar
          busy={busy}
          domain={domain}
          images={images}
          runtime={runtime}
          engineId={engineId}
          treatmentProfile={treatmentProfile}
          onEngineChange={selectEngine}
          presetId={presetId}
          onPresetSelect={selectPreset}
          onExportRecipe={() => void exportRecipe()}
          onImportRecipe={() => void importRecipe()}
          recipeState={recipeState}
          scale={scale}
          onScaleChange={setScale}
          outputFormat={outputFormat}
          onOutputFormatChange={setOutputFormat}
          outputRoot={outputRoot}
          onChooseDestination={() => void chooseDestination()}
          projection={projection}
          resourceProjection={resourceProjection}
          canRun={canLaunch}
          disabledReason={launchBlockedReason}
          onRun={() => void runRequest()}
          result={result}
          summary={summary}
          tauri={tauri}
          remaining={remaining}
          onResume={() => {
            if (result) void runRequest(result.batchDirectory, failedIds);
          }}
          onNewQueue={() => {
            setResult(null);
            setImages([]);
            setError(null);
          }}
          workspaceMode={workspaceMode}
        />
      </section>
      <div ref={dialogPortal} />
    </div>
  );
}
