import { getCurrentWebview } from "@tauri-apps/api/webview";
import * as stylex from "@stylexjs/stylex";
import { AlertTriangle, CircleStop, ImagePlus, ImageUp, Lock } from "lucide-react";
import {
  type Dispatch,
  type SetStateAction,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import { ActivitySpinner } from "../ActivitySpinner";
import { isTauriRuntime } from "../evidence/io";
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
import type {
  ImageSource,
  OutputFormat,
  RuntimeState,
  UpscaleDomain,
  UpscaleEngineId,
  UpscaleProgressEvent,
  UpscaleSession,
  UpscaleVariant,
} from "./types";
import { VariantComparisonDialog } from "./VariantComparisonDialog";
import { UpscaleSettings } from "./UpscaleSettings";
import { type Dimensions, UpscaleStage } from "./UpscaleStage";
import { upscaleStyles as styles } from "./upscaleStyles";
import { upscaleResourceProjection } from "./resourceProjection";
import { RuntimeDiagnostic } from "./RuntimeDiagnostic";
import { useRuntimeState } from "./useRuntimeState";
import { useUpscalePresetSelection } from "./useUpscalePresetSelection";
import { useVariantComparison } from "./useVariantComparison";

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

function useNativeDrop(
  tauri: boolean,
  loadTauriPath: (path: string) => Promise<void>,
  setDragging: Dispatch<SetStateAction<boolean>>,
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
  chooseDestination,
  domain,
  engineId,
  outputFormat,
  outputRoot,
  runtime,
  scale,
  session,
  onSucceeded,
  setOutputDimensions,
  setSession,
  tauri,
}: {
  chooseDestination: () => Promise<string | null>;
  domain: UpscaleDomain;
  engineId: UpscaleEngineId;
  outputFormat: OutputFormat;
  outputRoot: string | null;
  runtime: RuntimeState;
  scale: 2 | 4;
  session: UpscaleSession;
  onSucceeded: (variant: UpscaleVariant) => void;
  setOutputDimensions: Dispatch<SetStateAction<Dimensions | null>>;
  setSession: Dispatch<SetStateAction<UpscaleSession>>;
  tauri: boolean;
}) {
  const cancelledOperations = useRef(new Set<string>());

  const run = useCallback(async () => {
    const source = sourceFromSession(session);
    if (!source) return;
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
          scale,
          outputFormat,
          engineId,
          domain,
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
      setOutputDimensions(null);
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
    scale,
    session,
    setOutputDimensions,
    setSession,
    tauri,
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

export function UpscaleScreen({ workspaceMode }: { workspaceMode: WorkspaceMode }) {
  const tauri = isTauriRuntime();
  const fileInput = useRef<HTMLInputElement>(null);
  const dialogPortal = useRef<HTMLDivElement>(null);
  const [session, setSession] = useState<UpscaleSession>({ status: "empty" });
  const {
    closeComparison,
    comparisonTrigger,
    openComparison,
    rememberVariant,
    resetVariants,
    variants,
  } = useVariantComparison();
  const { retryRuntime, runtime } = useRuntimeState(tauri);
  const [scale, setScale] = useState<2 | 4>(2);
  const { engineId, preset, presetId, selectEngine, selectPreset } = useUpscalePresetSelection();
  const [outputFormat, setOutputFormat] = useState<OutputFormat>("png");
  const [outputRoot, setOutputRoot] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const [inputDimensions, setInputDimensions] = useState<Dimensions | null>(null);
  const [outputDimensions, setOutputDimensions] = useState<Dimensions | null>(null);
  const isRunning = session.status === "running";

  const loadTauriPath = useCallback(
    async (path: string) => {
      resetVariants();
      setSession({ status: "preparing" });
      setInputDimensions(null);
      setOutputDimensions(null);
      try {
        const image = await prepareImage(path);
        setSession({
          status: "ready",
          source: { kind: "tauri", image, previewUrl: localImageUrl(image.path) },
        });
      } catch (reason) {
        setSession({ status: "failed", source: null, message: errorMessage(reason) });
      }
    },
    [resetVariants],
  );

  const loadBrowserFile = useCallback(
    async (file: File | null) => {
      if (!file) return;
      if (!acceptsImageName(file.name)) {
        setSession({
          status: "failed",
          source: null,
          message: "Format non pris en charge. Utilise PNG, JPEG, WebP, TIFF ou BMP.",
        });
        return;
      }
      resetVariants();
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
      } catch (reason) {
        setSession({ status: "failed", source: null, message: errorMessage(reason) });
      }
    },
    [resetVariants],
  );

  useNativeDrop(tauri, loadTauriPath, setDragging, setSession, isRunning);

  const chooseSource = useCallback(async () => {
    if (!tauri) {
      fileInput.current?.click();
      return;
    }
    try {
      const path = await chooseInputImage();
      if (path) await loadTauriPath(path);
    } catch (reason) {
      setSession({ status: "failed", source: null, message: errorMessage(reason) });
    }
  }, [loadTauriPath, tauri]);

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
  }, [session, tauri]);

  const { cancel, run } = useUpscaleExecution({
    chooseDestination,
    domain: preset.domain,
    engineId,
    outputFormat,
    outputRoot,
    runtime,
    scale,
    session,
    onSucceeded: rememberVariant,
    setOutputDimensions,
    setSession,
    tauri,
  });

  const reset = useCallback(() => {
    if (fileInput.current) fileInput.current.value = "";
    setInputDimensions(null);
    setOutputDimensions(null);
    resetVariants();
    setSession({ status: "empty" });
  }, [resetVariants]);

  const prepareAnotherVersion = useCallback(() => {
    const source = sourceFromSession(session);
    if (!source) return;
    setOutputDimensions(null);
    setSession({ status: "ready", source });
  }, [session]);

  const source = sourceFromSession(session);
  const result = session.status === "succeeded" ? session.result : null;
  const outputSource =
    session.status === "succeeded"
      ? {
          image: { fileName: fileName(session.result.outputPath) },
          previewUrl: session.outputPreviewUrl,
        }
      : null;
  const expectedOutputName = source
    ? outputFileName(source.image.fileName, scale, outputFormat)
    : null;
  const expectedDimensions = scaledDimensions(inputDimensions, scale);
  const resourceProjection = useMemo(
    () =>
      upscaleResourceProjection(
        expectedDimensions ? expectedDimensions.width * expectedDimensions.height : 0,
        runtime.status === "ready" ? runtime.probe.totalMemoryBytes : null,
      ),
    [expectedDimensions, runtime],
  );
  const engineProbes = runtime.status === "ready" ? runtime.probe.engines : [];
  const selectedEngine = engineProbes.find((engine) => engine.engineId === engineId);
  const actionDisabled =
    !tauri || runtime.status !== "ready" || !selectedEngine?.available || isRunning;
  const actionExplanation = useMemo(() => {
    if (!tauri) return "Le traitement réel est disponible dans l’app macOS.";
    if (runtime.status === "checking") return "Vérification du runtime local en cours…";
    if (runtime.status === "unavailable") return runtime.detail;
    if (!selectedEngine?.available) {
      return selectedEngine?.detail ?? "Ce moteur n’est pas disponible sur ce Mac.";
    }
    return null;
  }, [runtime, selectedEngine, tauri]);

  const runtimeLabel =
    runtime.status === "ready"
      ? `Raster Upscale ${runtime.probe.version ?? ""} · ${runtime.probe.source ?? "runtime local"}`
      : runtime.status === "checking"
        ? "Vérification du runtime…"
        : "Runtime indisponible";

  return (
    <div {...stylex.props(styles.screen)}>
      <input
        ref={fileInput}
        id="upscale-file-input"
        type="file"
        hidden
        accept=".bmp,.jpeg,.jpg,.png,.tif,.tiff,.webp,image/*"
        tabIndex={-1}
        onChange={(event) => void loadBrowserFile(event.target.files?.item(0) ?? null)}
      />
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
        <RuntimeDiagnostic canRetry={tauri} onRetry={retryRuntime} runtime={runtime} />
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
            inputDimensions={inputDimensions}
            isRunning={isRunning}
            cancelError={session.status === "running" ? session.cancelError : undefined}
            cancelRequested={session.status === "running" && session.cancelRequested}
            onCancel={() => void cancel()}
            onInputDimensions={setInputDimensions}
            onOutputDimensions={setOutputDimensions}
            onReset={reset}
            outputDimensions={outputDimensions}
            outputSource={outputSource}
            progress={session.status === "running" ? session.progress : null}
            startedAtMs={session.status === "running" ? session.startedAtMs : null}
            resultScale={result?.scale ?? null}
            scale={scale}
            source={source}
          />

          <UpscaleSettings
            actionDisabled={actionDisabled}
            actionExplanation={actionExplanation}
            engineId={engineId}
            engineProbes={engineProbes}
            expectedDimensions={expectedDimensions}
            expectedOutputName={expectedOutputName}
            isRunning={isRunning}
            onChooseDestination={() => void chooseDestination()}
            onCompareVariants={openComparison}
            onCreateAnother={prepareAnotherVersion}
            onPresetSelect={selectPreset}
            onReveal={() => {
              if (result) void revealOutput(result.outputPath);
            }}
            onRun={() => void run()}
            outputFormat={outputFormat}
            outputRoot={outputRoot}
            presetId={presetId}
            resourceProjection={resourceProjection}
            result={result}
            scale={scale}
            setOutputFormat={setOutputFormat}
            setEngineId={selectEngine}
            setScale={setScale}
            tauri={tauri}
            variantCount={variants.length}
            workspaceMode={workspaceMode}
          />
        </section>
      )}
      <VariantComparisonDialog
        key={
          comparisonTrigger ? variants.map(({ result: item }) => item.runId).join(":") : "closed"
        }
        onClose={closeComparison}
        portalContainer={dialogPortal}
        sourceFileName={source?.image.fileName ?? "image"}
        trigger={comparisonTrigger}
        variants={variants}
      />
      <div ref={dialogPortal} />
    </div>
  );
}
