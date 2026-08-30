import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import { Hand, MoveHorizontal } from "lucide-react";
import { useCallback, useId, useRef, useState, type KeyboardEvent, type UIEvent } from "react";

import type { Dimensions } from "./UpscaleStage";
import { upscaleStyles as styles } from "./upscaleStyles";
import { useDragToPan, useSpacePressed } from "./useDragToPan";

type ComparisonMode = "single" | "wipe" | "split";

interface ComparisonSource {
  image: { fileName: string };
  previewUrl: string;
}

interface ComparisonViewerProps {
  after: ComparisonSource;
  afterDimensions: Dimensions | null;
  before: ComparisonSource;
  beforeDimensions: Dimensions | null;
  onAfterDimensions: (dimensions: Dimensions) => void;
  onBeforeDimensions: (dimensions: Dimensions) => void;
  scale: 2 | 4;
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
  onDimensions,
  source,
}: {
  alt: string;
  onDimensions: (dimensions: Dimensions) => void;
  source: ComparisonSource;
}) {
  return (
    <img
      {...stylex.props(styles.comparisonImage)}
      src={source.previewUrl}
      alt={alt}
      draggable={false}
      onLoad={(event) =>
        onDimensions({
          width: event.currentTarget.naturalWidth,
          height: event.currentTarget.naturalHeight,
        })
      }
    />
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
  const [zoom, setZoom] = useState(100);
  const [showOriginal, setShowOriginal] = useState(false);
  const zoomId = useId();
  const panHintId = useId();
  const beforeScroll = useRef<HTMLElement>(null);
  const afterScroll = useRef<HTMLElement>(null);
  const syncingScroll = useRef(false);
  const spacePressed = useSpacePressed();
  const beforePan = useDragToPan({ enabled: mode === "split" || spacePressed });
  const afterPan = useDragToPan({ enabled: mode === "split" || spacePressed });
  const combinedPan = useDragToPan({ enabled: true });

  const synchronizeScroll = useCallback(
    (event: UIEvent<HTMLElement>, target: HTMLElement | null) => {
      if (!target || syncingScroll.current) return;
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
    [],
  );

  const handleOriginalKey = (event: KeyboardEvent<HTMLButtonElement>, active: boolean) => {
    if (event.key !== " " && event.key !== "Enter") return;
    setShowOriginal(active);
  };

  const zoomStyle = { width: `${zoom}%` };
  const afterClip = showOriginal ? 100 : mode === "single" ? 0 : 100 - position;

  return (
    <section {...stylex.props(styles.comparisonViewer)} aria-label="Comparateur avant et après">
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
              onClick={() => {
                setMode(option.id);
                setShowOriginal(false);
              }}
            >
              {option.label}
            </Button>
          ))}
        </fieldset>

        <span
          id={panHintId}
          {...stylex.props(
            styles.comparisonPanHint,
            spacePressed && styles.comparisonPanHintActive,
          )}
          aria-label="Déplacer l’image : zoomez, puis glissez directement. Au-dessus du séparateur, maintenez Espace, puis glissez."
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
                setShowOriginal(true);
              }}
              onPointerUp={(event) => {
                if (event.currentTarget.hasPointerCapture(event.pointerId)) {
                  event.currentTarget.releasePointerCapture(event.pointerId);
                }
                setShowOriginal(false);
              }}
              onPointerCancel={() => setShowOriginal(false)}
              onKeyDown={(event) => handleOriginalKey(event, true)}
              onKeyUp={(event) => handleOriginalKey(event, false)}
              onBlur={() => setShowOriginal(false)}
            >
              Maintenir : original
            </Button>
          ) : null}
          <div {...stylex.props(styles.zoomControl)}>
            <label htmlFor={zoomId}>Zoom</label>
            <input
              id={zoomId}
              {...stylex.props(styles.zoomInput)}
              type="range"
              min="100"
              max="300"
              step="25"
              value={zoom}
              data-space-pan-control="true"
              onChange={(event) => setZoom(Number(event.currentTarget.value))}
            />
            <output {...stylex.props(styles.zoomValue)}>{zoom} %</output>
          </div>
        </div>
      </div>

      {mode === "split" ? (
        <div {...stylex.props(styles.splitComparison)}>
          <div {...stylex.props(styles.comparisonFrame)}>
            <section
              ref={beforeScroll}
              {...stylex.props(
                styles.comparisonViewport,
                styles.comparisonViewportPannable,
                beforePan.dragging && styles.comparisonViewportDragging,
              )}
              {...beforePan.panProps}
              aria-label="Déplacer l’original"
              aria-describedby={panHintId}
              onScroll={(event) => synchronizeScroll(event, afterScroll.current)}
            >
              <figure {...stylex.props(styles.comparisonPlane)} style={zoomStyle}>
                <ComparisonImage
                  source={before}
                  alt={`Avant : ${before.image.fileName}`}
                  onDimensions={onBeforeDimensions}
                />
              </figure>
            </section>
            <span {...stylex.props(styles.comparisonLabel, styles.comparisonLabelLeft)}>Avant</span>
            <span {...stylex.props(styles.comparisonDimensions)}>
              {dimensionsLabel(beforeDimensions)}
            </span>
          </div>
          <div {...stylex.props(styles.comparisonFrame)}>
            <section
              ref={afterScroll}
              {...stylex.props(
                styles.comparisonViewport,
                styles.comparisonViewportPannable,
                afterPan.dragging && styles.comparisonViewportDragging,
              )}
              {...afterPan.panProps}
              aria-label="Déplacer le résultat"
              aria-describedby={panHintId}
              onScroll={(event) => synchronizeScroll(event, beforeScroll.current)}
            >
              <figure {...stylex.props(styles.comparisonPlane)} style={zoomStyle}>
                <ComparisonImage
                  source={after}
                  alt={`Après ${scale}× : ${after.image.fileName}`}
                  onDimensions={onAfterDimensions}
                />
              </figure>
            </section>
            <span {...stylex.props(styles.comparisonLabel, styles.comparisonLabelLeft)}>
              Après · {scale}×
            </span>
            <span {...stylex.props(styles.comparisonDimensions)}>
              {dimensionsLabel(afterDimensions)}
            </span>
          </div>
        </div>
      ) : (
        <div {...stylex.props(styles.comparisonFrame)}>
          <section
            {...stylex.props(
              styles.comparisonViewport,
              styles.comparisonViewportPannable,
              combinedPan.dragging && styles.comparisonViewportDragging,
            )}
            {...combinedPan.panProps}
            aria-label="Déplacer la comparaison avant et après"
            aria-describedby={panHintId}
          >
            <figure {...stylex.props(styles.comparisonPlane)} style={zoomStyle}>
              <ComparisonImage
                source={before}
                alt={`Avant : ${before.image.fileName}`}
                onDimensions={onBeforeDimensions}
              />
              <div
                {...stylex.props(styles.comparisonAfterLayer)}
                style={{ clipPath: `inset(0 ${afterClip}% 0 0)` }}
                aria-hidden={showOriginal}
              >
                <ComparisonImage
                  source={after}
                  alt={`Après ${scale}× : ${after.image.fileName}`}
                  onDimensions={onAfterDimensions}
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
                    {...stylex.props(
                      styles.wipeInput,
                      (spacePressed || combinedPan.dragging) && styles.wipeInputPanning,
                    )}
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
            </figure>
          </section>
          <span {...stylex.props(styles.comparisonLabel, styles.comparisonLabelLeft)}>
            {mode === "single" ? (showOriginal ? "Original" : `Résultat · ${scale}×`) : "Après"}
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
