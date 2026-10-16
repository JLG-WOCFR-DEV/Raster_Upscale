import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import {
  AlertTriangle,
  CheckCircle2,
  Cpu,
  FileImage,
  FolderOpen,
  GalleryHorizontal,
  ImageUp,
  RotateCcw,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import type { RefObject } from "react";

import { ActivitySpinner } from "../ActivitySpinner";
import type { WorkspaceMode } from "../workspaceMode";
import { fileName, formatBytes, formatDuration } from "./format";
import {
  inventionAllowedLabel,
  twoPassResultCopy,
  verifiedFaithfulIntermediate,
  verifiedSha256,
} from "./faithfulIntermediate";
import {
  auditionCacheHitCopy,
  auditionCandidateLabCopy,
  auditionRoiCopy,
  verifiedAuditionLab,
} from "./auditionLab";
import { DifficultyReading } from "./DifficultyReading";
import { OverRestoreReading } from "./OverRestoreReading";
import { TileSeamReading } from "./TileSeamReading";
import { creativeEngineBlockedForDocument } from "./overRestore";
import { createdFileColorSentence, createdFileOrientationSentence } from "./createdFileFacts";
import { singleImageLaunchBrief, verifiedFileSentence } from "./launchBrief";
import { presetLabelForRecipe, type UpscalePresetId } from "./presets";
import { ResourcePreflight } from "./ResourcePreflight";
import { RecipePortability } from "./RecipePortability";
import { OutputGeometryControls } from "./OutputGeometryControls";
import { DeliveryOptions } from "./DeliveryOptions";
import { DeliverySetAction } from "./DeliverySetAction";
import type { DeliverySettings } from "./deliveryPresets";
import type { GeometryDraft } from "./outputGeometry";
import type { UpscaleResourceProjection } from "./resourceProjection";
import type {
  OutputFormat,
  UpscaleDomain,
  UpscaleEngineId,
  UpscaleEngineProbe,
  UpscaleResult,
  UpscaleTreatmentProfile,
  UpscaleOutputPlan,
} from "./types";
import { UpscalePresetPicker } from "./UpscalePresetPicker";
import { upscaleStyles as styles } from "./upscaleStyles";
import type { RecipePortabilityState } from "./useRecipePortability";

interface ExpectedDimensions {
  width: number;
  height: number;
  megapixels: number;
}

interface UpscaleSettingsProps {
  deliveryPortal: RefObject<HTMLDivElement | null>;
  onDeliveryOpenChange: (open: boolean) => void;
  nameTemplate: string | null;
  onNameTemplate: (template: string | null) => void;
  onApplyDelivery: (settings: DeliverySettings) => void;
  deliverySettings: DeliverySettings | null;
  requiresPreview: boolean;
  actionDisabled: boolean;
  actionExplanation: string | null;
  comparisonButtonRef: RefObject<HTMLButtonElement | null>;
  domain: UpscaleDomain;
  engineId: UpscaleEngineId;
  engineProbes: UpscaleEngineProbe[];
  expectedDimensions: ExpectedDimensions | null;
  expectedOutputName: string | null;
  isRunning: boolean;
  onChooseDestination: () => void;
  onCompareVariants: (trigger: HTMLButtonElement) => void;
  onCreateAnother: () => void;
  onExportRecipe: () => void;
  onImportRecipe: () => void;
  onPresetSelect: (presetId: UpscalePresetId) => void;
  onReveal: (path: string) => void;
  onRun: () => void;
  outputFormat: OutputFormat;
  outputRoot: string | null;
  presetId: UpscalePresetId;
  resourceProjection: UpscaleResourceProjection | null;
  recipeBusy: boolean;
  recipeState: RecipePortabilityState;
  result: UpscaleResult | null;
  geometryDraft: GeometryDraft;
  outputPlan: UpscaleOutputPlan | null;
  checkingOutput: boolean;
  cancellingOutput: boolean;
  onCancelOutput: () => void;
  setOutputFormat: (format: OutputFormat) => void;
  setEngineId: (engineId: UpscaleEngineId) => void;
  setGeometryDraft: (draft: GeometryDraft) => void;
  tauri: boolean;
  treatmentProfile: UpscaleTreatmentProfile;
  variantCount: number;
  comparisonCount: number;
  workspaceMode: WorkspaceMode;
  sourceBitDepth: number | null;
  sourceIcc: string | null;
  native16Admissible: boolean;
  native16Reason: string | null;
  sourceExtension: string;
}

function UpscaleResultBlock({
  deliveryPortal,
  onDeliveryOpenChange,
  comparisonButtonRef,
  onCompareVariants,
  onCreateAnother,
  onReveal,
  result,
  variantCount,
  comparisonCount,
  workspaceMode,
}: {
  deliveryPortal: RefObject<HTMLDivElement | null>;
  onDeliveryOpenChange: (open: boolean) => void;
  comparisonButtonRef: RefObject<HTMLButtonElement | null>;
  onCompareVariants: (trigger: HTMLButtonElement) => void;
  onCreateAnother: () => void;
  onReveal: (path: string) => void;
  result: UpscaleResult;
  variantCount: number;
  comparisonCount: number;
  workspaceMode: WorkspaceMode;
}) {
  const lab = workspaceMode === "lab";
  const twoPassCopy = twoPassResultCopy(result);
  const intermediate = verifiedFaithfulIntermediate(result);
  const recipeHash = verifiedSha256(result.recipeHash);
  const outputSha256 = verifiedSha256(result.outputSha256);
  const colorSentence = createdFileColorSentence(result.createdFileFacts);
  const orientationSentence = createdFileOrientationSentence(result.createdFileFacts);
  const auditionLab = lab ? verifiedAuditionLab(result.auditionLab) : null;
  return (
    <div {...stylex.props(styles.resultBlock)} aria-live="polite">
      <div {...stylex.props(styles.resultHeader)}>
        <CheckCircle2 aria-hidden="true" size={18} />
        <span {...stylex.props(styles.resultTitle)}>Fichier créé</span>
      </div>
      <dl {...stylex.props(styles.resultFacts)}>
        <dt {...stylex.props(styles.resultTerm)}>Sortie</dt>
        <dd {...stylex.props(styles.resultValue)}>{fileName(result.outputPath)}</dd>
        <dt {...stylex.props(styles.resultTerm)}>Dimensions</dt>
        <dd {...stylex.props(styles.resultValue)}>
          {result.outputWidth} × {result.outputHeight} px
        </dd>
        <dt {...stylex.props(styles.resultTerm)}>Fichier</dt>
        <dd {...stylex.props(styles.resultValue)}>
          {result.outputFormat.toUpperCase()}
          {result.outputBitDepth ? ` · ${result.outputBitDepth} bits` : ""} ·{" "}
          {formatBytes(result.outputSizeBytes)}
        </dd>
        <dt
          {...stylex.props(styles.resultTerm)}
          title="Temps enregistré pour cette image, hors démarrage du moteur et livraison du fichier."
        >
          Durée du traitement
        </dt>
        <dd {...stylex.props(styles.resultValue)}>{formatDuration(result.durationMs)}</dd>
        <dt {...stylex.props(styles.resultTerm)}>Profil</dt>
        <dd {...stylex.props(styles.resultValue)}>
          {presetLabelForRecipe(result.engineId, result.domain, result.intent)}
          {lab ? ` · ${result.intent ?? "inconnu"}` : null}
        </dd>
        {twoPassCopy ? (
          <>
            <dt {...stylex.props(styles.resultTerm)}>Passes</dt>
            <dd {...stylex.props(styles.resultValue)}>{twoPassCopy}</dd>
          </>
        ) : null}
        {colorSentence ? (
          <>
            <dt {...stylex.props(styles.resultTerm)}>Couleur</dt>
            <dd
              {...stylex.props(styles.resultValue)}
              title={result.createdFileFacts?.outputIccProfileSha256 ?? undefined}
            >
              {colorSentence}
            </dd>
          </>
        ) : null}
        {orientationSentence ? (
          <>
            <dt {...stylex.props(styles.resultTerm)}>Orientation</dt>
            <dd {...stylex.props(styles.resultValue)}>{orientationSentence}</dd>
          </>
        ) : null}
        {lab ? (
          <>
            <dt {...stylex.props(styles.resultTerm)}>Runtime</dt>
            <dd {...stylex.props(styles.resultValue)}>
              {result.runtime.runtimeId ?? result.runtime.provider ?? "Lanczos CPU"}
            </dd>
            <dt {...stylex.props(styles.resultTerm)}>Preuve</dt>
            <dd {...stylex.props(styles.resultValue)}>
              {result.reproducibilityStatus} · {result.deliveryVerificationStatus}
            </dd>
            {recipeHash ? (
              <>
                <dt {...stylex.props(styles.resultTerm)}>Recette</dt>
                <dd {...stylex.props(styles.resultValue)}>{recipeHash}</dd>
              </>
            ) : null}
            <dt {...stylex.props(styles.resultTerm)}>Invention</dt>
            <dd {...stylex.props(styles.resultValue)}>{inventionAllowedLabel(result)}</dd>
            {outputSha256 ? (
              <>
                <dt {...stylex.props(styles.resultTerm)}>Livrable</dt>
                <dd {...stylex.props(styles.resultValue)}>
                  {result.outputPath}
                  {" · "}
                  {outputSha256}
                </dd>
              </>
            ) : null}
            {intermediate ? (
              <>
                <dt {...stylex.props(styles.resultTerm)}>Intermédiaire</dt>
                <dd {...stylex.props(styles.resultValue)}>
                  {intermediate.path}
                  {" · "}
                  {intermediate.sha256}
                </dd>
              </>
            ) : null}
            {auditionLab ? (
              <>
                <dt {...stylex.props(styles.resultTerm)}>Audition</dt>
                <dd {...stylex.props(styles.resultValue)}>
                  {auditionRoiCopy(auditionLab.roi)} · ×{auditionLab.scale} · crop{" "}
                  {auditionCacheHitCopy(auditionLab.cropCacheHit)}
                </dd>
                <dt {...stylex.props(styles.resultTerm)}>Candidats</dt>
                <dd {...stylex.props(styles.resultValue)}>
                  {auditionLab.candidates.map(auditionCandidateLabCopy).join(" · ")}
                </dd>
                <dt {...stylex.props(styles.resultTerm)}>Plan</dt>
                <dd {...stylex.props(styles.resultValue)}>{auditionLab.planSha256}</dd>
              </>
            ) : null}
          </>
        ) : (
          <>
            <dt {...stylex.props(styles.resultTerm)}>Fichier vérifié</dt>
            <dd {...stylex.props(styles.resultValue)} title={outputSha256 ?? undefined}>
              {verifiedFileSentence(outputSha256)}
            </dd>
          </>
        )}
      </dl>
      {lab ? <DifficultyReading value={result.difficultyMap} /> : null}
      {lab ? (
        <TileSeamReading
          image={{ width: result.outputWidth, height: result.outputHeight }}
          value={result.tileSeams}
        />
      ) : null}
      {twoPassCopy ? (
        <p {...stylex.props(styles.settingHint)}>
          L’intermédiaire Lanczos à la taille cible est conservé. Compare-le à Créatif IA sans
          relancer.
        </p>
      ) : null}
      {result.outputBitDepth === 16 ? (
        <p {...stylex.props(styles.settingHint)}>
          Master 16 bits. L’aperçu et la sonde écran restent 8 bits et ne prouvent pas les
          échantillons uint16.
        </p>
      ) : null}
      {result.conflictAction === "rename" ? (
        <p {...stylex.props(styles.settingHint)}>
          Un fichier portait déjà ce nom ; la nouvelle version a été renommée sans écrasement.
        </p>
      ) : null}
      <p {...stylex.props(styles.variantSummary)}>
        {variantCount === 1
          ? "1 version conservée pour cette image."
          : `${variantCount} versions conservées pour cette image.`}
      </p>
      {comparisonCount >= 2 ? (
        <Button
          ref={comparisonButtonRef}
          {...stylex.props(styles.primaryAction)}
          onClick={(event) => onCompareVariants(event.currentTarget)}
        >
          <GalleryHorizontal aria-hidden="true" size={17} />
          Comparer les {comparisonCount} versions
        </Button>
      ) : null}
      <Button
        {...stylex.props(comparisonCount >= 2 ? styles.secondaryAction : styles.primaryAction)}
        onClick={() => onReveal(result.outputPath)}
      >
        <FolderOpen aria-hidden="true" size={17} />
        Afficher dans le Finder
      </Button>
      {lab ? null : (
        <p {...stylex.props(styles.settingHint)}>
          Pour le revoir plus tard : accueil, puis Rouvrir le résultat.
        </p>
      )}
      {intermediate ? (
        <Button
          {...stylex.props(styles.secondaryAction)}
          onClick={() => onReveal(intermediate.path)}
        >
          <FolderOpen aria-hidden="true" size={17} />
          Afficher l’intermédiaire fidèle
        </Button>
      ) : null}
      {variantCount < 4 ? (
        <Button {...stylex.props(styles.secondaryAction)} onClick={onCreateAnother}>
          <RotateCcw aria-hidden="true" size={16} />
          Créer une autre version
        </Button>
      ) : (
        <p {...stylex.props(styles.variantLimit)}>
          Quatre versions prêtes : ouvre la comparaison ou recommence avec une autre image.
        </p>
      )}
      <DeliverySetAction
        key={result.runId}
        result={result}
        portalContainer={deliveryPortal}
        onOpenChange={onDeliveryOpenChange}
      />
    </div>
  );
}

export function UpscaleSettings({
  deliveryPortal,
  onDeliveryOpenChange,
  actionDisabled,
  actionExplanation,
  comparisonButtonRef,
  domain,
  engineId,
  engineProbes,
  expectedDimensions,
  expectedOutputName,
  isRunning,
  onChooseDestination,
  onCompareVariants,
  onCreateAnother,
  onExportRecipe,
  onImportRecipe,
  onPresetSelect,
  onReveal,
  onRun,
  outputFormat,
  outputRoot,
  presetId,
  resourceProjection,
  recipeBusy,
  recipeState,
  result,
  geometryDraft,
  nameTemplate,
  onNameTemplate,
  onApplyDelivery,
  deliverySettings,
  requiresPreview,
  outputPlan,
  checkingOutput,
  cancellingOutput,
  onCancelOutput,
  setOutputFormat,
  setEngineId,
  setGeometryDraft,
  tauri,
  treatmentProfile,
  variantCount,
  comparisonCount,
  workspaceMode,
  sourceBitDepth,
  sourceIcc,
  native16Admissible,
  native16Reason,
  sourceExtension,
}: UpscaleSettingsProps) {
  const locked = isRunning || Boolean(result) || recipeBusy;
  const selectedEngine = engineProbes.find((engine) => engine.engineId === engineId);
  const mlxEngine = engineProbes.find((engine) => engine.engineId === "mflux-seedvr2-3b");
  const native16Source = sourceBitDepth === 16;
  const documentLike = creativeEngineBlockedForDocument(domain);
  const launchBrief =
    result || workspaceMode === "lab"
      ? null
      : singleImageLaunchBrief({
          width: expectedDimensions?.width ?? null,
          height: expectedDimensions?.height ?? null,
          format: outputFormat,
          bitDepth: sourceBitDepth === 16 ? 16 : sourceBitDepth === 8 ? 8 : null,
          destinationLabel: outputRoot
            ? fileName(outputRoot)
            : tauri
              ? "dossier à choisir"
              : "disponible dans l’app macOS",
          workingSetBytes: resourceProjection?.pixelWorkingSetBytes ?? null,
          sourceIccSha256: sourceIcc,
          colorKnown: Boolean(outputPlan),
          reducesImage: Boolean(
            outputPlan &&
            (outputPlan.geometry.effective_scale_x < 1 ||
              outputPlan.geometry.effective_scale_y < 1),
          ),
          aspectChanged: Boolean(
            outputPlan?.geometry.aspect_ratio_changed &&
            ((geometryDraft.mode === "dimensions" && geometryDraft.width && geometryDraft.height) ||
              (geometryDraft.mode === "physical" &&
                geometryDraft.physicalWidth &&
                geometryDraft.physicalHeight)),
          ),
        });

  return (
    <aside {...stylex.props(styles.settings)} aria-label="Réglages de l’upscale">
      <h2 {...stylex.props(styles.settingsTitle)} id="upscale-settings-title" tabIndex={-1}>
        {result ? "Upscale terminé" : "Préparer l’upscale"}
      </h2>
      <p {...stylex.props(styles.settingsIntro)}>
        {result
          ? "La sortie et sa preuve locale sont enregistrées ensemble dans la destination."
          : workspaceMode === "lab"
            ? "Un réglage simple, une destination locale, puis le moteur produit le fichier."
            : "Le profil et le dossier sont au-dessus du format. Après création, l’accueil propose Rouvrir le résultat."}
      </p>

      {!result ? (
        <div {...stylex.props(styles.actionDock)}>
          <Button
            {...stylex.props(styles.primaryAction, styles.dockedPrimaryAction)}
            onClick={onRun}
            disabled={actionDisabled}
            aria-describedby={actionExplanation ? "upscale-disabled-reason" : undefined}
          >
            {isRunning || checkingOutput ? (
              <ActivitySpinner size={18} />
            ) : (
              <ImageUp aria-hidden="true" size={18} />
            )}
            {isRunning
              ? "Upscale en cours…"
              : checkingOutput
                ? "Vérification de la sortie…"
                : requiresPreview
                  ? outputPlan?.canExecute
                    ? `Créer la version ${outputPlan.geometry.target_width} × ${outputPlan.geometry.target_height}`
                    : outputRoot
                      ? "Vérifier la sortie"
                      : "Choisir le dossier et vérifier"
                  : outputRoot
                    ? `Créer la version ${geometryDraft.scale}×`
                    : "Choisir le dossier et créer"}
          </Button>
          {checkingOutput ? (
            <Button
              {...stylex.props(styles.secondaryAction)}
              onClick={onCancelOutput}
              disabled={cancellingOutput}
            >
              {cancellingOutput ? "Annulation…" : "Annuler la vérification"}
            </Button>
          ) : null}
          {actionExplanation ? (
            <p {...stylex.props(styles.disabledExplanation)} id="upscale-disabled-reason">
              {actionExplanation}
            </p>
          ) : null}
          {launchBrief ? (
            <div aria-live="polite">
              <p {...stylex.props(styles.launchBrief)}>{launchBrief.summary}</p>
              <p {...stylex.props(styles.launchBrief)}>{launchBrief.limits}</p>
              {launchBrief.color ? (
                <p {...stylex.props(styles.launchBrief)}>{launchBrief.color}</p>
              ) : null}
              {launchBrief.exception ? (
                <p {...stylex.props(styles.launchException)}>{launchBrief.exception}</p>
              ) : null}
            </div>
          ) : null}
        </div>
      ) : (
        <UpscaleResultBlock
          deliveryPortal={deliveryPortal}
          onDeliveryOpenChange={onDeliveryOpenChange}
          comparisonButtonRef={comparisonButtonRef}
          onCompareVariants={onCompareVariants}
          onCreateAnother={onCreateAnother}
          onReveal={onReveal}
          result={result}
          variantCount={variantCount}
          comparisonCount={comparisonCount}
          workspaceMode={workspaceMode}
        />
      )}

      {!result ? (
        <>
          <div {...stylex.props(styles.settingSection)}>
            <UpscalePresetPicker
              disabled={locked}
              engineProbes={engineProbes}
              labMode={workspaceMode === "lab"}
              native16Source={native16Source}
              onSelect={onPresetSelect}
              presetId={presetId}
            />
          </div>
          <div {...stylex.props(styles.settingSection)}>
            <div {...stylex.props(styles.settingLabel)}>Destination</div>
            {expectedOutputName && (nameTemplate === null || outputPlan || result) ? (
              <div {...stylex.props(styles.deliveryPlate)} aria-live="polite">
                <FileImage {...stylex.props(styles.deliveryIcon)} aria-hidden="true" size={17} />
                <span {...stylex.props(styles.deliveryCopy)}>
                  <span {...stylex.props(styles.deliveryName)}>{expectedOutputName}</span>
                  <span {...stylex.props(styles.deliveryMeta)}>
                    {expectedDimensions
                      ? `${expectedDimensions.width} × ${expectedDimensions.height} px · ${expectedDimensions.megapixels.toLocaleString("fr-FR", { maximumFractionDigits: 2 })} MP`
                      : "Dimensions calculées dès que l’aperçu est prêt"}
                    {sourceBitDepth ? ` · ${sourceBitDepth} bits` : ""}
                    {outputPlan
                      ? sourceIcc
                        ? ` · profil ${sourceIcc.slice(0, 8)}`
                        : " · sans profil couleur"
                      : ""}
                  </span>
                </span>
              </div>
            ) : null}
            <Button
              {...stylex.props(styles.destinationButton)}
              onClick={onChooseDestination}
              disabled={locked || !tauri}
              aria-label={
                outputRoot
                  ? `Dossier de destination : ${outputRoot}`
                  : "Choisir le dossier de destination"
              }
            >
              <FolderOpen aria-hidden="true" size={16} />
              <span {...stylex.props(styles.destinationPath)}>
                {outputRoot ?? (tauri ? "Aucun dossier choisi" : "Disponible dans l’app macOS")}
              </span>
            </Button>
            <p {...stylex.props(styles.settingHint)}>
              L’original n’est jamais remplacé. Si ce nom existe déjà, un numéro est ajouté.
            </p>
          </div>
          <OverRestoreReading
            domain={domain}
            effectiveScaleX={outputPlan?.geometry.effective_scale_x}
            effectiveScaleY={outputPlan?.geometry.effective_scale_y}
            geometryMode={geometryDraft.mode}
            scale={geometryDraft.scale}
            sourceExtension={sourceExtension}
            workspaceMode={workspaceMode}
          />

          <RecipePortability
            disabled={locked}
            domain={domain}
            engineId={engineId}
            treatmentProfile={treatmentProfile}
            onExport={onExportRecipe}
            onImport={onImportRecipe}
            state={recipeState}
            tauri={tauri}
          />

          <OutputGeometryControls
            draft={geometryDraft}
            disabled={locked}
            onChange={setGeometryDraft}
            onSubmit={onRun}
          />
          {outputPlan?.canExecute ? (
            <output {...stylex.props(styles.settingHint)}>
              Sortie vérifiée : {outputPlan.geometry.target_width} ×{" "}
              {outputPlan.geometry.target_height} px.
              {outputPlan.geometry.effective_scale_x < 1 ||
              outputPlan.geometry.effective_scale_y < 1
                ? " Cette cible réduit l’image."
                : ""}
              {outputPlan.geometry.aspect_ratio_changed &&
              ((geometryDraft.mode === "dimensions" &&
                geometryDraft.width &&
                geometryDraft.height) ||
                (geometryDraft.mode === "physical" &&
                  geometryDraft.physicalWidth &&
                  geometryDraft.physicalHeight))
                ? " Les proportions seront modifiées."
                : ""}
            </output>
          ) : null}

          {resourceProjection ? (
            <div {...stylex.props(styles.settingSection)}>
              <ResourcePreflight
                context="single"
                engineId={engineId}
                projection={resourceProjection}
                workspaceMode={workspaceMode}
              />
            </div>
          ) : null}

          {workspaceMode === "lab" ? (
            <details {...stylex.props(styles.advancedDetails)}>
              <summary {...stylex.props(styles.advancedSummary)}>
                <span>Moteur exact</span>
                <span {...stylex.props(styles.advancedSummaryMeta)}>
                  {selectedEngine?.label ?? "Vérification…"}
                </span>
              </summary>
              <fieldset
                {...stylex.props(styles.advancedBody, styles.settingFieldset)}
                disabled={locked}
              >
                <legend {...stylex.props(styles.visuallyHidden)}>Choisir le moteur exact</legend>
                <div {...stylex.props(styles.enginePicker)}>
                  {(
                    [
                      {
                        id: "lanczos",
                        name: "Fidèle",
                        meta: "Lanczos · CPU",
                        Icon: Cpu,
                      },
                      {
                        id: "mflux-seedvr2-3b",
                        name: "Créatif IA",
                        meta: "SeedVR2 · MLX",
                        Icon: Sparkles,
                      },
                    ] as const
                  ).map(({ id, name, meta, Icon }) => {
                    const probe = engineProbes.find((engine) => engine.engineId === id);
                    const unavailable =
                      !probe?.available ||
                      (id === "mflux-seedvr2-3b" && (native16Source || documentLike));
                    return (
                      <Button
                        key={id}
                        {...stylex.props(
                          styles.engineChoice,
                          engineId === id && styles.engineChoiceActive,
                        )}
                        aria-pressed={engineId === id}
                        disabled={locked || unavailable}
                        onClick={() => setEngineId(id)}
                      >
                        <Icon aria-hidden="true" size={17} />
                        <span {...stylex.props(styles.engineChoiceCopy)}>
                          <span {...stylex.props(styles.engineChoiceName)}>{name}</span>
                          <span {...stylex.props(styles.engineChoiceMeta)}>{meta}</span>
                        </span>
                      </Button>
                    );
                  })}
                </div>
                <p {...stylex.props(styles.settingHint)}>
                  {selectedEngine?.detail ?? "Vérification des moteurs locaux en cours…"}
                </p>
                {mlxEngine && !mlxEngine.available ? (
                  <p {...stylex.props(styles.engineUnavailable)}>
                    MLX indisponible sur cette session : {mlxEngine.detail}
                  </p>
                ) : null}
                {native16Source ? (
                  <p {...stylex.props(styles.engineUnavailable)}>
                    {native16Admissible
                      ? "Source 16 bits : SeedVR2 reste refusé. Lanczos native16 produit un master PNG/TIFF uint16."
                      : (native16Reason ??
                        "Cette source 16 bits n’est pas admise sur le chemin d’exécution.")}
                  </p>
                ) : null}
                {documentLike ? (
                  <p {...stylex.props(styles.engineUnavailable)}>
                    Créatif IA reste refusé sur un document. Ce n’est pas un OCR et la géométrie ne
                    change pas.
                  </p>
                ) : null}
              </fieldset>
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

          <fieldset
            {...stylex.props(styles.settingSection, styles.settingFieldset)}
            disabled={locked}
          >
            <legend {...stylex.props(styles.settingLabel)}>Format du fichier</legend>
            <div {...stylex.props(styles.segment, styles.formatSegment)}>
              {(["png", "jpeg", "webp", "tiff"] as const).map((format) => (
                <Button
                  key={format}
                  {...stylex.props(
                    styles.segmentButton,
                    styles.formatButton,
                    outputFormat === format && styles.segmentActive,
                  )}
                  aria-pressed={outputFormat === format}
                  disabled={native16Source && (format === "jpeg" || format === "webp")}
                  onClick={() => setOutputFormat(format)}
                >
                  {format === "jpeg" ? "JPEG" : format.toUpperCase()}
                </Button>
              ))}
            </div>
            <p {...stylex.props(styles.settingHint)}>
              {native16Source
                ? "Master 16 bits : PNG et TIFF seulement. JPEG et WebP restent refusés tant qu’une quantification volontaire n’existe pas."
                : "PNG et TIFF sont sans perte. JPEG et WebP utilisent une qualité élevée de 95."}
            </p>
          </fieldset>

          <DeliveryOptions
            settings={deliverySettings}
            disabled={locked}
            nameTemplate={nameTemplate}
            onNameTemplate={onNameTemplate}
            onApply={onApplyDelivery}
            onVerify={onRun}
          />

          <div {...stylex.props(styles.settingSection)}>
            <div {...stylex.props(styles.engineRow)}>
              <ShieldCheck {...stylex.props(styles.engineIcon)} aria-hidden="true" size={17} />
              <span {...stylex.props(styles.engineName)}>Original préservé</span>
              <span {...stylex.props(styles.engineMeta)}>sortie et journal séparés</span>
            </div>
          </div>
        </>
      ) : null}
    </aside>
  );
}
