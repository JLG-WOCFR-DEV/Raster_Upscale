import { Button } from "@base-ui/react/button";
import { getCurrentWebview } from "@tauri-apps/api/webview";
import * as stylex from "@stylexjs/stylex";
import {
  AlertTriangle,
  CheckCircle2,
  Cpu,
  FolderOpen,
  ImagePlus,
  ImageUp,
  LoaderCircle,
  Lock,
  RotateCcw,
  ShieldCheck,
  X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { isTauriRuntime } from "../evidence/io";
import { acceptsImageName, fileExtension, fileName, formatBytes, formatDuration } from "./format";
import {
  chooseInputImage,
  chooseOutputDirectory,
  executeUpscale,
  localImageUrl,
  prepareImage,
  probeRuntime,
  revealOutput,
} from "./io";
import type { ImageSource, RuntimeState, UpscaleSession } from "./types";
import { upscaleStyles as styles } from "./upscaleStyles";

type Dimensions = { width: number; height: number };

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

function ImagePreview({
  label,
  source,
  dimensions,
  onDimensions,
}: {
  label: string;
  source: ImageSource | { image: { fileName: string }; previewUrl: string };
  dimensions: Dimensions | null;
  onDimensions: (dimensions: Dimensions) => void;
}) {
  return (
    <figure {...stylex.props(styles.imageFrame)}>
      <figcaption {...stylex.props(styles.imageLabel)}>{label}</figcaption>
      <img
        {...stylex.props(styles.image)}
        src={source.previewUrl}
        alt={`${label} : ${source.image.fileName}`}
        onLoad={(event) =>
          onDimensions({
            width: event.currentTarget.naturalWidth,
            height: event.currentTarget.naturalHeight,
          })
        }
      />
      {dimensions ? (
        <span {...stylex.props(styles.dimensions)}>
          {dimensions.width} × {dimensions.height} px
        </span>
      ) : null}
    </figure>
  );
}

export function UpscaleScreen() {
  const tauri = isTauriRuntime();
  const fileInput = useRef<HTMLInputElement>(null);
  const browserObjectUrl = useRef<string | null>(null);
  const [session, setSession] = useState<UpscaleSession>({ status: "empty" });
  const [runtime, setRuntime] = useState<RuntimeState>(
    tauri
      ? { status: "checking" }
      : { status: "unavailable", detail: "Le traitement réel s’exécute dans l’app macOS." },
  );
  const [scale, setScale] = useState<2 | 4>(2);
  const [outputRoot, setOutputRoot] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const [inputDimensions, setInputDimensions] = useState<Dimensions | null>(null);
  const [outputDimensions, setOutputDimensions] = useState<Dimensions | null>(null);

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

  useEffect(
    () => () => {
      if (browserObjectUrl.current) URL.revokeObjectURL(browserObjectUrl.current);
    },
    [],
  );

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

  const loadBrowserFile = useCallback((file: File | null) => {
    if (!file) return;
    if (!acceptsImageName(file.name)) {
      setSession({
        status: "failed",
        source: null,
        message: "Format non pris en charge. Utilise PNG, JPEG, WebP, TIFF ou BMP.",
      });
      return;
    }
    if (browserObjectUrl.current) URL.revokeObjectURL(browserObjectUrl.current);
    const previewUrl = URL.createObjectURL(file);
    browserObjectUrl.current = previewUrl;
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
  }, []);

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
  }, [loadTauriPath, tauri]);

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
  }, [chooseDestination, outputRoot, runtime, scale, session, tauri]);

  const reset = useCallback(() => {
    if (browserObjectUrl.current) {
      URL.revokeObjectURL(browserObjectUrl.current);
      browserObjectUrl.current = null;
    }
    if (fileInput.current) fileInput.current.value = "";
    setInputDimensions(null);
    setOutputDimensions(null);
    setSession({ status: "empty" });
  }, []);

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
        onChange={(event) => loadBrowserFile(event.target.files?.item(0) ?? null)}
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
          onBrowserDrop={loadBrowserFile}
        />
      ) : (
        <section {...stylex.props(styles.workspace)} aria-busy={isRunning}>
          <div {...stylex.props(styles.stage)}>
            <div {...stylex.props(styles.stageHeader)}>
              <div {...stylex.props(styles.stageFile)}>
                <span {...stylex.props(styles.stageFileName)}>{source.image.fileName}</span>
                <span {...stylex.props(styles.stageFileMeta)}>
                  {source.image.extension.toUpperCase()} · {formatBytes(source.image.sizeBytes)}
                </span>
              </div>
              <Button
                {...stylex.props(styles.iconButton)}
                aria-label="Retirer l’image et recommencer"
                onClick={reset}
                disabled={isRunning}
              >
                <X aria-hidden="true" size={17} />
              </Button>
            </div>
            <div
              {...stylex.props(styles.previewGrid, outputSource && styles.compareGrid)}
              aria-label={outputSource ? "Comparaison avant et après" : "Aperçu de la source"}
            >
              <ImagePreview
                label="Avant"
                source={source}
                dimensions={inputDimensions}
                onDimensions={setInputDimensions}
              />
              {outputSource ? (
                <ImagePreview
                  label={`Après · ${result?.scale ?? scale}×`}
                  source={outputSource}
                  dimensions={outputDimensions}
                  onDimensions={setOutputDimensions}
                />
              ) : null}
            </div>
            {isRunning ? (
              <output {...stylex.props(styles.runningOverlay)} aria-live="polite">
                <div>
                  <LoaderCircle
                    {...stylex.props(styles.runningIcon)}
                    aria-hidden="true"
                    size={28}
                  />
                  <h2 {...stylex.props(styles.runningTitle)}>Upscale local en cours</h2>
                  <p {...stylex.props(styles.runningText)}>
                    Lanczos travaille sur CPU. Le fichier source reste intact et la sortie est
                    écrite dans le dossier choisi.
                  </p>
                </div>
              </output>
            ) : null}
          </div>

          <aside {...stylex.props(styles.settings)} aria-label="Réglages de l’upscale">
            <h2 {...stylex.props(styles.settingsTitle)}>
              {result ? "Upscale terminé" : "Préparer l’upscale"}
            </h2>
            <p {...stylex.props(styles.settingsIntro)}>
              {result
                ? "La sortie et sa preuve locale sont enregistrées ensemble dans la destination."
                : "Un réglage simple, une destination locale, puis le moteur produit le fichier."}
            </p>

            <fieldset
              {...stylex.props(styles.settingSection, styles.settingFieldset)}
              disabled={isRunning}
            >
              <legend {...stylex.props(styles.settingLabel)}>Facteur d’agrandissement</legend>
              <div {...stylex.props(styles.segment)}>
                {([2, 4] as const).map((factor) => (
                  <Button
                    key={factor}
                    {...stylex.props(
                      styles.segmentButton,
                      scale === factor && styles.segmentActive,
                    )}
                    aria-pressed={scale === factor}
                    onClick={() => setScale(factor)}
                  >
                    {factor}×
                  </Button>
                ))}
              </div>
              <p {...stylex.props(styles.settingHint)}>
                {scale === 2
                  ? "Rapide, idéal pour doubler la définition."
                  : "Quatre fois plus large et plus haut."}
              </p>
            </fieldset>

            <div {...stylex.props(styles.settingSection)}>
              <div {...stylex.props(styles.settingLabel)}>Destination</div>
              <Button
                {...stylex.props(styles.destinationButton)}
                onClick={() => void chooseDestination()}
                disabled={isRunning || !tauri}
              >
                <FolderOpen aria-hidden="true" size={16} />
                <span {...stylex.props(styles.destinationPath)}>
                  {outputRoot ?? (tauri ? "Choisir au lancement" : "Disponible dans l’app macOS")}
                </span>
              </Button>
              <p {...stylex.props(styles.settingHint)}>
                Une nouvelle session est créée dans ce dossier ; l’original n’est jamais remplacé.
              </p>
            </div>

            <div {...stylex.props(styles.settingSection)}>
              <div {...stylex.props(styles.settingLabel)}>Moteur</div>
              <div {...stylex.props(styles.engineRow)}>
                <Cpu {...stylex.props(styles.engineIcon)} aria-hidden="true" size={17} />
                <span {...stylex.props(styles.engineName)}>Lanczos · CPU</span>
                <span {...stylex.props(styles.engineMeta)}>macOS · uint8 · local</span>
              </div>
              <p {...stylex.props(styles.settingHint)}>
                Compatible avec tous les Mac. L’optimisation Apple/MLX viendra comme moteur séparé.
              </p>
            </div>

            {!result ? (
              <>
                <Button
                  {...stylex.props(styles.primaryAction)}
                  onClick={() => void run()}
                  disabled={actionDisabled}
                  aria-describedby={actionExplanation ? "upscale-disabled-reason" : undefined}
                >
                  {isRunning ? (
                    <LoaderCircle aria-hidden="true" size={18} />
                  ) : (
                    <ImageUp aria-hidden="true" size={18} />
                  )}
                  {isRunning
                    ? "Upscale en cours…"
                    : outputRoot
                      ? `Créer la version ${scale}×`
                      : `Choisir le dossier et créer en ${scale}×`}
                </Button>
                {actionExplanation ? (
                  <p {...stylex.props(styles.disabledExplanation)} id="upscale-disabled-reason">
                    {actionExplanation}
                  </p>
                ) : null}
              </>
            ) : (
              <div {...stylex.props(styles.resultBlock)} aria-live="polite">
                <div {...stylex.props(styles.resultHeader)}>
                  <CheckCircle2 aria-hidden="true" size={18} />
                  <span {...stylex.props(styles.resultTitle)}>Fichier créé</span>
                </div>
                <dl {...stylex.props(styles.resultFacts)}>
                  <dt {...stylex.props(styles.resultTerm)}>Sortie</dt>
                  <dd {...stylex.props(styles.resultValue)}>{fileName(result.outputPath)}</dd>
                  <dt {...stylex.props(styles.resultTerm)}>Durée</dt>
                  <dd {...stylex.props(styles.resultValue)}>{formatDuration(result.durationMs)}</dd>
                  <dt {...stylex.props(styles.resultTerm)}>Runtime</dt>
                  <dd {...stylex.props(styles.resultValue)}>
                    {result.runtime.runtimeId ?? result.runtime.provider ?? "Lanczos CPU"}
                  </dd>
                  <dt {...stylex.props(styles.resultTerm)}>Preuve</dt>
                  <dd {...stylex.props(styles.resultValue)}>{result.reproducibilityStatus}</dd>
                </dl>
                <Button
                  {...stylex.props(styles.primaryAction)}
                  onClick={() => void revealOutput(result.outputPath)}
                >
                  <FolderOpen aria-hidden="true" size={17} />
                  Afficher dans le Finder
                </Button>
                <Button {...stylex.props(styles.secondaryAction)} onClick={reset}>
                  <RotateCcw aria-hidden="true" size={16} />
                  Upscaler une autre image
                </Button>
              </div>
            )}

            <div {...stylex.props(styles.settingSection)}>
              <div {...stylex.props(styles.engineRow)}>
                <ShieldCheck {...stylex.props(styles.engineIcon)} aria-hidden="true" size={17} />
                <span {...stylex.props(styles.engineName)}>Original préservé</span>
                <span {...stylex.props(styles.engineMeta)}>sortie et journal séparés</span>
              </div>
            </div>
          </aside>
        </section>
      )}
    </div>
  );
}
