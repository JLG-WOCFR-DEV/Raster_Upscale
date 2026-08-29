import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import { LoaderCircle, X } from "lucide-react";

import { formatBytes } from "./format";
import type { ImageSource } from "./types";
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
  inputDimensions: Dimensions | null;
  isRunning: boolean;
  onInputDimensions: (dimensions: Dimensions) => void;
  onOutputDimensions: (dimensions: Dimensions) => void;
  onReset: () => void;
  outputDimensions: Dimensions | null;
  outputSource: PreviewSource | null;
  resultScale: 2 | 4 | null;
  scale: 2 | 4;
  source: ImageSource;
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
  inputDimensions,
  isRunning,
  onInputDimensions,
  onOutputDimensions,
  onReset,
  outputDimensions,
  outputSource,
  resultScale,
  scale,
  source,
}: UpscaleStageProps) {
  return (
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
          onClick={onReset}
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
          onDimensions={onInputDimensions}
        />
        {outputSource ? (
          <ImagePreview
            label={`Après · ${resultScale ?? scale}×`}
            source={outputSource}
            dimensions={outputDimensions}
            onDimensions={onOutputDimensions}
          />
        ) : null}
      </div>
      {isRunning ? (
        <output {...stylex.props(styles.runningOverlay)} aria-live="polite">
          <div>
            <LoaderCircle {...stylex.props(styles.runningIcon)} aria-hidden="true" size={28} />
            <h2 {...stylex.props(styles.runningTitle)}>Upscale local en cours</h2>
            <p {...stylex.props(styles.runningText)}>
              Lanczos travaille sur CPU. Le fichier source reste intact et la sortie est écrite dans
              le dossier choisi.
            </p>
          </div>
        </output>
      ) : null}
    </div>
  );
}
