import * as stylex from "@stylexjs/stylex";
import { AlertTriangle, Lock } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { ActivitySpinner } from "../ActivitySpinner";
import { isTauriRuntime } from "../evidence/io";
import { batchProgressOutcome } from "./batchProgress";
import { batchProjection } from "./batchProjection";
import { moveBatchImage } from "./batchOrder";
import { BatchQueuePane } from "./BatchQueuePane";
import { BatchQueueSidebar } from "./BatchQueueSidebar";
import { progressPercentage, progressPhase } from "./format";
import {
  cancelUpscale,
  chooseBatchDirectory,
  chooseInputImages,
  chooseOutputDirectory,
  executeUpscaleBatch,
  inspectUpscaleBatch,
  probeRuntime,
  revealOutput,
} from "./io";
import { batchQueueStyles as styles } from "./batchQueueStyles";
import { useBatchImageSelection } from "./useBatchImageSelection";
import type {
  OutputFormat,
  RuntimeState,
  UpscaleBatchResult,
  UpscaleEngineProbe,
  UpscaleEngineId,
  UpscaleProgressEvent,
} from "./types";

const LAST_BATCH_KEY = "raster-upscale:last-batch";

type QueueState = "idle" | "preparing" | "running" | "cancelling";

function errorMessage(reason: unknown): string {
  if (reason instanceof Error) return reason.message;
  if (typeof reason === "string") return reason;
  return "La queue locale a échoué sans détail exploitable.";
}

function useRuntimeState(tauri: boolean): RuntimeState {
  const [runtime, setRuntime] = useState<RuntimeState>(
    tauri
      ? { status: "checking" }
      : { status: "unavailable", detail: "Le traitement réel s’exécute dans l’app macOS." },
  );
  useEffect(() => {
    if (!tauri) return;
    let cancelled = false;
    probeRuntime()
      .then((probe) => {
        if (cancelled) return;
        setRuntime(
          probe.available
            ? { status: "ready", probe }
            : { status: "unavailable", detail: probe.detail },
        );
      })
      .catch((reason: unknown) => {
        if (!cancelled) setRuntime({ status: "unavailable", detail: errorMessage(reason) });
      });
    return () => {
      cancelled = true;
    };
  }, [tauri]);
  return runtime;
}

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

export function BatchQueueScreen() {
  const tauri = isTauriRuntime();
  const fileInput = useRef<HTMLInputElement>(null);
  const runtime = useRuntimeState(tauri);
  const [state, setState] = useState<QueueState>("idle");
  const [scale, setScale] = useState<2 | 4>(2);
  const [engineId, setEngineId] = useState<UpscaleEngineId>("lanczos");
  const [outputFormat, setOutputFormat] = useState<OutputFormat>("png");
  const [outputRoot, setOutputRoot] = useState<string | null>(null);
  const [result, setResult] = useState<UpscaleBatchResult | null>(null);
  const operationId = useRef<string | null>(null);
  const [progress, setProgress] = useState<UpscaleProgressEvent | null>(null);
  const [error, setError] = useState<string | null>(null);
  const busy = state === "running" || state === "cancelling" || state === "preparing";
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
    addBrowserFiles,
  } = useBatchImageSelection({
    tauri,
    busy,
    onPreparingChange: handlePreparingChange,
    onResetResult: resetResult,
    onError: setError,
  });
  const projection = useMemo(() => batchProjection(images, scale), [images, scale]);

  useEffect(() => {
    if (!tauri) return;
    const lastBatch = window.localStorage.getItem(LAST_BATCH_KEY);
    if (!lastBatch) return;
    inspectUpscaleBatch(lastBatch)
      .then(setResult)
      .catch(() => window.localStorage.removeItem(LAST_BATCH_KEY));
  }, [tauri]);

  const chooseImages = useCallback(async () => {
    if (!tauri) {
      fileInput.current?.click();
      return;
    }
    try {
      await addNativePaths(await chooseInputImages());
    } catch (reason) {
      setError(errorMessage(reason));
    }
  }, [addNativePaths, tauri]);

  const chooseDestination = useCallback(async () => {
    if (!tauri) return null;
    try {
      const path = await chooseOutputDirectory();
      if (path) setOutputRoot(path);
      return path;
    } catch (reason) {
      setError(errorMessage(reason));
      return null;
    }
  }, [tauri]);

  const runRequest = useCallback(
    async (resumeBatch?: string, rerunItemIds: string[] = []) => {
      if (!tauri || busy) return;
      let request;
      if (resumeBatch) {
        request = { resumeBatch, rerunItemIds } as const;
      } else {
        if (!images.length) return;
        const destination = outputRoot ?? (await chooseDestination());
        if (!destination) return;
        request = {
          inputPaths: images.map((image) => image.path),
          outputRoot: destination,
          scale,
          outputFormat,
          engineId,
        } as const;
      }
      const nextOperationId = crypto.randomUUID();
      setState("running");
      operationId.current = nextOperationId;
      setError(null);
      setProgress({
        operationId: nextOperationId,
        event: "started",
        phase: "launch",
        current: null,
        total: null,
        unit: null,
        elapsedSeconds: 0,
        phaseElapsedSeconds: 0,
        etaSeconds: null,
        etaIsEstimate: false,
        message: "Préparation de la queue locale",
      });
      try {
        const nextResult = await executeUpscaleBatch(request, nextOperationId, (nextProgress) => {
          setProgress(nextProgress);
          const outcome = batchProgressOutcome(nextProgress.message);
          if (!outcome) return;
          setResult((current) =>
            current
              ? {
                  ...current,
                  items: current.items.map((item) =>
                    item.itemId === outcome.itemId
                      ? {
                          ...item,
                          status: outcome.status,
                          error: outcome.status === "succeeded" ? null : item.error,
                          attemptCount: item.attemptCount + 1,
                        }
                      : item,
                  ),
                }
              : current,
          );
        });
        setResult(nextResult);
        setImages([]);
        window.localStorage.setItem(LAST_BATCH_KEY, nextResult.batchDirectory);
      } catch (reason) {
        setError(errorMessage(reason));
      } finally {
        setState("idle");
        operationId.current = null;
      }
    },
    [busy, chooseDestination, engineId, images, outputFormat, outputRoot, scale, setImages, tauri],
  );

  const cancel = useCallback(async () => {
    if (!operationId.current || state !== "running") return;
    setState("cancelling");
    try {
      const accepted = await cancelUpscale(operationId.current);
      if (!accepted) setError("Le traitement local était déjà terminé.");
    } catch (reason) {
      setError(errorMessage(reason));
      setState("running");
    }
  }, [state]);

  const openBatch = useCallback(async () => {
    if (!tauri || busy) return;
    try {
      const path = await chooseBatchDirectory();
      if (!path) return;
      const inspected = await inspectUpscaleBatch(path);
      setResult(inspected);
      setImages([]);
      setError(null);
      window.localStorage.setItem(LAST_BATCH_KEY, inspected.batchDirectory);
    } catch (reason) {
      setError(errorMessage(reason));
    }
  }, [busy, setImages, tauri]);

  const selectedEngine =
    runtime.status === "ready"
      ? runtime.probe.engines.find((engine) => engine.engineId === engineId)
      : null;
  const canRun =
    tauri &&
    images.length > 0 &&
    !busy &&
    runtime.status === "ready" &&
    Boolean(selectedEngine?.available);
  const { failedIds, remaining } = useMemo(() => {
    const next = { failedIds: [] as string[], remaining: 0 };
    for (const item of result?.items ?? []) {
      if (item.status === "failed") next.failedIds.push(item.itemId);
      if (item.status === "failed" || item.status === "pending") next.remaining += 1;
    }
    return next;
  }, [result]);
  const activeItem = currentItemId(progress?.message ?? null);
  const percent = progressPercentage(progress?.current ?? null, progress?.total ?? null);
  const phase = progressPhase(progress?.phase ?? null);
  const runtimeLabel =
    runtime.status === "ready"
      ? `Raster Upscale ${runtime.probe.version ?? ""} · ${runtime.probe.source ?? "runtime local"}`
      : runtime.status === "checking"
        ? "Vérification du runtime…"
        : "Runtime indisponible";
  const summary = useMemo(() => {
    if (!result) return null;
    if (result.status === "succeeded") return `${result.succeeded} image(s) terminée(s)`;
    if (result.status === "interrupted") return `Interrompue · ${remaining} image(s) à reprendre`;
    return `${result.succeeded} terminée(s) · ${result.failed} échec(s)`;
  }, [remaining, result]);
  const disabledReason = runDisabledReason(tauri, busy, runtime, selectedEngine ?? null);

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
          Queue persistante sur ce Mac · aucun service cloud.
        </span>
        <span {...stylex.props(styles.runtimeText)}>
          {runtime.status === "checking" ? <ActivitySpinner size={12} /> : null}
          {runtimeLabel}
        </span>
      </output>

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
          onOpenBatch={() => void openBatch()}
          onChooseImages={() => void chooseImages()}
          onCancel={() => void cancel()}
          onDraggingChange={setDragging}
          onBrowserFiles={addBrowserFiles}
          onRememberDimensions={rememberDimensions}
          onRemoveImage={(path) =>
            setImages((current) => current.filter((entry) => entry.path !== path))
          }
          onMoveImage={(path, direction) =>
            setImages((current) => moveBatchImage(current, path, direction))
          }
          onReveal={(path) =>
            void revealOutput(path).catch((reason) => setError(errorMessage(reason)))
          }
          onRetry={(itemId) => {
            if (result) void runRequest(result.batchDirectory, [itemId]);
          }}
        />

        <BatchQueueSidebar
          busy={busy}
          images={images}
          runtime={runtime}
          engineId={engineId}
          onEngineChange={setEngineId}
          scale={scale}
          onScaleChange={setScale}
          outputFormat={outputFormat}
          onOutputFormatChange={setOutputFormat}
          outputRoot={outputRoot}
          onChooseDestination={() => void chooseDestination()}
          projection={projection}
          canRun={canRun}
          disabledReason={disabledReason}
          onRun={() => void runRequest()}
          result={result}
          summary={summary}
          remaining={remaining}
          onResume={() => {
            if (result) void runRequest(result.batchDirectory, failedIds);
          }}
          onNewQueue={() => {
            setResult(null);
            setImages([]);
            setError(null);
          }}
        />
      </section>
    </div>
  );
}
