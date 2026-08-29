import { getCurrentWebview } from "@tauri-apps/api/webview";
import * as stylex from "@stylexjs/stylex";
import { AlertTriangle, ImagePlus, ImageUp, LoaderCircle, Lock } from "lucide-react";
import {
  type Dispatch,
  type SetStateAction,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import { isTauriRuntime } from "../evidence/io";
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
  executeUpscale,
  localImageUrl,
  prepareImage,
  probeRuntime,
  revealOutput,
} from "./io";
import type { ImageSource, OutputFormat, RuntimeState, UpscaleSession } from "./types";
import { UpscaleSettings } from "./UpscaleSettings";
import { type Dimensions, UpscaleStage } from "./UpscaleStage";
import { upscaleStyles as styles } from "./upscaleStyles";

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
  if (session.status === "ready" || session.status === "running" || session.status === "succeeded")
    return session.source;
  return session.status === "failed" ? session.source : null;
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

function useNativeDrop(
  tauri: boolean,
  loadTauriPath: (path: string) => Promise<void>,
  setDragging: Dispatch<SetStateAction<boolean>>,
  setSession: Dispatch<SetStateAction<UpscaleSession>>,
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
  }, [loadTauriPath, setDragging, setSession, tauri]);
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
      type="button"
      aria-label="Déposer ou choisir une image à agrandir"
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
          {loading ? <LoaderCircle size={30} /> : <ImageUp size={30} />}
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

export function UpscaleScreen() {
  const tauri = isTauriRuntime();
  const fileInput = useRef<HTMLInputElement>(null);
  const [session, setSession] = useState<UpscaleSession>({ status: "empty" });
  const runtime = useRuntimeState(tauri);
  const [scale, setScale] = useState<2 | 4>(2);
  const [outputFormat, setOutputFormat] = useState<OutputFormat>("png");
  const [outputRoot, setOutputRoot] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const [inputDimensions, setInputDimensions] = useState<Dimensions | null>(null);
  const [outputDimensions, setOutputDimensions] = useState<Dimensions | null>(null);

  const loadTauriPath = useCallback(async (path: string) => {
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
  }, []);

  const loadBrowserFile = useCallback(async (file: File | null) => {
    if (!file) return;
    if (!acceptsImageName(file.name)) {
      setSession({
        status: "failed",
        source: null,
        message: "Format non pris en charge. Utilise PNG, JPEG, WebP, TIFF ou BMP.",
      });
      return;
    }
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
  }, []);

  useNativeDrop(tauri, loadTauriPath, setDragging, setSession);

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
    setSession({ status: "running", source, outputRoot: destination, scale });
    try {
      const result = await executeUpscale({
        inputPath: source.image.path,
        outputRoot: destination,
        scale,
        outputFormat,
      });
      setOutputDimensions(null);
      setSession({
        status: "succeeded",
        source,
        outputRoot: destination,
        result,
        outputPreviewUrl: localImageUrl(result.outputPath),
      });
    } catch (reason) {
      setSession({ status: "failed", source, message: errorMessage(reason) });
    }
  }, [chooseDestination, outputFormat, outputRoot, runtime, scale, session, tauri]);

  const reset = useCallback(() => {
    if (fileInput.current) fileInput.current.value = "";
    setInputDimensions(null);
    setOutputDimensions(null);
    setSession({ status: "empty" });
  }, []);

  const prepareAnotherVersion = useCallback(() => {
    const source = sourceFromSession(session);
    if (!source) return;
    setOutputDimensions(null);
    setSession({ status: "ready", source });
  }, [session]);

  const source = sourceFromSession(session);
  const isRunning = session.status === "running";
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
  const actionDisabled = !tauri || runtime.status !== "ready" || isRunning;
  const actionExplanation = useMemo(() => {
    if (!tauri) return "Le traitement réel est disponible dans l’app macOS.";
    if (runtime.status === "checking") return "Vérification du runtime local en cours…";
    if (runtime.status === "unavailable") return runtime.detail;
    return null;
  }, [runtime, tauri]);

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
      <output {...stylex.props(styles.localNotice)}>
        <span {...stylex.props(styles.localNoticeLead)}>
          <Lock {...stylex.props(styles.localNoticeIcon)} aria-hidden="true" size={15} />
          Image et résultat restent sur ce Mac. Aucun envoi réseau.
        </span>
        <span {...stylex.props(styles.runtimeText)}>{runtimeLabel}</span>
      </output>

      {session.status === "failed" ? (
        <div {...stylex.props(styles.errorBar)} role="alert">
          <AlertTriangle aria-hidden="true" size={17} />
          <span>{session.message}</span>
        </div>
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
            onInputDimensions={setInputDimensions}
            onOutputDimensions={setOutputDimensions}
            onReset={reset}
            outputDimensions={outputDimensions}
            outputSource={outputSource}
            resultScale={result?.scale ?? null}
            scale={scale}
            source={source}
          />

          <UpscaleSettings
            actionDisabled={actionDisabled}
            actionExplanation={actionExplanation}
            expectedDimensions={expectedDimensions}
            expectedOutputName={expectedOutputName}
            isRunning={isRunning}
            onChooseDestination={() => void chooseDestination()}
            onCreateAnother={prepareAnotherVersion}
            onReveal={() => {
              if (result) void revealOutput(result.outputPath);
            }}
            onRun={() => void run()}
            outputFormat={outputFormat}
            outputRoot={outputRoot}
            result={result}
            scale={scale}
            setOutputFormat={setOutputFormat}
            setScale={setScale}
            tauri={tauri}
          />
        </section>
      )}
    </div>
  );
}
