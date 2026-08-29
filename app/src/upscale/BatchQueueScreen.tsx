import { getCurrentWebview } from "@tauri-apps/api/webview";
import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import {
  AlertTriangle,
  Check,
  CircleStop,
  Clock3,
  FileImage,
  FolderOpen,
  ImagePlus,
  ListRestart,
  LoaderCircle,
  Lock,
  Play,
  RotateCcw,
  Trash2,
  X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { isTauriRuntime } from "../evidence/io";
import { batchProgressOutcome } from "./batchProgress";
import { fileName, formatBytes, formatDuration, progressPercentage, progressPhase } from "./format";
import {
  cancelUpscale,
  chooseBatchDirectory,
  chooseInputImages,
  chooseOutputDirectory,
  executeUpscaleBatch,
  inspectUpscaleBatch,
  prepareImage,
  probeRuntime,
  revealOutput,
} from "./io";
import { batchQueueStyles as styles } from "./batchQueueStyles";
import type {
  OutputFormat,
  PreparedImage,
  RuntimeState,
  UpscaleBatchItem,
  UpscaleBatchResult,
  UpscaleEngineId,
  UpscaleProgressEvent,
} from "./types";

const LAST_BATCH_KEY = "raster-upscale:last-batch";
const MAX_BATCH_IMAGES = 200;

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

function statusLabel(status: UpscaleBatchItem["status"], active: boolean): string {
  if (active) return "En cours";
  return {
    pending: "En attente",
    running: "En cours",
    succeeded: "Terminée",
    failed: "Échec",
    skipped: "Ignorée",
  }[status];
}

function statusIcon(status: UpscaleBatchItem["status"], active: boolean) {
  if (active || status === "running") return <LoaderCircle aria-hidden="true" size={15} />;
  if (status === "succeeded") return <Check aria-hidden="true" size={15} />;
  if (status === "failed") return <X aria-hidden="true" size={15} />;
  if (status === "skipped") return <CircleStop aria-hidden="true" size={15} />;
  return <Clock3 aria-hidden="true" size={15} />;
}

function QueueItemRow({
  item,
  active,
  busy,
  onReveal,
  onRetry,
}: {
  item: UpscaleBatchItem;
  active: boolean;
  busy: boolean;
  onReveal: (path: string) => void;
  onRetry: (itemId: string) => void;
}) {
  return (
    <li {...stylex.props(styles.itemRow)}>
      <span
        {...stylex.props(
          styles.statusIcon,
          (active || item.status === "running") && styles.statusRunning,
          item.status === "succeeded" && styles.statusSuccess,
          item.status === "failed" && styles.statusFailure,
        )}
      >
        {statusIcon(item.status, active)}
      </span>
      <span {...stylex.props(styles.itemMain)}>
        <strong {...stylex.props(styles.itemName)} title={item.sourcePath}>
          {item.fileName}
        </strong>
        <span {...stylex.props(styles.itemMeta)}>
          {item.sourceWidth} × {item.sourceHeight} → {item.targetWidth} × {item.targetHeight}
          {item.attemptCount > 1 ? ` · ${item.attemptCount} tentatives` : ""}
        </span>
        {item.error ? (
          <span {...stylex.props(styles.itemError)} title={item.error}>
            {item.error}
          </span>
        ) : null}
      </span>
      <span {...stylex.props(styles.itemState)}>{statusLabel(item.status, active)}</span>
      <span {...stylex.props(styles.rowActions)}>
        {item.outputPath ? (
          <Button
            {...stylex.props(styles.smallButton)}
            onClick={() => onReveal(item.outputPath!)}
            disabled={busy}
          >
            <FolderOpen aria-hidden="true" size={14} />
            Finder
          </Button>
        ) : null}
        {item.status === "failed" ? (
          <Button
            {...stylex.props(styles.smallButton)}
            onClick={() => onRetry(item.itemId)}
            disabled={busy}
          >
            <RotateCcw aria-hidden="true" size={14} />
            Réessayer
          </Button>
        ) : null}
      </span>
    </li>
  );
}

export function BatchQueueScreen() {
  const tauri = isTauriRuntime();
  const fileInput = useRef<HTMLInputElement>(null);
  const runtime = useRuntimeState(tauri);
  const [images, setImages] = useState<PreparedImage[]>([]);
  const [state, setState] = useState<QueueState>("idle");
  const [dragging, setDragging] = useState(false);
  const [scale, setScale] = useState<2 | 4>(2);
  const [engineId, setEngineId] = useState<UpscaleEngineId>("lanczos");
  const [outputFormat, setOutputFormat] = useState<OutputFormat>("png");
  const [outputRoot, setOutputRoot] = useState<string | null>(null);
  const [result, setResult] = useState<UpscaleBatchResult | null>(null);
  const [operationId, setOperationId] = useState<string | null>(null);
  const [progress, setProgress] = useState<UpscaleProgressEvent | null>(null);
  const [error, setError] = useState<string | null>(null);
  const busy = state === "running" || state === "cancelling" || state === "preparing";

  const addNativePaths = useCallback(
    async (paths: string[]) => {
      if (!paths.length) return;
      setState("preparing");
      setError(null);
      try {
        const existing = new Set(images.map((image) => image.path));
        const candidates = paths.filter((path) => !existing.has(path));
        if (images.length + candidates.length > MAX_BATCH_IMAGES) {
          throw new Error(`La queue accepte au maximum ${MAX_BATCH_IMAGES} images.`);
        }
        const prepared = await Promise.allSettled(candidates.map((path) => prepareImage(path)));
        const accepted = prepared.flatMap((entry) =>
          entry.status === "fulfilled" ? [entry.value] : [],
        );
        const rejected = prepared.length - accepted.length;
        setImages((current) => [...current, ...accepted]);
        setResult(null);
        if (rejected) setError(`${rejected} élément(s) ignoré(s) : format ou fichier non reconnu.`);
      } catch (reason) {
        setError(errorMessage(reason));
      } finally {
        setState("idle");
      }
    },
    [images],
  );

  const addBrowserFiles = useCallback((files: FileList | null) => {
    if (!files?.length) return;
    const next = [...files].slice(0, MAX_BATCH_IMAGES).map<PreparedImage>((file) => ({
      path: file.name,
      fileName: file.name,
      extension: file.name.split(".").pop()?.toLowerCase() ?? "",
      sizeBytes: file.size,
    }));
    setImages(next);
    setResult(null);
    setError(null);
  }, []);

  useEffect(() => {
    if (!tauri) return;
    let disposed = false;
    let unlisten: (() => void) | null = null;
    getCurrentWebview()
      .onDragDropEvent((event) => {
        if (event.payload.type === "enter" || event.payload.type === "over") setDragging(true);
        if (event.payload.type === "leave") setDragging(false);
        if (event.payload.type === "drop") {
          setDragging(false);
          if (!busy) void addNativePaths(event.payload.paths);
        }
      })
      .then((stop) => {
        if (disposed) stop();
        else unlisten = stop;
      })
      .catch((reason: unknown) => setError(errorMessage(reason)));
    return () => {
      disposed = true;
      unlisten?.();
    };
  }, [addNativePaths, busy, tauri]);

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
      setOperationId(nextOperationId);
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
        setOperationId(null);
      }
    },
    [busy, chooseDestination, engineId, images, outputFormat, outputRoot, scale, tauri],
  );

  const cancel = useCallback(async () => {
    if (!operationId || state !== "running") return;
    setState("cancelling");
    try {
      const accepted = await cancelUpscale(operationId);
      if (!accepted) setError("Le traitement local était déjà terminé.");
    } catch (reason) {
      setError(errorMessage(reason));
      setState("running");
    }
  }, [operationId, state]);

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
  }, [busy, tauri]);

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
  const failedIds =
    result?.items.filter((item) => item.status === "failed").map((item) => item.itemId) ?? [];
  const remaining =
    result?.items.filter((item) => item.status === "failed" || item.status === "pending").length ??
    0;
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
      <output {...stylex.props(styles.localNotice)}>
        <span {...stylex.props(styles.noticeLead)}>
          <Lock aria-hidden="true" size={15} />
          Queue persistante sur ce Mac · aucun service cloud.
        </span>
        <span {...stylex.props(styles.runtimeText)}>{runtimeLabel}</span>
      </output>

      {error ? (
        <div {...stylex.props(styles.errorBar)} role="alert">
          <AlertTriangle aria-hidden="true" size={17} />
          <span>{error}</span>
        </div>
      ) : null}

      <section {...stylex.props(styles.workspace)} aria-busy={busy}>
        <div {...stylex.props(styles.queuePane)}>
          <header {...stylex.props(styles.sectionHeader)}>
            <div>
              <p {...stylex.props(styles.eyebrow)}>Fichiers locaux</p>
              <h2 {...stylex.props(styles.sectionTitle)}>
                {result
                  ? summary
                  : images.length
                    ? `${images.length} image(s) dans la queue`
                    : "Nouvelle queue"}
              </h2>
            </div>
            <div {...stylex.props(styles.headerActions)}>
              <Button
                {...stylex.props(styles.secondaryButton)}
                onClick={() => void openBatch()}
                disabled={busy}
              >
                <ListRestart aria-hidden="true" size={16} />
                Reprendre une queue
              </Button>
              {!result ? (
                <Button
                  {...stylex.props(styles.secondaryButton)}
                  onClick={() => void chooseImages()}
                  disabled={busy}
                >
                  <ImagePlus aria-hidden="true" size={16} />
                  Ajouter
                </Button>
              ) : null}
            </div>
          </header>

          {state === "running" || state === "cancelling" ? (
            <div {...stylex.props(styles.progressCard)} aria-live="polite">
              <div {...stylex.props(styles.progressTop)}>
                <span>
                  <strong>
                    {state === "cancelling" ? "Arrêt à la prochaine frontière sûre" : phase.label}
                  </strong>
                  <span {...stylex.props(styles.progressDetail)}>
                    {progress?.message ?? phase.detail}
                  </span>
                </span>
                <span {...stylex.props(styles.progressValue)}>
                  {percent === null ? "…" : `${percent} %`}
                </span>
              </div>
              <div {...stylex.props(styles.progressTrack)} aria-hidden="true">
                <span
                  {...stylex.props(styles.progressFill)}
                  style={{ width: `${percent ?? 7}%` }}
                />
              </div>
              <Button
                {...stylex.props(styles.stopButton)}
                onClick={() => void cancel()}
                disabled={state === "cancelling"}
              >
                <CircleStop aria-hidden="true" size={15} />
                {state === "cancelling" ? "Arrêt demandé" : "Arrêter"}
              </Button>
            </div>
          ) : null}

          {!result && images.length === 0 ? (
            <button
              {...stylex.props(styles.dropZone, dragging && styles.dropActive)}
              type="button"
              onClick={() => void chooseImages()}
              onDragEnter={(event) => {
                event.preventDefault();
                setDragging(true);
              }}
              onDragOver={(event) => event.preventDefault()}
              onDragLeave={() => setDragging(false)}
              onDrop={(event) => {
                event.preventDefault();
                setDragging(false);
                addBrowserFiles(event.dataTransfer.files);
              }}
            >
              <span {...stylex.props(styles.dropGlyph)}>
                {state === "preparing" ? <LoaderCircle size={26} /> : <FileImage size={26} />}
              </span>
              <strong>{dragging ? "Relâche les images ici" : "Dépose plusieurs images"}</strong>
              <span>Une seule session de moteur, des résultats enregistrés image par image.</span>
              <span {...stylex.props(styles.dropAction)}>Choisir des images</span>
            </button>
          ) : null}

          {!result && images.length ? (
            <ul {...stylex.props(styles.draftList)}>
              {images.map((image) => (
                <li key={image.path} {...stylex.props(styles.draftRow)}>
                  <span {...stylex.props(styles.fileGlyph)}>
                    <FileImage aria-hidden="true" size={17} />
                  </span>
                  <span {...stylex.props(styles.itemMain)}>
                    <strong {...stylex.props(styles.itemName)}>{image.fileName}</strong>
                    <span {...stylex.props(styles.itemMeta)}>
                      {image.extension.toUpperCase()} · {formatBytes(image.sizeBytes)}
                    </span>
                  </span>
                  <Button
                    {...stylex.props(styles.iconButton)}
                    aria-label={`Retirer ${image.fileName}`}
                    onClick={() =>
                      setImages((current) => current.filter((entry) => entry.path !== image.path))
                    }
                    disabled={busy}
                  >
                    <Trash2 aria-hidden="true" size={15} />
                  </Button>
                </li>
              ))}
            </ul>
          ) : null}

          {result ? (
            <ul {...stylex.props(styles.resultList)}>
              {result.items.map((item) => (
                <QueueItemRow
                  key={item.itemId}
                  item={item}
                  active={item.itemId === activeItem && busy}
                  busy={busy}
                  onReveal={(path) =>
                    void revealOutput(path).catch((reason) => setError(errorMessage(reason)))
                  }
                  onRetry={(itemId) => void runRequest(result.batchDirectory, [itemId])}
                />
              ))}
            </ul>
          ) : null}
        </div>

        <aside {...stylex.props(styles.settingsPane)} aria-label="Réglages de la queue">
          {!result ? (
            <>
              <div {...stylex.props(styles.settingsSection)}>
                <span {...stylex.props(styles.fieldLabel)}>Moteur</span>
                <div {...stylex.props(styles.optionStack)}>
                  {(runtime.status === "ready" ? runtime.probe.engines : []).map((engine) => (
                    <label
                      key={engine.engineId}
                      {...stylex.props(
                        styles.engineOption,
                        engineId === engine.engineId && styles.optionSelected,
                      )}
                    >
                      <input
                        {...stylex.props(styles.engineRadio)}
                        type="radio"
                        name="batch-engine"
                        value={engine.engineId}
                        checked={engineId === engine.engineId}
                        onChange={() => setEngineId(engine.engineId)}
                        disabled={busy || !engine.available}
                      />
                      <span {...stylex.props(styles.engineCopy)}>
                        <strong>{engine.label}</strong>
                        <small {...stylex.props(styles.engineMeta)}>
                          {engine.device} · {engine.dtype}
                          {engine.experimental ? " · expérimental" : ""}
                        </small>
                      </span>
                    </label>
                  ))}
                </div>
              </div>
              <div {...stylex.props(styles.settingsSection)}>
                <span {...stylex.props(styles.fieldLabel)}>Facteur</span>
                <div {...stylex.props(styles.segmented)}>
                  {([2, 4] as const).map((value) => (
                    <button
                      key={value}
                      {...stylex.props(styles.segment, scale === value && styles.segmentSelected)}
                      type="button"
                      onClick={() => setScale(value)}
                      disabled={busy}
                    >
                      {value}×
                    </button>
                  ))}
                </div>
              </div>
              <div {...stylex.props(styles.settingsSection)}>
                <label {...stylex.props(styles.fieldLabel)} htmlFor="batch-format">
                  Format de sortie
                </label>
                <select
                  id="batch-format"
                  {...stylex.props(styles.select)}
                  value={outputFormat}
                  onChange={(event) => setOutputFormat(event.target.value as OutputFormat)}
                  disabled={busy}
                >
                  <option value="png">PNG</option>
                  <option value="jpeg">JPEG</option>
                  <option value="webp">WebP</option>
                  <option value="tiff">TIFF</option>
                </select>
              </div>
              <div {...stylex.props(styles.settingsSection)}>
                <span {...stylex.props(styles.fieldLabel)}>Destination</span>
                <Button
                  {...stylex.props(styles.pathButton)}
                  onClick={() => void chooseDestination()}
                  disabled={busy}
                >
                  <FolderOpen aria-hidden="true" size={15} />
                  <span>{outputRoot ? fileName(outputRoot) : "Choisir un dossier"}</span>
                </Button>
                {outputRoot ? (
                  <span {...stylex.props(styles.pathText)} title={outputRoot}>
                    {outputRoot}
                  </span>
                ) : null}
              </div>
              <div {...stylex.props(styles.settingsFooter)}>
                <Button
                  {...stylex.props(styles.primaryButton)}
                  onClick={() => void runRequest()}
                  disabled={!canRun}
                >
                  <Play aria-hidden="true" size={16} />
                  Lancer {images.length ? `${images.length} image(s)` : "la queue"}
                </Button>
                {!canRun ? (
                  <p {...stylex.props(styles.disabledReason)}>
                    {!tauri
                      ? "Ouvre l’app macOS pour lancer le traitement."
                      : runtime.status === "checking"
                        ? "Runtime local en cours de vérification."
                        : runtime.status === "unavailable"
                          ? runtime.detail
                          : !selectedEngine?.available
                            ? selectedEngine?.detail
                            : "Ajoute au moins une image."}
                  </p>
                ) : null}
              </div>
            </>
          ) : (
            <>
              <div {...stylex.props(styles.resultSummary)}>
                <span
                  {...stylex.props(
                    styles.resultStatus,
                    result.status === "succeeded" && styles.resultSuccess,
                  )}
                >
                  {summary}
                </span>
                <dl {...stylex.props(styles.resultFacts)}>
                  <div {...stylex.props(styles.factRow)}>
                    <dt {...stylex.props(styles.factLabel)}>Moteur</dt>
                    <dd {...stylex.props(styles.factValue)}>
                      {result.engineId === "lanczos" ? "Lanczos CPU" : "SeedVR2 / MLX"}
                    </dd>
                  </div>
                  <div {...stylex.props(styles.factRow)}>
                    <dt {...stylex.props(styles.factLabel)}>Réglages</dt>
                    <dd {...stylex.props(styles.factValue)}>
                      {result.scale}× · {result.outputFormat.toUpperCase()}
                    </dd>
                  </div>
                  <div {...stylex.props(styles.factRow)}>
                    <dt {...stylex.props(styles.factLabel)}>Tentative</dt>
                    <dd {...stylex.props(styles.factValue)}>{result.attempts}</dd>
                  </div>
                  {result.durationMs ? (
                    <div {...stylex.props(styles.factRow)}>
                      <dt {...stylex.props(styles.factLabel)}>Durée</dt>
                      <dd {...stylex.props(styles.factValue)}>
                        {formatDuration(result.durationMs)}
                      </dd>
                    </div>
                  ) : null}
                </dl>
              </div>
              <div {...stylex.props(styles.settingsFooter)}>
                {remaining ? (
                  <Button
                    {...stylex.props(styles.primaryButton)}
                    onClick={() => void runRequest(result.batchDirectory, failedIds)}
                    disabled={busy}
                  >
                    <RotateCcw aria-hidden="true" size={16} />
                    Reprendre {remaining} image(s)
                  </Button>
                ) : null}
                <Button
                  {...stylex.props(styles.secondaryButton, styles.fullButton)}
                  onClick={() => {
                    setResult(null);
                    setImages([]);
                    setError(null);
                  }}
                  disabled={busy}
                >
                  <ImagePlus aria-hidden="true" size={16} />
                  Nouvelle queue
                </Button>
                <p {...stylex.props(styles.pathText)} title={result.batchDirectory}>
                  Preuve locale · {result.batchId}
                </p>
              </div>
            </>
          )}
        </aside>
      </section>
    </div>
  );
}
