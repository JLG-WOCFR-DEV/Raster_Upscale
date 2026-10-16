import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import { AlertTriangle, FolderOpen, ImagePlus, Play, RotateCcw } from "lucide-react";

import { ActivitySpinner } from "../ActivitySpinner";
import type { WorkspaceMode } from "../workspaceMode";
import { batchResultFormatSummary } from "./batchItemIdentity";
import type { BatchProjection } from "./batchProjection";
import { formatMegapixels, formatPixelCharge } from "./batchProjection";
import { batchQueueStyles as styles } from "./batchQueueStyles";
import { queueLaunchSummary } from "./batchQueueView";
import { batchLaunchException } from "./launchBrief";
import { fileName, formatBytes, formatDuration, formatFrenchCount } from "./format";
import { presetLabelForRecipe, type UpscalePresetId } from "./presets";
import { RecipePortability } from "./RecipePortability";
import { ResourcePreflight } from "./ResourcePreflight";
import type { UpscaleResourceProjection } from "./resourceProjection";
import type {
  OutputFormat,
  PreparedImage,
  RuntimeState,
  UpscaleBatchResult,
  UpscaleDomain,
  UpscaleEngineId,
  UpscaleTreatmentProfile,
} from "./types";
import { UpscalePresetPicker } from "./UpscalePresetPicker";
import { OverRestoreReading } from "./OverRestoreReading";
import { creativeEngineBlockedForDocument, jpegSourceExtension } from "./overRestore";
import type { RecipePortabilityState } from "./useRecipePortability";

export function BatchQueueSidebar({
  busy,
  domain,
  images,
  runtime,
  engineId,
  treatmentProfile,
  onEngineChange,
  presetId,
  onPresetSelect,
  onExportRecipe,
  onImportRecipe,
  recipeState,
  scale,
  onScaleChange,
  outputFormat,
  onOutputFormatChange,
  outputRoot,
  onChooseDestination,
  projection,
  resourceProjection,
  canRun,
  disabledReason,
  onRun,
  result,
  summary,
  tauri,
  remaining,
  onResume,
  onNewQueue,
  workspaceMode,
}: {
  busy: boolean;
  domain: UpscaleDomain;
  images: PreparedImage[];
  runtime: RuntimeState;
  engineId: UpscaleEngineId;
  treatmentProfile: UpscaleTreatmentProfile;
  onEngineChange: (engine: UpscaleEngineId) => void;
  presetId: UpscalePresetId;
  onPresetSelect: (presetId: UpscalePresetId) => void;
  onExportRecipe: () => void;
  onImportRecipe: () => void;
  recipeState: RecipePortabilityState;
  scale: 2 | 4;
  onScaleChange: (scale: 2 | 4) => void;
  outputFormat: OutputFormat;
  onOutputFormatChange: (format: OutputFormat) => void;
  outputRoot: string | null;
  onChooseDestination: () => void;
  projection: BatchProjection;
  resourceProjection: UpscaleResourceProjection | null;
  canRun: boolean;
  disabledReason: string | null;
  onRun: () => void;
  result: UpscaleBatchResult | null;
  summary: string | null;
  tauri: boolean;
  remaining: number;
  onResume: () => void;
  onNewQueue: () => void;
  workspaceMode: WorkspaceMode;
}) {
  const documentLike = creativeEngineBlockedForDocument(domain);
  const jpegInQueue = images.some((image) => jpegSourceExtension(image.extension));
  const launchException = batchLaunchException(images, outputFormat);
  return (
    <aside {...stylex.props(styles.settingsPane)} aria-label="Réglages de la file d’attente">
      {!result ? (
        <>
          <div {...stylex.props(styles.settingsFooter, styles.stickySettingsFooter)}>
            <Button
              {...stylex.props(styles.primaryButton)}
              onClick={onRun}
              disabled={!canRun}
              aria-describedby={!canRun && disabledReason ? "batch-launch-reason" : undefined}
            >
              {busy ? <ActivitySpinner size={16} /> : <Play aria-hidden="true" size={16} />}
              {busy
                ? "Opération en cours…"
                : `Lancer ${images.length ? formatFrenchCount(images.length, "image", "images") : "la file"}`}
            </Button>
            {!canRun && disabledReason ? (
              <output id="batch-launch-reason" {...stylex.props(styles.disabledReason)}>
                {disabledReason}
              </output>
            ) : null}
            <p {...stylex.props(styles.pathText)}>
              {queueLaunchSummary({
                destination: outputRoot,
                format: outputFormat,
                imageCount: images.length,
                scale,
              })}
            </p>
            {launchException ? <p {...stylex.props(styles.pathText)}>{launchException}</p> : null}
          </div>
          <div {...stylex.props(styles.settingsSection)}>
            <UpscalePresetPicker
              disabled={busy}
              engineProbes={runtime.status === "ready" ? runtime.probe.engines : []}
              labMode={workspaceMode === "lab"}
              onSelect={onPresetSelect}
              presetId={presetId}
            />
          </div>
          <OverRestoreReading
            domain={domain}
            geometryMode="scale"
            scale={scale}
            sourceExtension={jpegInQueue ? "jpg" : (images[0]?.extension ?? "")}
            workspaceMode={workspaceMode}
          />
          <RecipePortability
            disabled={busy}
            domain={domain}
            engineId={engineId}
            treatmentProfile={treatmentProfile}
            onExport={onExportRecipe}
            onImport={onImportRecipe}
            state={recipeState}
            tauri={tauri}
          />
          <fieldset {...stylex.props(styles.settingsSection, styles.scaleFieldset)}>
            <legend {...stylex.props(styles.fieldLabel)}>Facteur</legend>
            <div {...stylex.props(styles.segmented)}>
              {([2, 4] as const).map((value) => (
                <button
                  key={value}
                  {...stylex.props(styles.segment, scale === value && styles.segmentSelected)}
                  type="button"
                  aria-pressed={scale === value}
                  onClick={() => onScaleChange(value)}
                  disabled={busy}
                >
                  {value}×
                </button>
              ))}
            </div>
          </fieldset>
          {workspaceMode === "lab" ? (
            <details {...stylex.props(styles.advancedDetails)}>
              <summary {...stylex.props(styles.advancedSummary)}>
                <span>Moteur exact</span>
                <span {...stylex.props(styles.advancedSummaryMeta)}>
                  {runtime.status === "ready"
                    ? (runtime.probe.engines.find((engine) => engine.engineId === engineId)
                        ?.label ?? "Indisponible")
                    : "Vérification…"}
                </span>
              </summary>
              <div {...stylex.props(styles.advancedBody, styles.optionStack)}>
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
                      disabled={
                        busy ||
                        !engine.available ||
                        (engine.engineId === "mflux-seedvr2-3b" && documentLike)
                      }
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
            </details>
          ) : null}
          {engineId === "mflux-seedvr2-3b" ? (
            <p {...stylex.props(styles.engineWarning)}>
              <AlertTriangle aria-hidden="true" size={15} />
              <span>
                Créatif IA (SeedVR2) peut inventer textures, texte, visages ou structures. Annoncé
                avant lancement : la preuve enregistre le moteur réellement utilisé, sans repli
                silencieux. Pas un traitement de document.
              </span>
            </p>
          ) : null}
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
              aria-label={
                outputRoot
                  ? `Dossier de destination : ${fileName(outputRoot)}`
                  : "Choisir le dossier de destination"
              }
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
                  <dd {...stylex.props(styles.factValue)}>{formatPixelCharge(projection)}</dd>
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
              <ResourcePreflight
                context="batch"
                engineId={engineId}
                projection={resourceProjection}
                workspaceMode={workspaceMode}
              />
              <p {...stylex.props(styles.projectionNote)}>
                Projection géométrique locale, sans promesse de durée ni de taille finale.
              </p>
            </div>
          ) : null}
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
                <dt {...stylex.props(styles.factLabel)}>Profil</dt>
                <dd {...stylex.props(styles.factValue)}>
                  {presetLabelForRecipe(result.engineId, result.domain, result.intent)}
                </dd>
              </div>
              <div {...stylex.props(styles.factRow)}>
                <dt {...stylex.props(styles.factLabel)}>Réglages</dt>
                <dd {...stylex.props(styles.factValue)}>
                  {result.scale}× · {batchResultFormatSummary(result.items, result.outputFormat)}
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
                {busy
                  ? "Reprise en cours…"
                  : `Reprendre ${formatFrenchCount(remaining, "image", "images")}`}
              </Button>
            ) : null}
            <Button
              {...stylex.props(styles.secondaryButton, styles.fullButton)}
              onClick={onNewQueue}
              disabled={busy}
            >
              <ImagePlus aria-hidden="true" size={16} />
              Nouvelle file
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
