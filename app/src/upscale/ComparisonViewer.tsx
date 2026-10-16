import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import { Hand, MoveHorizontal } from "lucide-react";
import { useCallback, useId, useRef, useState, type KeyboardEvent, type UIEvent } from "react";

import type { Dimensions } from "./UpscaleStage";
import { ImageInspectorControls } from "./ImageInspectorControls";
import { INSPECTOR_ARROW_HINT, type InspectorZoom } from "./imageInspector";
import { imageInspectorStyles } from "./imageInspectorStyles";
import { ImageInspectorViewport } from "./ImageInspectorViewport";
import { upscaleStyles as styles } from "./upscaleStyles";
import { useSpacePressed } from "./useDragToPan";
import { useInspectorView } from "./useInspectorView";

type ComparisonMode = "single" | "wipe" | "split";

interface ComparisonSource {
  image: { fileName: string; path?: string };
  previewUrl: string;
}

interface ComparisonViewerProps {
  after: ComparisonSource;
  afterDimensions: Dimensions | null;
  before: ComparisonSource;
  beforeDimensions: Dimensions | null;
  onAfterDimensions: (dimensions: Dimensions) => void;
  onBeforeDimensions: (dimensions: Dimensions) => void;
  scale: 2 | 4 | null;
}

const comparisonModes: Array<{ id: ComparisonMode; label: string }> = [
  { id: "single", label: "Résultat" },
  { id: "wipe", label: "Wipe" },
  { id: "split", label: "Côte à côte" },
];

function dimensionsLabel(dimensions: Dimensions | null): string {
  return dimensions ? `${dimensions.width} × ${dimensions.height} px` : "Dimensions en lecture";
}

function ComparisonImage({
  alt,
  dimensions,
  onDimensions,
  probe = false,
  source,
}: {
  alt: string;
  dimensions: Dimensions | null;
  onDimensions: (dimensions: Dimensions) => void;
  probe?: boolean;
  source: ComparisonSource;
}) {
  return (
    <img
      {...stylex.props(imageInspectorStyles.image)}
      src={source.previewUrl}
      alt={alt}
      draggable={false}
      data-inspector-probe-image={probe ? "true" : undefined}
      onLoad={(event) => {
        if (dimensions) return;
        onDimensions({
          width: event.currentTarget.naturalWidth,
          height: event.currentTarget.naturalHeight,
        });
      }}
    />
  );
}

function ComparisonToolbar({
  cancelPendingCenterRestore,
  effectiveZoom,
  mode,
  onFit,
  onModeChange,
  onOneToOne,
  onShowOriginalChange,
  onSynchronizedChange,
  onZoomChange,
  panHintId,
  showOriginal,
  spacePressed,
  synchronized,
  zoom,
}: {
  cancelPendingCenterRestore: () => void;
  effectiveZoom: number;
  mode: ComparisonMode;
  onFit: () => void;
  onModeChange: (mode: ComparisonMode) => void;
  onOneToOne: () => void;
  onShowOriginalChange: (show: boolean) => void;
  onSynchronizedChange: (synchronized: boolean) => void;
  onZoomChange: (zoom: number) => void;
  panHintId: string;
  showOriginal: boolean;
  spacePressed: boolean;
  synchronized: boolean;
  zoom: InspectorZoom;
}) {
  const handleOriginalKey = (event: KeyboardEvent<HTMLButtonElement>, active: boolean) => {
    if (event.key !== " " && event.key !== "Enter") return;
    onShowOriginalChange(active);
  };

  return (
    <div {...stylex.props(styles.comparisonToolbar)}>
      <fieldset {...stylex.props(styles.comparisonModes)}>
        <legend {...stylex.props(styles.visuallyHidden)}>Mode de comparaison</legend>
        {comparisonModes.map((option) => (
          <Button
            key={option.id}
            {...stylex.props(
              styles.comparisonModeButton,
              mode === option.id && styles.comparisonModeActive,
            )}
            aria-pressed={mode === option.id}
            onClick={() => onModeChange(option.id)}
          >
            {option.label}
          </Button>
        ))}
      </fieldset>

      <span
        id={panHintId}
        {...stylex.props(styles.comparisonPanHint, spacePressed && styles.comparisonPanHintActive)}
        aria-label={`Déplacer l’image : zoomez, puis glissez directement. Au-dessus du séparateur, maintenez Espace, puis glissez. ${INSPECTOR_ARROW_HINT}`}
      >
        <Hand aria-hidden="true" size={14} />
        <strong {...stylex.props(styles.comparisonPanLabel)}>Déplacer</strong>
        {spacePressed ? (
          <span {...stylex.props(styles.comparisonPanInstruction)}>
            <strong {...stylex.props(styles.comparisonPanStatus)}>Main active</strong>
            <span aria-hidden="true">·</span>
            <span>glissez l’image</span>
          </span>
        ) : (
          <span {...stylex.props(styles.comparisonPanInstruction)}>
            <span>Après le zoom, glissez l’image</span>
            <span aria-hidden="true">·</span>
            <span {...stylex.props(styles.comparisonPanShortcut)}>
              Maintenez <kbd {...stylex.props(styles.comparisonPanKey)}>Espace</kbd>
            </span>
            <span>puis glissez</span>
            <span aria-hidden="true">·</span>
            <span>{INSPECTOR_ARROW_HINT}</span>
          </span>
        )}
      </span>

      <div {...stylex.props(styles.comparisonActions)}>
        {mode !== "split" ? (
          <Button
            {...stylex.props(styles.originalHold, showOriginal && styles.originalHoldActive)}
            aria-pressed={showOriginal}
            onPointerDown={(event) => {
              event.currentTarget.setPointerCapture(event.pointerId);
              onShowOriginalChange(true);
            }}
            onPointerUp={(event) => {
              if (event.currentTarget.hasPointerCapture(event.pointerId)) {
                event.currentTarget.releasePointerCapture(event.pointerId);
              }
              onShowOriginalChange(false);
            }}
            onPointerCancel={() => onShowOriginalChange(false)}
            onKeyDown={(event) => handleOriginalKey(event, true)}
            onKeyUp={(event) => handleOriginalKey(event, false)}
            onBlur={() => onShowOriginalChange(false)}
          >
            Maintenir : original
          </Button>
        ) : null}
      </div>
      <div {...stylex.props(styles.comparisonInspectorControls)}>
        <ImageInspectorControls
          effectiveZoom={effectiveZoom}
          oneToOneScope={mode === "split" ? "image" : "résultat"}
          onFit={onFit}
          onOneToOne={onOneToOne}
          onSyncChange={
            mode === "split"
              ? (nextSynchronized) => {
                  cancelPendingCenterRestore();
                  onSynchronizedChange(nextSynchronized);
                }
              : undefined
          }
          onZoomChange={onZoomChange}
          synchronized={mode === "split" ? synchronized : undefined}
          zoom={zoom}
        />
      </div>
    </div>
  );
}

export function ComparisonViewer({
  after,
  afterDimensions,
  before,
  beforeDimensions,
  onAfterDimensions,
  onBeforeDimensions,
  scale,
}: ComparisonViewerProps) {
  const [mode, setMode] = useState<ComparisonMode>("wipe");
  const [position, setPosition] = useState(50);
  const [synchronized, setSynchronized] = useState(true);
  const [showOriginal, setShowOriginal] = useState(false);
  const panHintId = useId();
  const beforeScroll = useRef<HTMLElement>(null);
  const afterScroll = useRef<HTMLElement>(null);
  const viewports = useRef<Array<HTMLElement | null>>([]);
  const syncingScroll = useRef(false);
  const spacePressed = useSpacePressed();
  const {
    cancelPendingCenterRestore,
    effectiveZoom,
    preserveCentersAfter,
    reportEffectiveZoom,
    setCustomZoom,
    setFit,
    setOneToOne,
    stepZoom,
    zoom,
  } = useInspectorView(viewports);

  const attachBeforeViewport = useCallback((element: HTMLElement | null) => {
    beforeScroll.current = element;
    viewports.current[0] = element;
  }, []);
  const attachAfterViewport = useCallback((element: HTMLElement | null) => {
    afterScroll.current = element;
    viewports.current[1] = element;
  }, []);

  const synchronizeScroll = useCallback(
    (event: UIEvent<HTMLElement>, target: HTMLElement | null) => {
      if (!synchronized || !target || syncingScroll.current) return;
      const source = event.currentTarget;
      const sourceMaxX = source.scrollWidth - source.clientWidth;
      const sourceMaxY = source.scrollHeight - source.clientHeight;
      const targetMaxX = target.scrollWidth - target.clientWidth;
      const targetMaxY = target.scrollHeight - target.clientHeight;
      syncingScroll.current = true;
      target.scrollLeft = sourceMaxX > 0 ? (source.scrollLeft / sourceMaxX) * targetMaxX : 0;
      target.scrollTop = sourceMaxY > 0 ? (source.scrollTop / sourceMaxY) * targetMaxY : 0;
      window.requestAnimationFrame(() => {
        syncingScroll.current = false;
      });
    },
    [synchronized],
  );

  const afterClip = showOriginal ? 100 : mode === "single" ? 0 : 100 - position;
  const originalDimensions = beforeDimensions ?? { width: 1, height: 1 };
  const resultDimensions = afterDimensions ?? {
    width: Math.max(1, originalDimensions.width * (scale ?? 1)),
    height: Math.max(1, originalDimensions.height * (scale ?? 1)),
  };

  const selectMode = (nextMode: ComparisonMode) => {
    preserveCentersAfter(() => setMode(nextMode));
    setShowOriginal(false);
  };

  return (
    <section {...stylex.props(styles.comparisonViewer)} aria-label="Comparateur avant et après">
      <ComparisonToolbar
        cancelPendingCenterRestore={cancelPendingCenterRestore}
        effectiveZoom={effectiveZoom}
        mode={mode}
        onFit={setFit}
        onModeChange={selectMode}
        onOneToOne={setOneToOne}
        onShowOriginalChange={setShowOriginal}
        onSynchronizedChange={setSynchronized}
        onZoomChange={setCustomZoom}
        panHintId={panHintId}
        showOriginal={showOriginal}
        spacePressed={spacePressed}
        synchronized={synchronized}
        zoom={zoom}
      />

      {mode === "split" ? (
        <div {...stylex.props(styles.splitComparison)}>
          <div {...stylex.props(styles.comparisonFrame)}>
            <ImageInspectorViewport
              ariaLabel="Déplacer l’original"
              describedBy={panHintId}
              dimensions={originalDimensions}
              imagePath={before.image.path}
              imageUrl={before.previewUrl}
              index={0}
              onEffectiveZoomChange={reportEffectiveZoom}
              onFit={setFit}
              onNavigationStart={cancelPendingCenterRestore}
              onOneToOne={setOneToOne}
              onScroll={(event) => synchronizeScroll(event, afterScroll.current)}
              onViewportRef={attachBeforeViewport}
              onZoomChange={setCustomZoom}
              onZoomStep={stepZoom}
              panEnabled={mode === "split" || spacePressed}
              zoom={zoom}
            >
              <ComparisonImage
                source={before}
                alt={`Avant : ${before.image.fileName}`}
                dimensions={beforeDimensions}
                onDimensions={onBeforeDimensions}
                probe
              />
            </ImageInspectorViewport>
            <span {...stylex.props(styles.comparisonLabel, styles.comparisonLabelLeft)}>Avant</span>
            <span {...stylex.props(styles.comparisonDimensions)}>
              {dimensionsLabel(beforeDimensions)}
            </span>
          </div>
          <div {...stylex.props(styles.comparisonFrame)}>
            <ImageInspectorViewport
              ariaLabel="Déplacer le résultat"
              describedBy={panHintId}
              dimensions={resultDimensions}
              imagePath={after.image.path}
              imageUrl={after.previewUrl}
              index={1}
              onEffectiveZoomChange={reportEffectiveZoom}
              onFit={setFit}
              onNavigationStart={cancelPendingCenterRestore}
              onOneToOne={setOneToOne}
              onScroll={(event) => synchronizeScroll(event, beforeScroll.current)}
              onViewportRef={attachAfterViewport}
              onZoomChange={setCustomZoom}
              onZoomStep={stepZoom}
              panEnabled={mode === "split" || spacePressed}
              zoom={zoom}
            >
              <ComparisonImage
                source={after}
                alt={`Après${scale ? ` ${scale}×` : ""} : ${after.image.fileName}`}
                dimensions={afterDimensions}
                onDimensions={onAfterDimensions}
                probe
              />
            </ImageInspectorViewport>
            <span {...stylex.props(styles.comparisonLabel, styles.comparisonLabelLeft)}>
              Après{scale ? ` · ${scale}×` : ""}
            </span>
            <span {...stylex.props(styles.comparisonDimensions)}>
              {dimensionsLabel(afterDimensions)}
            </span>
          </div>
        </div>
      ) : (
        <div {...stylex.props(styles.comparisonFrame)}>
          <ImageInspectorViewport
            ariaLabel="Déplacer la comparaison avant et après"
            describedBy={panHintId}
            dimensions={resultDimensions}
            imagePath={after.image.path}
            imageUrl={after.previewUrl}
            index={0}
            onEffectiveZoomChange={reportEffectiveZoom}
            onFit={setFit}
            onNavigationStart={cancelPendingCenterRestore}
            onOneToOne={setOneToOne}
            onViewportRef={attachBeforeViewport}
            onZoomChange={setCustomZoom}
            onZoomStep={stepZoom}
            zoom={zoom}
          >
            <ComparisonImage
              source={before}
              alt={`Avant : ${before.image.fileName}`}
              dimensions={beforeDimensions}
              onDimensions={onBeforeDimensions}
            />
            <div
              {...stylex.props(styles.comparisonAfterLayer)}
              style={{ clipPath: `inset(0 ${afterClip}% 0 0)` }}
              aria-hidden={showOriginal}
            >
              <ComparisonImage
                source={after}
                alt={`Après${scale ? ` ${scale}×` : ""} : ${after.image.fileName}`}
                dimensions={afterDimensions}
                onDimensions={onAfterDimensions}
                probe
              />
            </div>
            {mode === "wipe" ? (
              <>
                <span
                  {...stylex.props(styles.wipeDivider)}
                  style={{ left: `${position}%` }}
                  aria-hidden="true"
                >
                  <span {...stylex.props(styles.wipeHandle)}>
                    <MoveHorizontal aria-hidden="true" size={16} />
                  </span>
                </span>
                <input
                  {...stylex.props(styles.wipeInput, spacePressed && styles.wipeInputPanning)}
                  data-space-pan-control="true"
                  type="range"
                  min="0"
                  max="100"
                  value={position}
                  aria-label="Position du séparateur avant et après"
                  onChange={(event) => setPosition(Number(event.currentTarget.value))}
                />
              </>
            ) : null}
          </ImageInspectorViewport>
          <span {...stylex.props(styles.comparisonLabel, styles.comparisonLabelLeft)}>
            {mode === "single"
              ? showOriginal
                ? "Original"
                : `Résultat${scale ? ` · ${scale}×` : ""}`
              : "Après"}
          </span>
          {mode === "wipe" ? (
            <span {...stylex.props(styles.comparisonLabel, styles.comparisonLabelRight)}>
              Avant
            </span>
          ) : null}
          <span {...stylex.props(styles.comparisonDimensions)}>
            {mode === "single" && showOriginal
              ? dimensionsLabel(beforeDimensions)
              : dimensionsLabel(afterDimensions)}
          </span>
        </div>
      )}
    </section>
  );
}
