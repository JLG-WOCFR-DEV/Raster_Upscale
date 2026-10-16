import { Button } from "@base-ui/react/button";
import { Dialog } from "@base-ui/react/dialog";
import * as stylex from "@stylexjs/stylex";
import { AlertTriangle, Check, CircleStop, Pin, ScanSearch, X } from "lucide-react";
import {
  type KeyboardEvent as ReactKeyboardEvent,
  type PointerEvent as ReactPointerEvent,
  type RefObject,
  type UIEvent,
  useCallback,
  useEffect,
  useId,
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
import {
  DEFAULT_AUDITION_COMPARISON_ROI_LABEL,
  MAX_COMPARISON_ROI_LABEL_LENGTH,
  type RetainAuditionComparisonRoiResult,
} from "./comparisonRois";
import { auditionProgressView, nextElapsedSeconds } from "./auditionProgress";
import { formatProgressDuration } from "./format";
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
import {
  AUDITION_PROFILE_DETAILS,
  auditionProfileForLabel,
  displayAuditionProfileLabel,
  type AuditionState,
  useAudition,
} from "./useAudition";
import { useDragToPan } from "./useDragToPan";
import type { Dimensions } from "./UpscaleStage";

function retainStatusMessage(result: RetainAuditionComparisonRoiResult): string {
  if (result.status === "retained") {
    return `${result.roi.label} · retenue pour le comparateur 1:1`;
  }
  if (result.status === "full") {
    return "Huit zones déjà retenues pour cette image.";
  }
  if (result.status === "duplicate") {
    return "Ce nom est déjà utilisé dans la comparaison.";
  }
  return "Cette zone n’est pas reportable vers le comparateur.";
}

function AuditionRetainZone({
  compact,
  onRetain,
  roi,
}: {
  compact?: boolean;
  onRetain: (roi: AuditionPixelRect, label?: string) => RetainAuditionComparisonRoiResult;
  roi: AuditionPixelRect;
}) {
  const inputId = useId();
  const roiKey = `${roi.x}:${roi.y}:${roi.width}:${roi.height}`;
  const [label, setLabel] = useState(DEFAULT_AUDITION_COMPARISON_ROI_LABEL);
  const [status, setStatus] = useState<RetainAuditionComparisonRoiResult | null>(null);
  const [seenRoi, setSeenRoi] = useState(roiKey);
  if (seenRoi !== roiKey) {
    setSeenRoi(roiKey);
    setStatus(null);
  }

  const retain = () => setStatus(onRetain(roi, label));

  return (
    <div {...stylex.props(compact ? styles.retainInline : styles.retainBlock)}>
      <label {...stylex.props(styles.retainFieldLabel)} htmlFor={inputId}>
        Nom de la zone
        <input
          {...stylex.props(styles.retainInput)}
          autoComplete="off"
          id={inputId}
          maxLength={MAX_COMPARISON_ROI_LABEL_LENGTH}
          name="audition-retain-label"
          onChange={(event) => {
            setLabel(event.currentTarget.value);
            setStatus(null);
          }}
          onKeyDown={(event) => {
            if (event.key !== "Enter") return;
            event.preventDefault();
            retain();
          }}
          type="text"
          value={label}
        />
      </label>
      <Button
        {...stylex.props(compact ? styles.secondary : styles.retainAction)}
        type="button"
        onClick={retain}
      >
        <Pin aria-hidden="true" size={16} />
        Retenir cette zone
      </Button>
      {status ? (
        <p
          {...stylex.props(
            styles.retainStatus,
            status.status !== "retained" && styles.retainStatusError,
          )}
          role={status.status === "retained" ? "status" : "alert"}
        >
          {retainStatusMessage(status)}
        </p>
      ) : compact ? null : (
        <p {...stylex.props(styles.retainHint)}>
          Centre relatif et zoom 1:1, sans relancer le traitement. Le nom reste éditable ; il n’est
          jamais déduit du contenu.
        </p>
      )}
    </div>
  );
}

function auditionCandidateMeta(candidate: AuditionCandidateResult, blind: boolean): string {
  if (candidate.status !== "succeeded") return "Traitement indisponible";
  const dimensions = `${candidate.outputWidth ?? 0} × ${candidate.outputHeight ?? 0} px`;
  return blind
    ? dimensions
    : `${dimensions} · ${formatProgressDuration(candidate.durationMs / 1_000)}`;
}

function AuditionCandidateHeader({
  blind,
  candidate,
  displayLabel,
  onSelect,
  selected,
}: {
  blind: boolean;
  candidate: AuditionCandidateResult;
  displayLabel: string;
  onSelect: () => void;
  selected: boolean;
}) {
  const meta = auditionCandidateMeta(candidate, blind);
  let indicator = null;
  if (!blind && candidate.cacheHit) {
    indicator = <span {...stylex.props(styles.cacheBadge)}>cache local</span>;
  } else if (selected) {
    indicator = <Check aria-hidden="true" size={16} />;
  }
  return (
    <header {...stylex.props(styles.resultPaneHeader)}>
      <div>
        <label {...stylex.props(styles.resultPaneTitle, styles.resultChoice)}>
          <input
            {...stylex.props(styles.resultRadio)}
            type="radio"
            name="audition-winner"
            checked={selected}
            disabled={candidate.status !== "succeeded"}
            onChange={onSelect}
          />
          <span>{displayLabel}</span>
        </label>
        <div {...stylex.props(styles.resultPaneMeta)}>{meta}</div>
      </div>
      {indicator}
    </header>
  );
}

function AuditionCandidateViewport({
  displayLabel,
  height,
  mode,
  onScroll,
  outputPath,
  viewportRef,
  width,
}: {
  displayLabel: string;
  height: number;
  mode: "fit" | "one-to-one";
  onScroll: (event: UIEvent<HTMLElement>) => void;
  outputPath: string;
  viewportRef: (element: HTMLElement | null) => void;
  width: number;
}) {
  const oneToOne = mode === "one-to-one";
  const { dragging, panProps } = useDragToPan({ enabled: oneToOne });
  return (
    <div
      ref={viewportRef}
      {...stylex.props(
        styles.resultViewport,
        oneToOne && styles.resultViewportPan,
        dragging && styles.resultViewportDragging,
      )}
      {...panProps}
      onScroll={onScroll}
      aria-label={`${displayLabel}, ${oneToOne ? "taille 1:1, faire glisser pour se déplacer" : "ajusté à la fenêtre"}`}
      data-space-pan-control="true"
    >
      <img
        {...stylex.props(oneToOne ? styles.resultImageOneToOne : styles.resultImageFit)}
        src={localImageUrl(outputPath)}
        alt={`Zone agrandie, résultat ${displayLabel}`}
        draggable={false}
        style={oneToOne ? { width: `${width}px`, height: `${height}px` } : undefined}
      />
    </div>
  );
}

function AuditionResultPane({
  blind,
  candidate,
  displayLabel,
  mode,
  onSelect,
  onScroll,
  selected,
  viewportRef,
}: {
  blind: boolean;
  candidate: AuditionCandidateResult;
  displayLabel: string;
  mode: "fit" | "one-to-one";
  onSelect: () => void;
  onScroll: (event: UIEvent<HTMLElement>) => void;
  selected: boolean;
  viewportRef: (element: HTMLElement | null) => void;
}) {
  const available = candidate.status === "succeeded" && candidate.outputPath;

  return (
    <section
      {...stylex.props(styles.resultPane, selected && styles.resultPaneSelected)}
      aria-label={`Résultat ${displayLabel}`}
    >
      <AuditionCandidateHeader
        blind={blind}
        candidate={candidate}
        displayLabel={displayLabel}
        onSelect={onSelect}
        selected={selected}
      />
      {available ? (
        <AuditionCandidateViewport
          displayLabel={displayLabel}
          height={candidate.outputHeight ?? 0}
          mode={mode}
          onScroll={onScroll}
          outputPath={available}
          viewportRef={viewportRef}
          width={candidate.outputWidth ?? 0}
        />
      ) : (
        <output {...stylex.props(styles.resultFailure)}>
          {candidate.error ?? "Ce traitement n’a pas produit de résultat vérifiable."}
        </output>
      )}
    </section>
  );
}

function AuditionOriginalPane({
  mode,
  onScroll,
  result,
  viewportRef,
}: {
  mode: "fit" | "one-to-one";
  onScroll: (event: UIEvent<HTMLElement>) => void;
  result: AuditionResult;
  viewportRef: (element: HTMLElement | null) => void;
}) {
  const { dragging, panProps } = useDragToPan({ enabled: mode === "one-to-one" });
  const width = result.plan.outputRoi.width;
  const height = result.plan.outputRoi.height;
  return (
    <section {...stylex.props(styles.resultPane)} aria-label="Zone source originale">
      <header {...stylex.props(styles.resultPaneHeader)}>
        <div>
          <div {...stylex.props(styles.resultPaneTitle)}>Original</div>
          <div {...stylex.props(styles.resultPaneMeta)}>
            {result.plan.roi.width} × {result.plan.roi.height} px source
          </div>
        </div>
      </header>
      <div
        ref={viewportRef}
        {...stylex.props(
          styles.resultViewport,
          mode === "one-to-one" && styles.resultViewportPan,
          dragging && styles.resultViewportDragging,
        )}
        {...panProps}
        aria-label={`Original, ${mode === "one-to-one" ? "taille de comparaison 1:1, faire glisser pour se déplacer" : "ajusté à la fenêtre"}`}
        data-space-pan-control="true"
        onScroll={onScroll}
      >
        <img
          {...stylex.props(
            mode === "one-to-one" ? styles.resultImageOneToOne : styles.resultImageFit,
            styles.originalImage,
          )}
          src={localImageUrl(result.crop.sourceRoiPath)}
          alt="Zone source originale agrandie à la taille de comparaison"
          draggable={false}
          style={mode === "one-to-one" ? { width: `${width}px`, height: `${height}px` } : undefined}
        />
      </div>
    </section>
  );
}

function AuditionOverlayPane({
  candidate,
  difference,
  displayLabel,
  mode,
  position,
  result,
}: {
  candidate: AuditionCandidateResult;
  difference: boolean;
  displayLabel: string;
  mode: "fit" | "one-to-one";
  position: number;
  result: AuditionResult;
}) {
  const { dragging, panProps } = useDragToPan({ enabled: mode === "one-to-one" });
  const width = candidate.outputWidth ?? result.plan.outputRoi.width;
  const height = candidate.outputHeight ?? result.plan.outputRoi.height;
  const imageStyle =
    mode === "one-to-one" ? { width: `${width}px`, height: `${height}px` } : undefined;
  const sharedImageStyle =
    mode === "one-to-one" ? styles.resultImageOneToOne : styles.resultImageFit;
  return (
    <section
      {...stylex.props(styles.overlayPane)}
      aria-label={difference ? `Différence ${displayLabel}` : `Wipe ${displayLabel}`}
    >
      <div
        {...stylex.props(
          styles.resultViewport,
          styles.overlayViewport,
          difference && styles.differenceViewport,
          mode === "one-to-one" && styles.resultViewportPan,
          dragging && styles.resultViewportDragging,
        )}
        {...panProps}
        aria-label={`${difference ? "Différence RVB écran" : "Comparaison Wipe"}, ${displayLabel}`}
        data-space-pan-control="true"
      >
        <div
          {...stylex.props(styles.overlayPlane)}
          style={mode === "one-to-one" ? { width: `${width}px`, height: `${height}px` } : undefined}
        >
          <img
            {...stylex.props(sharedImageStyle, styles.overlayImage, styles.originalImage)}
            src={localImageUrl(result.crop.sourceRoiPath)}
            alt=""
            aria-hidden="true"
            draggable={false}
            style={imageStyle}
          />
          <img
            {...stylex.props(
              sharedImageStyle,
              styles.overlayImage,
              difference ? styles.differenceImage : styles.wipeImage,
            )}
            src={localImageUrl(candidate.outputPath!)}
            alt={difference ? `Différence visuelle de ${displayLabel}` : `Résultat ${displayLabel}`}
            draggable={false}
            style={
              difference
                ? imageStyle
                : { ...imageStyle, clipPath: `inset(0 ${100 - position}% 0 0)` }
            }
          />
          {!difference ? (
            <span
              {...stylex.props(styles.wipeDivider)}
              aria-hidden="true"
              style={{ left: `${position}%` }}
            />
          ) : null}
        </div>
      </div>
    </section>
  );
}

function shuffledCandidates(candidates: AuditionCandidateResult[]): AuditionCandidateResult[] {
  const shuffled = [...candidates];
  const random = new Uint32Array(Math.max(1, shuffled.length));
  crypto.getRandomValues(random);
  for (let index = shuffled.length - 1; index > 0; index -= 1) {
    const target = random[index] % (index + 1);
    [shuffled[index], shuffled[target]] = [shuffled[target], shuffled[index]];
  }
  return shuffled;
}

function AuditionResults({
  onPrepare,
  onRetain,
  result,
  onRestart,
}: {
  onPrepare: (profile: AuditionProfile, label: string) => void;
  onRetain: (roi: AuditionPixelRect, label?: string) => RetainAuditionComparisonRoiResult;
  result: AuditionResult;
  onRestart: () => void;
}) {
  const [mode, setMode] = useState<"fit" | "one-to-one">("fit");
  const [view, setView] = useState<"versions" | "wipe" | "differences">("versions");
  const [wipePosition, setWipePosition] = useState(50);
  const [blind, setBlind] = useState(true);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [blindOrder] = useState(() => shuffledCandidates(result.candidates));
  const [focusedId, setFocusedId] = useState(
    () => blindOrder.find((candidate) => candidate.status === "succeeded")?.candidateId ?? null,
  );
  const viewports = useRef(new Map<string, HTMLElement>());
  const synchronizing = useRef(false);
  const succeeded = result.candidates.filter(
    (candidate) => candidate.status === "succeeded",
  ).length;
  const candidates = blind ? blindOrder : result.candidates;
  const selected = result.candidates.find((candidate) => candidate.candidateId === selectedId);
  const selectedProfile = selected ? auditionProfileForLabel(selected.label) : null;
  const focused =
    result.candidates.find(
      (candidate) => candidate.candidateId === focusedId && candidate.status === "succeeded",
    ) ?? result.candidates.find((candidate) => candidate.status === "succeeded");
  const successfulCandidates = candidates.filter((candidate) => candidate.status === "succeeded");
  const displayLabel = (candidate: AuditionCandidateResult) => {
    if (!blind) return displayAuditionProfileLabel(candidate.label);
    const index = blindOrder.findIndex((item) => item.candidateId === candidate.candidateId);
    return `Version ${String.fromCharCode(65 + Math.max(0, index))}`;
  };
  const synchronizeScroll = (event: UIEvent<HTMLElement>) => {
    if (mode !== "one-to-one" || synchronizing.current) return;
    const source = event.currentTarget;
    const maxX = source.scrollWidth - source.clientWidth;
    const maxY = source.scrollHeight - source.clientHeight;
    synchronizing.current = true;
    for (const viewport of viewports.current.values()) {
      if (viewport === source) continue;
      const targetMaxX = viewport.scrollWidth - viewport.clientWidth;
      const targetMaxY = viewport.scrollHeight - viewport.clientHeight;
      viewport.scrollLeft = maxX > 0 ? (source.scrollLeft / maxX) * targetMaxX : 0;
      viewport.scrollTop = maxY > 0 ? (source.scrollTop / maxY) * targetMaxY : 0;
    }
    window.requestAnimationFrame(() => {
      synchronizing.current = false;
    });
  };
  const attachViewport = (id: string) => (element: HTMLElement | null) => {
    if (element) viewports.current.set(id, element);
    else viewports.current.delete(id);
  };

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
          <span {...stylex.props(styles.resultMeta)}>
            crop privé {result.crop.cropSha256.slice(0, 12)}… ·{" "}
            {result.cropCacheHit ? "cache vérifié" : "créé pour cet essai"}
          </span>
        </div>
        <div {...stylex.props(styles.resultToolbarControls)}>
          <div {...stylex.props(styles.resultModes)} aria-label="Mode de comparaison">
            {(
              [
                ["versions", "Côte à côte"],
                ["wipe", "Wipe"],
                ["differences", "Différences"],
              ] as const
            ).map(([value, label]) => (
              <Button
                key={value}
                {...stylex.props(styles.resultMode, view === value && styles.resultModeActive)}
                aria-pressed={view === value}
                onClick={() => setView(value)}
              >
                {label}
              </Button>
            ))}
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
          <Button
            {...stylex.props(styles.blindToggle, blind && styles.blindToggleActive)}
            aria-pressed={blind}
            onClick={() => setBlind((current) => !current)}
          >
            {blind ? "Révéler les noms" : "Comparer à l’aveugle"}
          </Button>
        </div>
      </div>
      {view === "versions" ? (
        <div {...stylex.props(styles.resultGrid)}>
          <AuditionOriginalPane
            mode={mode}
            onScroll={synchronizeScroll}
            result={result}
            viewportRef={attachViewport("original")}
          />
          {candidates.map((candidate) => (
            <AuditionResultPane
              key={candidate.candidateId}
              blind={blind}
              candidate={candidate}
              displayLabel={displayLabel(candidate)}
              mode={mode}
              onScroll={synchronizeScroll}
              onSelect={() => {
                setSelectedId(candidate.candidateId);
                setFocusedId(candidate.candidateId);
              }}
              selected={candidate.candidateId === selectedId}
              viewportRef={attachViewport(candidate.candidateId)}
            />
          ))}
        </div>
      ) : focused ? (
        <div {...stylex.props(styles.overlayWorkspace)}>
          <div {...stylex.props(styles.overlayToolbar)}>
            <span {...stylex.props(styles.overlayLabel)}>
              Comparer avec {displayLabel(focused)}
            </span>
            <div {...stylex.props(styles.focusChoices)} aria-label="Version à inspecter">
              {successfulCandidates.map((candidate) => (
                <Button
                  key={candidate.candidateId}
                  {...stylex.props(
                    styles.focusChoice,
                    candidate.candidateId === focused.candidateId && styles.focusChoiceActive,
                  )}
                  aria-pressed={candidate.candidateId === focused.candidateId}
                  onClick={() => setFocusedId(candidate.candidateId)}
                >
                  {displayLabel(candidate)}
                </Button>
              ))}
            </div>
            {view === "wipe" ? (
              <label {...stylex.props(styles.wipeControl)}>
                <span>Séparateur {wipePosition} %</span>
                <input
                  type="range"
                  min="0"
                  max="100"
                  value={wipePosition}
                  onChange={(event) => setWipePosition(Number(event.currentTarget.value))}
                />
              </label>
            ) : (
              <span {...stylex.props(styles.differenceLegend)}>RVB écran · noir = identique</span>
            )}
          </div>
          <AuditionOverlayPane
            candidate={focused}
            difference={view === "differences"}
            displayLabel={displayLabel(focused)}
            mode={mode}
            position={wipePosition}
            result={result}
          />
        </div>
      ) : (
        <output {...stylex.props(styles.resultFailure)}>Aucun résultat comparable.</output>
      )}
      <footer {...stylex.props(styles.resultFooterStack)}>
        <AuditionRetainZone compact onRetain={onRetain} roi={result.plan.roi} />
        <div {...stylex.props(styles.resultFooter)}>
          <p {...stylex.props(styles.resultHint)}>
            À 1:1, glissez directement dans chaque image — ou maintenez Espace puis glissez. Ton
            choix prépare les réglages ; il ne lance jamais le rendu complet.
          </p>
          <div {...stylex.props(styles.resultActions)}>
            <Button {...stylex.props(styles.secondary)} onClick={onRestart}>
              Tester une autre zone
            </Button>
            <Button
              {...stylex.props(styles.prepareTreatment)}
              disabled={!selected || !selectedProfile}
              onClick={() => {
                if (selected && selectedProfile) {
                  onPrepare(selectedProfile, displayAuditionProfileLabel(selected.label));
                }
              }}
            >
              <Check aria-hidden="true" size={16} />
              Préparer ce traitement
            </Button>
          </div>
        </div>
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

function AuditionElapsed({ reported }: { reported: number | null }) {
  const safeReported = Math.max(0, reported ?? 0);
  const [clock, setClock] = useState({ reported: safeReported, extras: 0 });
  if (clock.reported !== safeReported) {
    setClock({ reported: safeReported, extras: 0 });
  }
  useEffect(() => {
    const started = Date.now();
    const id = window.setInterval(() => {
      setClock((current) => ({
        ...current,
        extras: Math.max(0, (Date.now() - started) / 1000),
      }));
    }, 1000);
    return () => window.clearInterval(id);
  }, [safeReported]);
  const displayed = nextElapsedSeconds(0, clock.reported, clock.extras);
  return (
    <p {...stylex.props(styles.progressText)}>{`${formatProgressDuration(displayed)} écoulées`}</p>
  );
}

function AuditionProgress({
  onCancel,
  state,
}: {
  onCancel: () => void;
  state: Extract<AuditionState, { status: "running" }>;
}) {
  const view = auditionProgressView(state.progress);
  const candidateProgress =
    state.progress.unit === "candidates" &&
    state.progress.total !== null &&
    state.progress.current !== null;
  return (
    <div {...stylex.props(styles.progressCard)}>
      <div {...stylex.props(styles.progressIcon)}>
        <ActivitySpinner size={26} />
      </div>
      <h3 {...stylex.props(styles.progressTitle)}>{view.phaseLabel}</h3>
      <p {...stylex.props(styles.progressText)}>{view.candidateSummary ?? view.phaseDetail}</p>
      <AuditionElapsed reported={state.progress.elapsedSeconds} />
      {view.message ? <p {...stylex.props(styles.progressText)}>{view.message}</p> : null}
      <progress
        {...stylex.props(styles.progress)}
        aria-label={
          candidateProgress
            ? "Traitements de zone terminés"
            : view.determinate
              ? `Progression de phase : ${view.phaseLabel}`
              : `Progression indéterminée : ${view.phaseLabel}`
        }
        max={
          view.determinate || candidateProgress ? (state.progress.total ?? undefined) : undefined
        }
        value={
          view.determinate || candidateProgress ? (state.progress.current ?? undefined) : undefined
        }
      />
      <Button {...stylex.props(styles.cancel)} disabled={state.cancelRequested} onClick={onCancel}>
        {state.cancelRequested ? (
          <ActivitySpinner size={15} />
        ) : (
          <CircleStop aria-hidden="true" size={15} />
        )}
        {state.cancelRequested ? "Annulation demandée…" : "Annuler l’audition"}
      </Button>
      {state.cancelError ? (
        <p {...stylex.props(styles.error)} role="alert">
          {state.cancelError}
        </p>
      ) : null}
    </div>
  );
}

function AuditionConfiguration({
  dimensions,
  mfluxAvailable,
  mfluxUnavailableReason,
  onProfileToggle,
  onRetain,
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
  mfluxUnavailableReason: string;
  onProfileToggle: (profile: AuditionProfile) => void;
  onRetain: (roi: AuditionPixelRect, label?: string) => RetainAuditionComparisonRoiResult;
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

        <AuditionRetainZone onRetain={onRetain} roi={roi} />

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
                      {unavailable ? mfluxUnavailableReason : item.detail}
                    </span>
                  </span>
                </label>
              );
            })}
          </div>
          {profileSet.has("seedvr2-balanced") ? (
            <p {...stylex.props(styles.warning)}>
              <AlertTriangle aria-hidden="true" size={14} />
              Créatif IA est expérimental et peut inventer des détails. L’app ne le présente jamais
              comme fidèle par défaut. Il reste refusé sur un document.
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
  onPrepareTreatment,
  onRetainZone,
  portalContainer,
  runtime,
  scale,
  source,
  trigger,
}: {
  dimensions: Dimensions;
  domain: UpscaleDomain;
  onClose: () => void;
  onPrepareTreatment: (profile: AuditionProfile, label: string) => void;
  onRetainZone: (roi: AuditionPixelRect, label?: string) => RetainAuditionComparisonRoiResult;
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
    domain === "photo" &&
    runtime.probe.engines.some(
      (engine) => engine.engineId === "mflux-seedvr2-3b" && engine.available,
    );
  const mfluxUnavailableReason =
    domain !== "photo"
      ? "Créatif IA est réservé aux photos. Un document reste en Fidèle ou Texte / illustration (Lanczos, pas d’OCR)."
      : "Moteur IA local indisponible sur ce Mac.";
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
              <AuditionResults
                result={audition.state.result}
                onPrepare={onPrepareTreatment}
                onRetain={onRetainZone}
                onRestart={audition.restart}
              />
            ) : audition.state.status === "running" ? (
              <div {...stylex.props(styles.body)}>
                <div {...stylex.props(styles.previewColumn)}>
                  <div {...stylex.props(styles.sectionHeader)}>
                    <h3 {...stylex.props(styles.sectionTitle)}>Zone conservée pendant l’attente</h3>
                    <span {...stylex.props(styles.sectionMeta)}>
                      x {roi.x} · y {roi.y}
                    </span>
                  </div>
                  <SelectionCanvas
                    disabled
                    dimensions={dimensions}
                    onRoiChange={updateRoi}
                    previewUrl={source.previewUrl}
                    roi={roi}
                  />
                  <p {...stylex.props(styles.selectionHint)}>
                    {source.image.fileName} · {roi.width} × {roi.height} px · {scale}×
                  </p>
                </div>
                <aside {...stylex.props(styles.settings)} aria-label="Progression de l’audition">
                  <AuditionProgress
                    state={audition.state}
                    onCancel={() => void audition.cancel()}
                  />
                </aside>
              </div>
            ) : (
              <AuditionConfiguration
                dimensions={dimensions}
                mfluxAvailable={mfluxAvailable}
                mfluxUnavailableReason={mfluxUnavailableReason}
                onProfileToggle={audition.toggleProfile}
                onRetain={onRetainZone}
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
