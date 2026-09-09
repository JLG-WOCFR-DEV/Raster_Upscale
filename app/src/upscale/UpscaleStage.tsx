import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import { CircleStop, ScanSearch, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { ActivitySpinner } from "../ActivitySpinner";
import { ComparisonViewer } from "./ComparisonViewer";
import { formatBytes, formatProgressDuration, progressPercentage, progressPhase } from "./format";
import type { ImageSource, UpscaleProgressEvent } from "./types";
import { upscaleStyles as styles } from "./upscaleStyles";

export interface Dimensions {
  width: number;
  height: number;
}

interface PreviewSource {
  image: { fileName: string };
  previewUrl: string;
}

interface UpscaleStageProps {
  canAudition: boolean;
  cancelError?: string;
  cancelRequested: boolean;
  inputDimensions: Dimensions | null;
  isRunning: boolean;
  onCancel: () => void;
  onInputDimensions: (dimensions: Dimensions) => void;
  onOpenAudition: (trigger: HTMLButtonElement) => void;
  onOutputDimensions: (dimensions: Dimensions) => void;
  onReset: () => void;
  outputDimensions: Dimensions | null;
  outputSource: PreviewSource | null;
  progress: UpscaleProgressEvent | null;
  resultScale: 2 | 4 | null;
  scale: 2 | 4 | null;
  source: ImageSource;
  startedAtMs: number | null;
}

function ImagePreview({
  label,
  source,
  dimensions,
  onDimensions,
}: {
  label: string;
  source: PreviewSource;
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

export function UpscaleStage({
  canAudition,
  cancelError,
  cancelRequested,
  inputDimensions,
  isRunning,
  onCancel,
  onInputDimensions,
  onOpenAudition,
  onOutputDimensions,
  onReset,
  outputDimensions,
  outputSource,
  progress,
  resultScale,
  scale,
  source,
  startedAtMs,
}: UpscaleStageProps) {
  const cancelRef = useRef<HTMLButtonElement>(null);
  const [clockMs, setClockMs] = useState(() => Date.now());
  useEffect(() => {
    if (!isRunning || startedAtMs === null) return;
    const timer = window.setInterval(() => setClockMs(Date.now()), 1_000);
    return () => window.clearInterval(timer);
  }, [isRunning, startedAtMs]);
  useEffect(() => {
    if (isRunning) cancelRef.current?.focus();
  }, [isRunning]);
  const phase = progressPhase(progress?.phase ?? null);
  const percentage = progressPercentage(progress?.current ?? null, progress?.total ?? null);
  const elapsedSeconds = Math.max(
    progress?.elapsedSeconds ?? 0,
    startedAtMs === null ? 0 : (clockMs - startedAtMs) / 1_000,
  );

  return (
    <div {...stylex.props(styles.stage)}>
      <div {...stylex.props(styles.stageHeader)}>
        <div {...stylex.props(styles.stageFile)}>
          <span {...stylex.props(styles.stageFileName)}>{source.image.fileName}</span>
          <span {...stylex.props(styles.stageFileMeta)}>
            {source.image.extension.toUpperCase()} · {formatBytes(source.image.sizeBytes)}
            {source.image.bitDepth ? ` · ${source.image.bitDepth} bits` : ""}
          </span>
        </div>
        <div {...stylex.props(styles.stageHeaderActions)}>
          {canAudition ? (
            <Button
              {...stylex.props(styles.auditionAction)}
              onClick={(event) => onOpenAudition(event.currentTarget)}
            >
              <ScanSearch aria-hidden="true" size={16} />
              Tester une zone
            </Button>
          ) : null}
          <Button
            {...stylex.props(styles.iconButton)}
            aria-label="Retirer l’image et recommencer"
            onClick={onReset}
            disabled={isRunning}
          >
            <X aria-hidden="true" size={17} />
          </Button>
        </div>
      </div>
      <div
        {...stylex.props(styles.previewGrid)}
        aria-label={outputSource ? "Comparaison avant et après" : "Aperçu de la source"}
      >
        {outputSource ? (
          <ComparisonViewer
            before={source}
            after={outputSource}
            beforeDimensions={inputDimensions}
            afterDimensions={outputDimensions}
            onBeforeDimensions={onInputDimensions}
            onAfterDimensions={onOutputDimensions}
            scale={resultScale ?? scale}
          />
        ) : (
          <ImagePreview
            label="Avant"
            source={source}
            dimensions={inputDimensions}
            onDimensions={onInputDimensions}
          />
        )}
      </div>
      {source.image.bitDepth === 16 ? (
        <p {...stylex.props(styles.settingHint)}>
          Aperçu écran 8 bits. Le master reste 16 bits pour Lanczos PNG/TIFF ; ce n’est ni une
          preuve HDR ni une mesure native16.
        </p>
      ) : null}
      {isRunning ? (
        <div {...stylex.props(styles.runningOverlay)}>
          <div {...stylex.props(styles.runningPanel)}>
            <output {...stylex.props(styles.runningStatus)} aria-live="polite">
              <span {...stylex.props(styles.runningIcon)}>
                <ActivitySpinner size={24} />
              </span>
              <span {...stylex.props(styles.runningCopy)}>
                <span {...stylex.props(styles.runningKicker)}>Upscale local en cours</span>
                <span {...stylex.props(styles.runningTitle)}>{phase.label}</span>
                <span {...stylex.props(styles.runningText)}>{phase.detail}</span>
              </span>
            </output>

            <progress
              {...stylex.props(styles.progressBar)}
              aria-label={`Progression : ${phase.label}`}
              max={progress?.total ?? undefined}
              value={
                progress?.total !== null && progress?.current !== null
                  ? progress?.current
                  : undefined
              }
            />
            <div {...stylex.props(styles.progressFacts)}>
              <span {...stylex.props(styles.progressValue)}>
                {percentage === null ? "Étape en cours" : `${percentage} %`}
              </span>
              <span>
                {startedAtMs === null && progress?.elapsedSeconds === null
                  ? "Temps en cours de mesure"
                  : `${formatProgressDuration(elapsedSeconds)} écoulées`}
                {progress?.etaIsEstimate && progress.etaSeconds !== null
                  ? ` · encore ≈ ${formatProgressDuration(progress.etaSeconds)}`
                  : ""}
              </span>
            </div>

            <Button
              ref={cancelRef}
              {...stylex.props(styles.cancelAction)}
              onClick={onCancel}
              disabled={cancelRequested}
            >
              {cancelRequested ? (
                <ActivitySpinner size={16} />
              ) : (
                <CircleStop aria-hidden="true" size={16} />
              )}
              {cancelRequested ? "Annulation…" : "Annuler le traitement"}
            </Button>
            {cancelError ? (
              <p {...stylex.props(styles.cancelError)} role="alert">
                {cancelError}
              </p>
            ) : null}
          </div>
        </div>
      ) : null}
    </div>
  );
}
