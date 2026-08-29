import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import { FolderOpen, ImagePlus, Play, RotateCcw } from "lucide-react";

import { ActivitySpinner } from "../ActivitySpinner";
import type { BatchProjection } from "./batchProjection";
import { formatMegapixels } from "./batchProjection";
import { batchQueueStyles as styles } from "./batchQueueStyles";
import { fileName, formatBytes, formatDuration } from "./format";
import type {
  OutputFormat,
  PreparedImage,
  RuntimeState,
  UpscaleBatchResult,
  UpscaleEngineId,
} from "./types";

export function BatchQueueSidebar({
  busy,
  images,
  runtime,
  engineId,
  onEngineChange,
  scale,
  onScaleChange,
  outputFormat,
  onOutputFormatChange,
  outputRoot,
  onChooseDestination,
  projection,
  canRun,
  disabledReason,
  onRun,
  result,
  summary,
  remaining,
  onResume,
  onNewQueue,
}: {
  busy: boolean;
  images: PreparedImage[];
  runtime: RuntimeState;
  engineId: UpscaleEngineId;
  onEngineChange: (engine: UpscaleEngineId) => void;
  scale: 2 | 4;
  onScaleChange: (scale: 2 | 4) => void;
  outputFormat: OutputFormat;
  onOutputFormatChange: (format: OutputFormat) => void;
  outputRoot: string | null;
  onChooseDestination: () => void;
  projection: BatchProjection;
  canRun: boolean;
  disabledReason: string | null;
  onRun: () => void;
  result: UpscaleBatchResult | null;
  summary: string | null;
  remaining: number;
  onResume: () => void;
  onNewQueue: () => void;
}) {
  return (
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
                    onChange={() => onEngineChange(engine.engineId)}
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
                  onClick={() => onScaleChange(value)}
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
              onChange={(event) => onOutputFormatChange(event.target.value as OutputFormat)}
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
              onClick={onChooseDestination}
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
          {images.length ? (
            <div {...stylex.props(styles.settingsSection)}>
              <span {...stylex.props(styles.fieldLabel)}>Prévision du lot</span>
              <dl {...stylex.props(styles.resultFacts)}>
                <div {...stylex.props(styles.factRow)}>
                  <dt {...stylex.props(styles.factLabel)}>Sources</dt>
                  <dd {...stylex.props(styles.factValue)}>
                    {images.length} · {formatBytes(projection.sourceBytes)}
                  </dd>
                </div>
                <div {...stylex.props(styles.factRow)}>
                  <dt {...stylex.props(styles.factLabel)}>Charge pixels</dt>
                  <dd {...stylex.props(styles.factValue)}>×{projection.pixelMultiplier}</dd>
                </div>
                <div {...stylex.props(styles.factRow)}>
                  <dt {...stylex.props(styles.factLabel)}>Sortie connue</dt>
                  <dd {...stylex.props(styles.factValue)}>
                    {projection.dimensionsKnown
                      ? `${formatMegapixels(projection.targetPixels)} · ${projection.dimensionsKnown}/${images.length}`
                      : `dimensions 0/${images.length}`}
                  </dd>
                </div>
              </dl>
              <p {...stylex.props(styles.projectionNote)}>
                Projection géométrique locale, sans promesse de durée ni de taille finale.
              </p>
            </div>
          ) : null}
          <div {...stylex.props(styles.settingsFooter)}>
            <Button {...stylex.props(styles.primaryButton)} onClick={onRun} disabled={!canRun}>
              {busy ? <ActivitySpinner size={16} /> : <Play aria-hidden="true" size={16} />}
              {busy
                ? "Opération en cours…"
                : `Lancer ${images.length ? `${images.length} image(s)` : "la queue"}`}
            </Button>
            {!canRun && disabledReason ? (
              <p {...stylex.props(styles.disabledReason)}>{disabledReason}</p>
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
                  <dd {...stylex.props(styles.factValue)}>{formatDuration(result.durationMs)}</dd>
                </div>
              ) : null}
            </dl>
          </div>
          <div {...stylex.props(styles.settingsFooter)}>
            {remaining ? (
              <Button {...stylex.props(styles.primaryButton)} onClick={onResume} disabled={busy}>
                {busy ? <ActivitySpinner size={16} /> : <RotateCcw aria-hidden="true" size={16} />}
                {busy ? "Reprise en cours…" : `Reprendre ${remaining} image(s)`}
              </Button>
            ) : null}
            <Button
              {...stylex.props(styles.secondaryButton, styles.fullButton)}
              onClick={onNewQueue}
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
  );
}
