import { Button } from "@base-ui/react/button";
import { Dialog } from "@base-ui/react/dialog";
import * as stylex from "@stylexjs/stylex";
import { AlertTriangle, CircleStop, ScanSearch, X } from "lucide-react";
import {
  type KeyboardEvent as ReactKeyboardEvent,
  type PointerEvent as ReactPointerEvent,
  type RefObject,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import { ActivitySpinner } from "../ActivitySpinner";
import {
  auditionSelectionSizes,
  centeredAuditionRoi,
  fitAuditionImage,
  moveAuditionRoi,
  resizeAuditionRoi,
  roiFromFittedPoint,
} from "./auditionSelection";
import { auditionStyles as styles } from "./auditionStyles";
import { formatProgressDuration, progressPercentage, progressPhase } from "./format";
import { localImageUrl } from "./io";
import type {
  AuditionCandidateResult,
  AuditionPixelRect,
  AuditionProfile,
  AuditionResult,
  ImageSource,
  RuntimeState,
  UpscaleDomain,
} from "./types";
import { AUDITION_PROFILE_DETAILS, type AuditionState, useAudition } from "./useAudition";
import { useDragToPan } from "./useDragToPan";
import type { Dimensions } from "./UpscaleStage";

function AuditionResultPane({
  candidate,
  mode,
}: {
  candidate: AuditionCandidateResult;
  mode: "fit" | "one-to-one";
}) {
  const { dragging, panProps } = useDragToPan({ enabled: mode === "one-to-one" });
  const outputWidth = candidate.outputWidth ?? 0;
  const outputHeight = candidate.outputHeight ?? 0;

  return (
    <section {...stylex.props(styles.resultPane)} aria-label={`Résultat ${candidate.label}`}>
      <header {...stylex.props(styles.resultPaneHeader)}>
        <div>
          <div {...stylex.props(styles.resultPaneTitle)}>{candidate.label}</div>
          <div {...stylex.props(styles.resultPaneMeta)}>
            {candidate.status === "succeeded"
              ? `${outputWidth} × ${outputHeight} px · ${formatProgressDuration(candidate.durationMs / 1_000)}`
              : "Traitement indisponible"}
          </div>
        </div>
        {candidate.cacheHit ? <span {...stylex.props(styles.cacheBadge)}>cache local</span> : null}
      </header>
      {candidate.status === "succeeded" && candidate.outputPath ? (
        <div
          {...stylex.props(
            styles.resultViewport,
            mode === "one-to-one" && styles.resultViewportPan,
            dragging && styles.resultViewportDragging,
          )}
          {...panProps}
          aria-label={`${candidate.label}, ${mode === "one-to-one" ? "taille 1:1, faire glisser pour se déplacer" : "ajusté à la fenêtre"}`}
          data-space-pan-control="true"
        >
          <img
            {...stylex.props(
              mode === "one-to-one" ? styles.resultImageOneToOne : styles.resultImageFit,
            )}
            src={localImageUrl(candidate.outputPath)}
            alt={`Zone agrandie avec le traitement ${candidate.label}`}
            draggable={false}
            style={
              mode === "one-to-one"
                ? { width: `${outputWidth}px`, height: `${outputHeight}px` }
                : undefined
            }
          />
        </div>
      ) : (
        <output {...stylex.props(styles.resultFailure)}>
          {candidate.error ?? "Ce traitement n’a pas produit de résultat vérifiable."}
        </output>
      )}
    </section>
  );
}

function AuditionResults({ result, onRestart }: { result: AuditionResult; onRestart: () => void }) {
  const [mode, setMode] = useState<"fit" | "one-to-one">("fit");
  const succeeded = result.candidates.filter(
    (candidate) => candidate.status === "succeeded",
  ).length;

  return (
    <div {...stylex.props(styles.results)}>
      <div {...stylex.props(styles.resultToolbar)}>
        <div {...stylex.props(styles.resultSummary)}>
          <span {...stylex.props(styles.resultTitle)}>
            {result.status === "partial"
              ? `${succeeded} traitements comparables sur ${result.candidates.length}`
              : `${succeeded} traitements comparables`}
          </span>
          <span {...stylex.props(styles.resultMeta)}>
            zone {result.plan.roi.width} × {result.plan.roi.height} px · sortie{" "}
            {result.plan.outputRoi.width} × {result.plan.outputRoi.height} px
          </span>
        </div>
        <div {...stylex.props(styles.resultModes)} aria-label="Taille d’affichage">
          <Button
            {...stylex.props(styles.resultMode, mode === "fit" && styles.resultModeActive)}
            aria-pressed={mode === "fit"}
            onClick={() => setMode("fit")}
          >
            Ajuster
          </Button>
          <Button
            {...stylex.props(styles.resultMode, mode === "one-to-one" && styles.resultModeActive)}
            aria-pressed={mode === "one-to-one"}
            onClick={() => setMode("one-to-one")}
          >
            1:1
          </Button>
        </div>
      </div>
      <div
        {...stylex.props(
          styles.resultGrid,
          result.candidates.length === 3 && styles.resultGridThree,
        )}
      >
        {result.candidates.map((candidate) => (
          <AuditionResultPane key={candidate.candidateId} candidate={candidate} mode={mode} />
        ))}
      </div>
      <footer {...stylex.props(styles.resultFooter)}>
        <p {...stylex.props(styles.resultHint)}>
          À 1:1, glissez directement dans chaque image — ou maintenez Espace puis glissez. Cette
          audition ne lance pas encore le rendu complet et ne désigne aucun gagnant.
        </p>
        <Button {...stylex.props(styles.secondary)} onClick={onRestart}>
          Tester une autre zone
        </Button>
      </footer>
    </div>
  );
}

function SelectionCanvas({
  disabled,
  dimensions,
  onRoiChange,
  previewUrl,
  roi,
}: {
  disabled: boolean;
  dimensions: Dimensions;
  onRoiChange: (roi: AuditionPixelRect) => void;
  previewUrl: string;
  roi: AuditionPixelRect;
}) {
  const canvas = useRef<HTMLButtonElement>(null);
  const activePointer = useRef<number | null>(null);
  const [canvasSize, setCanvasSize] = useState({ width: 1, height: 1 });
  const fit = useMemo(
    () =>
      fitAuditionImage(canvasSize.width, canvasSize.height, dimensions.width, dimensions.height),
    [canvasSize, dimensions],
  );

  useEffect(() => {
    const element = canvas.current;
    if (!element) return;
    const update = () =>
      setCanvasSize({ width: element.clientWidth || 1, height: element.clientHeight || 1 });
    update();
    const observer = new ResizeObserver(update);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const moveToPointer = useCallback(
    (event: Pick<ReactPointerEvent<HTMLButtonElement>, "clientX" | "clientY">) => {
      const element = canvas.current;
      if (!element) return;
      onRoiChange(
        roiFromFittedPoint(
          roi,
          event.clientX,
          event.clientY,
          element.getBoundingClientRect(),
          fit,
          dimensions.width,
          dimensions.height,
        ),
      );
    },
    [dimensions, fit, onRoiChange, roi],
  );

  const handleKeyDown = useCallback(
    (event: ReactKeyboardEvent<HTMLButtonElement>) => {
      const direction = {
        ArrowLeft: [-1, 0],
        ArrowRight: [1, 0],
        ArrowUp: [0, -1],
        ArrowDown: [0, 1],
      }[event.key];
      if (!direction) return;
      const distance = event.shiftKey ? 10 : 1;
      onRoiChange(
        moveAuditionRoi(
          roi,
          roi.x + direction[0] * distance,
          roi.y + direction[1] * distance,
          dimensions.width,
          dimensions.height,
        ),
      );
      event.preventDefault();
    },
    [dimensions, onRoiChange, roi],
  );

  return (
    <button
      ref={canvas}
      {...stylex.props(styles.selectionCanvas)}
      type="button"
      disabled={disabled}
      aria-label={`Zone de test à x ${roi.x}, y ${roi.y}, largeur ${roi.width}, hauteur ${roi.height} pixels. Glisser ou utiliser les flèches pour la déplacer.`}
      aria-describedby="audition-selection-help"
      onKeyDown={handleKeyDown}
      onPointerDown={(event) => {
        if (disabled || event.button !== 0 || !event.isPrimary) return;
        activePointer.current = event.pointerId;
        event.currentTarget.setPointerCapture(event.pointerId);
        moveToPointer(event);
        event.preventDefault();
      }}
      onPointerMove={(event) => {
        if (activePointer.current === event.pointerId) moveToPointer(event);
      }}
      onPointerUp={(event) => {
        if (activePointer.current !== event.pointerId) return;
        activePointer.current = null;
        if (event.currentTarget.hasPointerCapture(event.pointerId)) {
          event.currentTarget.releasePointerCapture(event.pointerId);
        }
      }}
      onPointerCancel={() => {
        activePointer.current = null;
      }}
    >
      <img
        {...stylex.props(styles.sourceImage)}
        src={previewUrl}
        alt=""
        draggable={false}
        style={{ left: fit.left, top: fit.top, width: fit.width, height: fit.height }}
      />
      <span
        {...stylex.props(styles.roi)}
        aria-hidden="true"
        style={{
          left: fit.left + roi.x * fit.scale,
          top: fit.top + roi.y * fit.scale,
          width: roi.width * fit.scale,
          height: roi.height * fit.scale,
        }}
      >
        <span {...stylex.props(styles.roiBadge)}>
          {roi.width} × {roi.height} px
        </span>
      </span>
    </button>
  );
}

function AuditionProgress({
  onCancel,
  state,
}: {
  onCancel: () => void;
  state: Extract<AuditionState, { status: "running" }>;
}) {
  const phase = progressPhase(state.progress.phase);
  const percentage = progressPercentage(state.progress.current, state.progress.total);
  return (
    <div {...stylex.props(styles.progressPanel)}>
      <div {...stylex.props(styles.progressCard)}>
        <div {...stylex.props(styles.progressIcon)}>
          <ActivitySpinner size={26} />
        </div>
        <h3 {...stylex.props(styles.progressTitle)}>{phase.label}</h3>
        <p {...stylex.props(styles.progressText)}>
          {phase.detail}
          {percentage === null ? "" : ` · ${percentage} %`}
        </p>
        <progress
          {...stylex.props(styles.progress)}
          aria-label={`Progression : ${phase.label}`}
          max={state.progress.total ?? undefined}
          value={
            state.progress.total !== null && state.progress.current !== null
              ? state.progress.current
              : undefined
          }
        />
        <Button
          {...stylex.props(styles.cancel)}
          disabled={state.cancelRequested}
          onClick={onCancel}
        >
          {state.cancelRequested ? (
            <ActivitySpinner size={15} />
          ) : (
            <CircleStop aria-hidden="true" size={15} />
          )}
          {state.cancelRequested ? "Annulation…" : "Annuler l’audition"}
        </Button>
        {state.cancelError ? (
          <p {...stylex.props(styles.error)} role="alert">
            {state.cancelError}
          </p>
        ) : null}
      </div>
    </div>
  );
}

function AuditionConfiguration({
  dimensions,
  mfluxAvailable,
  onProfileToggle,
  onRoiChange,
  onRun,
  profileSet,
  roi,
  runtimeReady,
  scale,
  selectionSizes,
  source,
  state,
}: {
  dimensions: Dimensions;
  mfluxAvailable: boolean;
  onProfileToggle: (profile: AuditionProfile) => void;
  onRoiChange: (roi: AuditionPixelRect) => void;
  onRun: () => void;
  profileSet: ReadonlySet<AuditionProfile>;
  roi: AuditionPixelRect;
  runtimeReady: boolean;
  scale: 2 | 4;
  selectionSizes: number[];
  source: ImageSource;
  state: Exclude<AuditionState, { status: "ready" | "running" }>;
}) {
  return (
    <div {...stylex.props(styles.body)}>
      <div {...stylex.props(styles.previewColumn)}>
        <div {...stylex.props(styles.sectionHeader)}>
          <h3 {...stylex.props(styles.sectionTitle)}>1. Place la zone révélatrice</h3>
          <span {...stylex.props(styles.sectionMeta)}>
            x {roi.x} · y {roi.y}
          </span>
        </div>
        <SelectionCanvas
          disabled={false}
          dimensions={dimensions}
          onRoiChange={onRoiChange}
          previewUrl={source.previewUrl}
          roi={roi}
        />
        <p id="audition-selection-help" {...stylex.props(styles.selectionHint)}>
          Clique ou glisse pour déplacer la zone. Au clavier : flèches 1 px, Maj + flèches 10 px.
          Choisis un détail, du texte ou une texture difficile.
        </p>
      </div>
      <aside {...stylex.props(styles.settings)} aria-label="Réglages de l’audition">
        <fieldset {...stylex.props(styles.fieldGroup)}>
          <legend {...stylex.props(styles.legend)}>Taille de la zone source</legend>
          <div {...stylex.props(styles.segmented)}>
            {selectionSizes.map((size) => (
              <Button
                key={size}
                {...stylex.props(styles.segment, roi.width === size && styles.segmentActive)}
                aria-pressed={roi.width === size}
                onClick={() =>
                  onRoiChange(resizeAuditionRoi(roi, size, dimensions.width, dimensions.height))
                }
              >
                {size} px
              </Button>
            ))}
          </div>
        </fieldset>

        <fieldset {...stylex.props(styles.fieldGroup, styles.fieldGroupSpaced)}>
          <legend {...stylex.props(styles.legend)}>2. Compare 2 ou 3 traitements</legend>
          <div {...stylex.props(styles.candidateList)}>
            {AUDITION_PROFILE_DETAILS.map((item) => {
              const unavailable = item.profile === "seedvr2-balanced" && !mfluxAvailable;
              return (
                <label
                  key={item.profile}
                  {...stylex.props(styles.candidateLabel, unavailable && styles.candidateDisabled)}
                >
                  <input
                    {...stylex.props(styles.checkbox)}
                    type="checkbox"
                    checked={profileSet.has(item.profile)}
                    disabled={unavailable}
                    onChange={() => onProfileToggle(item.profile)}
                  />
                  <span {...stylex.props(styles.candidateCopy)}>
                    <span {...stylex.props(styles.candidateName)}>{item.label}</span>
                    <span {...stylex.props(styles.candidateDetail)}>
                      {unavailable ? "Moteur IA local indisponible sur ce Mac." : item.detail}
                    </span>
                  </span>
                </label>
              );
            })}
          </div>
          {profileSet.has("seedvr2-balanced") ? (
            <p {...stylex.props(styles.warning)}>
              <AlertTriangle aria-hidden="true" size={14} />
              Photo IA est expérimental et peut inventer des détails. L’app ne le présente jamais
              comme fidèle par défaut.
            </p>
          ) : null}
        </fieldset>

        <Button
          {...stylex.props(styles.primary)}
          disabled={profileSet.size < 2 || !runtimeReady}
          onClick={onRun}
        >
          <ScanSearch aria-hidden="true" size={17} />
          Lancer {profileSet.size} traitements locaux
        </Button>
        <p {...stylex.props(styles.helper)}>
          Sortie prévue : {roi.width * scale} × {roi.height * scale} px à {scale}×. Rien n’est
          envoyé en ligne.
        </p>
        {state.status === "cancelled" ? (
          <output {...stylex.props(styles.error)}>
            Audition annulée. Aucun rendu complet n’a été lancé.
          </output>
        ) : state.status === "failed" ? (
          <p {...stylex.props(styles.error)} role="alert">
            {state.message}
          </p>
        ) : null}
      </aside>
    </div>
  );
}

export function AuditionDialog({
  dimensions,
  domain,
  onClose,
  portalContainer,
  runtime,
  scale,
  source,
  trigger,
}: {
  dimensions: Dimensions;
  domain: UpscaleDomain;
  onClose: () => void;
  portalContainer: RefObject<HTMLDivElement | null>;
  runtime: RuntimeState;
  scale: 2 | 4;
  source: ImageSource;
  trigger: HTMLButtonElement;
}) {
  const title = useRef<HTMLHeadingElement>(null);
  const selectionSizes = useMemo(
    () => auditionSelectionSizes(dimensions.width, dimensions.height),
    [dimensions],
  );
  const defaultSize = selectionSizes.includes(256)
    ? 256
    : (selectionSizes.at(-1) ?? Math.min(dimensions.width, dimensions.height));
  const [roi, setRoi] = useState(() =>
    centeredAuditionRoi(dimensions.width, dimensions.height, defaultSize),
  );
  const runtimeReady = runtime.status === "ready";
  const audition = useAudition({
    domain,
    inputPath: source.image.path,
    roi,
    runtimeReady,
    scale,
  });
  const mfluxAvailable =
    runtimeReady &&
    runtime.probe.engines.some(
      (engine) => engine.engineId === "mflux-seedvr2-3b" && engine.available,
    );
  const updateRoi = useCallback(
    (next: AuditionPixelRect) => {
      setRoi(next);
      audition.invalidateResult();
    },
    [audition],
  );

  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open && !audition.running) onClose();
      }}
    >
      <Dialog.Portal container={portalContainer}>
        <Dialog.Backdrop {...stylex.props(styles.backdrop)} />
        <Dialog.Viewport {...stylex.props(styles.viewport)}>
          <Dialog.Popup
            {...stylex.props(styles.popup)}
            finalFocus={() => trigger}
            initialFocus={() => title.current}
          >
            <header {...stylex.props(styles.header)}>
              <span {...stylex.props(styles.headerGlyph)} aria-hidden="true">
                <ScanSearch size={19} />
              </span>
              <div {...stylex.props(styles.headerCopy)}>
                <Dialog.Title ref={title} {...stylex.props(styles.title)} tabIndex={-1}>
                  Tester une zone
                </Dialog.Title>
                <Dialog.Description {...stylex.props(styles.description)}>
                  {source.image.fileName} · comparaison locale avant le rendu complet
                </Dialog.Description>
              </div>
              <Dialog.Close
                {...stylex.props(styles.close)}
                aria-label="Fermer l’audition locale"
                disabled={audition.running}
              >
                <X aria-hidden="true" size={18} />
              </Dialog.Close>
            </header>

            {audition.state.status === "ready" ? (
              <AuditionResults result={audition.state.result} onRestart={audition.restart} />
            ) : audition.state.status === "running" ? (
              <AuditionProgress state={audition.state} onCancel={() => void audition.cancel()} />
            ) : (
              <AuditionConfiguration
                dimensions={dimensions}
                mfluxAvailable={mfluxAvailable}
                onProfileToggle={audition.toggleProfile}
                onRoiChange={updateRoi}
                onRun={() => void audition.run()}
                profileSet={audition.profileSet}
                roi={roi}
                runtimeReady={runtimeReady}
                scale={scale}
                selectionSizes={selectionSizes}
                source={source}
                state={audition.state}
              />
            )}
          </Dialog.Popup>
        </Dialog.Viewport>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
