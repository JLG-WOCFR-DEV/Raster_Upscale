import { Button } from "@base-ui/react/button";
import { Checkbox } from "@base-ui/react/checkbox";
import * as stylex from "@stylexjs/stylex";
import {
  ArrowDown,
  ArrowUp,
  AlertTriangle,
  Check,
  CircleStop,
  Clock3,
  FileImage,
  FolderOpen,
  ImagePlus,
  ListRestart,
  Pause,
  RotateCcw,
  ScanSearch,
  Trash2,
  X,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type RefObject } from "react";

import { ActivitySpinner } from "../ActivitySpinner";
import { failureReading } from "./failureAction";
import { BatchComparisonDialog, type BatchComparisonSelection } from "./BatchComparisonDialog";
import {
  itemEffectiveFormat,
  itemFormatLabel,
  itemGeometryOverrideLabel,
  itemGeometryOverrideTitle,
  lanczosItemOverrideLabel,
  lanczosItemOverrideTitle,
  overlayScale,
  PER_ITEM_ENGINE_UNAVAILABLE_REASON,
  PRODUCT_OUTPUT_FORMATS,
} from "./batchItemIdentity";
import {
  applySelectionCommand,
  emptyBatchSelection,
  formatSelectionState,
  hiddenSelectedCount,
  overlayTriState,
  pruneSelectionState,
  selectedPathList,
  selectionChangeAnnouncement,
  selectionCommandFromKeyboard,
  selectionCommandFromPointer,
  selectionValueSummary,
  visibleCheckboxState,
  type BatchSelectionOverlayPatch,
} from "./batchItemSelection";
import { BatchQueueSelectionBar } from "./BatchQueueSelectionBar";
import {
  batchItemCompareLabel,
  batchItemRevealLabel,
  batchItemRetryLabel,
} from "./batchItemComparison";
import { batchQueueStyles as styles } from "./batchQueueStyles";
import type { BatchPreflightIssue } from "./batchDraftPreflight";
import {
  batchConsultationView,
  isBatchExecutionOrderView,
  type BatchConsultationSort,
} from "./batchQueueView";
import { formatBytes, formatFrenchCount, previewBatchDeliveryName } from "./format";
import { localImageUrl } from "./io";
import type { BatchPreparationProgress, BatchPreparationReport } from "./useBatchImageSelection";
import type { QueueState } from "./useBatchRunRequest";
import type {
  OutputFormat,
  PreparedImage,
  UpscaleBatchItem,
  UpscaleBatchResult,
  UpscaleEngineId,
  UpscaleProgressEvent,
  UpscaleTreatmentProfile,
} from "./types";

function statusLabel(status: UpscaleBatchItem["status"], active: boolean): string {
  if (active) return "En cours";
  return {
    pending: "En attente",
    running: "En cours",
    succeeded: "Terminée",
    failed: "Échec",
    skipped: "Ignorée",
  }[status];
}

function statusIcon(status: UpscaleBatchItem["status"], active: boolean) {
  if (active || status === "running") return <ActivitySpinner size={15} />;
  if (status === "succeeded") return <Check aria-hidden="true" size={15} />;
  if (status === "failed") return <X aria-hidden="true" size={15} />;
  if (status === "skipped") return <CircleStop aria-hidden="true" size={15} />;
  return <Clock3 aria-hidden="true" size={15} />;
}

function QueueThumbnail({
  path,
  tauri,
  onDimensions,
}: {
  path: string;
  tauri: boolean;
  onDimensions?: (width: number, height: number) => void;
}) {
  return (
    <span {...stylex.props(styles.thumbnail)} aria-hidden="true">
      <FileImage size={17} />
      {tauri ? (
        <img
          {...stylex.props(styles.thumbnailImage)}
          src={localImageUrl(path)}
          alt=""
          loading="lazy"
          decoding="async"
          onLoad={(event) =>
            onDimensions?.(event.currentTarget.naturalWidth, event.currentTarget.naturalHeight)
          }
          onError={(event) => {
            event.currentTarget.hidden = true;
          }}
        />
      ) : null}
    </span>
  );
}

function QueueItemRow({
  item,
  active,
  busy,
  tauri,
  onCompare,
  onReveal,
  onRetry,
}: {
  item: UpscaleBatchItem;
  active: boolean;
  busy: boolean;
  tauri: boolean;
  onCompare: (item: UpscaleBatchItem, trigger: HTMLButtonElement) => void;
  onReveal: (path: string) => void;
  onRetry: (itemId: string) => void;
}) {
  return (
    <li {...stylex.props(styles.itemRow)}>
      <span
        {...stylex.props(
          styles.statusIcon,
          (active || item.status === "running") && styles.statusRunning,
          item.status === "succeeded" && styles.statusSuccess,
          item.status === "failed" && styles.statusFailure,
        )}
      >
        {statusIcon(item.status, active)}
      </span>
      <QueueThumbnail path={item.outputPath ?? item.sourcePath} tauri={tauri} />
      <span {...stylex.props(styles.itemMain)}>
        <strong {...stylex.props(styles.itemName)} title={item.sourcePath}>
          {item.fileName}
        </strong>
        <span
          {...stylex.props(styles.itemMeta)}
          title={
            item.deliverySource === "override"
              ? "Livraison propre à l’item"
              : item.deliverySource === "inherited-batch"
                ? "Livraison héritée d’une file homogène"
                : "Livraison héritée du lot"
          }
        >
          {item.sourceWidth} × {item.sourceHeight} → {item.targetWidth} × {item.targetHeight}
          {item.outputFormat ? ` · ${itemFormatLabel(item.outputFormat)}` : ""}
          {item.attemptCount > 1 ? ` · ${item.attemptCount} tentatives` : ""}
        </span>
        {item.error ? (
          <output {...stylex.props(styles.itemError)} title={item.error}>
            {failureReading(item.error).action}
          </output>
        ) : null}
      </span>
      <span {...stylex.props(styles.itemState)}>{statusLabel(item.status, active)}</span>
      <span {...stylex.props(styles.rowActions)}>
        {item.outputPath ? (
          <Button
            {...stylex.props(styles.smallButton)}
            aria-label={batchItemCompareLabel(item.fileName)}
            onClick={(event) => onCompare(item, event.currentTarget)}
            disabled={busy}
          >
            <ScanSearch aria-hidden="true" size={14} />
            Comparer
          </Button>
        ) : null}
        {item.outputPath ? (
          <Button
            {...stylex.props(styles.smallButton)}
            aria-label={batchItemRevealLabel(item.fileName)}
            onClick={() => onReveal(item.outputPath!)}
            disabled={busy}
          >
            <FolderOpen aria-hidden="true" size={14} />
            Finder
          </Button>
        ) : null}
        {item.status === "failed" ? (
          <Button
            {...stylex.props(styles.smallButton)}
            aria-label={batchItemRetryLabel(item.fileName)}
            onClick={() => onRetry(item.itemId)}
            disabled={busy}
          >
            <RotateCcw aria-hidden="true" size={14} />
            Réessayer
          </Button>
        ) : null}
      </span>
    </li>
  );
}

function issueName(path: string): string {
  return path.split(/[\\/]/).at(-1) ?? path;
}

function BatchPreparationNotice({
  busy,
  report,
  onDismiss,
  onRetry,
}: {
  busy: boolean;
  report: BatchPreparationReport;
  onDismiss: () => void;
  onRetry: () => void;
}) {
  const retryable = report.issues.filter(({ kind }) => kind === "prepare").length;
  const visibleIssues = report.issues.slice(0, 3);
  return (
    <section {...stylex.props(styles.partialNotice)} aria-live="polite">
      <AlertTriangle {...stylex.props(styles.partialIcon)} aria-hidden="true" size={17} />
      <div {...stylex.props(styles.partialCopy)}>
        <strong {...stylex.props(styles.partialTitle)}>
          {report.acceptedCount
            ? `${formatFrenchCount(report.acceptedCount, "image ajoutée", "images ajoutées")} · ${formatFrenchCount(report.issues.length, "ignorée", "ignorées")}`
            : formatFrenchCount(report.issues.length, "image non ajoutée", "images non ajoutées")}
        </strong>
        <span {...stylex.props(styles.partialDetail)}>
          Les fichiers valides restent dans la file d’attente. Seuls les éléments ci-dessous
          demandent une action.
        </span>
        <ul {...stylex.props(styles.partialList)}>
          {visibleIssues.map((issue) => (
            <li key={`${issue.kind}:${issue.path}`}>
              <strong>{issueName(issue.path)}</strong> · {issue.message}
            </li>
          ))}
        </ul>
        {report.issues.length > visibleIssues.length ? (
          <span {...stylex.props(styles.partialMore)}>
            +{" "}
            {formatFrenchCount(
              report.issues.length - visibleIssues.length,
              "autre fichier",
              "autres fichiers",
            )}
          </span>
        ) : null}
      </div>
      <span {...stylex.props(styles.partialActions)}>
        {retryable ? (
          <Button {...stylex.props(styles.noticeButton)} disabled={busy} onClick={onRetry}>
            <RotateCcw aria-hidden="true" size={14} />
            Réessayer {formatFrenchCount(retryable, "fichier", "fichiers")}
          </Button>
        ) : null}
        <Button {...stylex.props(styles.noticeButton)} disabled={busy} onClick={onDismiss}>
          <X aria-hidden="true" size={14} />
          Masquer
        </Button>
      </span>
    </section>
  );
}

function ItemOverrideCheckbox({
  checked,
  disabled,
  label,
  title,
  fileName,
  onCheckedChange,
}: {
  checked: boolean;
  disabled: boolean;
  label: string;
  title: string;
  fileName: string;
  onCheckedChange: (checked: boolean) => void;
}) {
  return (
    <Checkbox.Root
      {...stylex.props(styles.itemOverride)}
      checked={checked}
      disabled={disabled}
      title={title}
      aria-label={`${label} pour ${fileName}`}
      onCheckedChange={onCheckedChange}
    >
      <span {...stylex.props(styles.itemOverrideBox, checked ? styles.itemOverrideBoxOn : null)}>
        <Checkbox.Indicator {...stylex.props(styles.itemOverrideMark)}>
          <Check aria-hidden="true" size={11} />
        </Checkbox.Indicator>
      </span>
      <span>{label}</span>
    </Checkbox.Root>
  );
}

export function BatchQueuePane({
  state,
  busy,
  tauri,
  images,
  result,
  summary,
  dragging,
  scale,
  progress,
  percent,
  phase,
  activeItem,
  preparationProgress,
  preparationReport,
  onOpenBatch,
  onChooseImages,
  onChooseFolder,
  onPause,
  onCancel,
  onDraggingChange,
  onBrowserFiles,
  onRememberDimensions,
  onDismissPreparationReport,
  onRemoveImage,
  onRemoveImages,
  onMoveImage,
  onReveal,
  onRetry,
  onRetryPreparation,
  onToggleItemOverride,
  overlayPaths,
  onToggleItemGeometry,
  geometryOverlayPaths,
  outputFormat,
  formatOverlays,
  onItemFormatChange,
  onApplySelectionOverlays,
  preflightIssues,
  engineId,
  treatmentProfile,
  portalContainer,
}: {
  state: QueueState;
  busy: boolean;
  tauri: boolean;
  images: PreparedImage[];
  result: UpscaleBatchResult | null;
  summary: string | null;
  dragging: boolean;
  scale: 2 | 4;
  progress: UpscaleProgressEvent | null;
  percent: number | null;
  phase: { label: string; detail: string };
  activeItem: string | null;
  preparationProgress: BatchPreparationProgress | null;
  preparationReport: BatchPreparationReport | null;
  onOpenBatch: () => void;
  onChooseImages: () => void;
  onChooseFolder: (recursive: boolean) => void;
  onPause: () => void;
  onCancel: () => void;
  onDraggingChange: (dragging: boolean) => void;
  onBrowserFiles: (files: FileList | null) => void;
  onRememberDimensions: (path: string, width: number, height: number) => void;
  onDismissPreparationReport: () => void;
  onRemoveImage: (path: string) => void;
  onRemoveImages: (paths: readonly string[]) => void;
  onMoveImage: (path: string, direction: "up" | "down") => void;
  onReveal: (path: string) => void;
  onRetry: (itemId: string) => void;
  onRetryPreparation: () => void;
  onToggleItemOverride: (path: string, enabled: boolean) => void;
  overlayPaths: ReadonlySet<string>;
  onToggleItemGeometry: (path: string, enabled: boolean) => void;
  geometryOverlayPaths: ReadonlySet<string>;
  outputFormat: OutputFormat;
  formatOverlays: ReadonlyMap<string, OutputFormat>;
  onItemFormatChange: (path: string, format: OutputFormat | null) => void;
  onApplySelectionOverlays: (patch: BatchSelectionOverlayPatch) => void;
  preflightIssues: readonly BatchPreflightIssue[];
  engineId: UpscaleEngineId;
  treatmentProfile: UpscaleTreatmentProfile;
  portalContainer: RefObject<HTMLDivElement | null>;
}) {
  const [comparison, setComparison] = useState<BatchComparisonSelection | null>(null);
  const [includeSubfolders, setIncludeSubfolders] = useState(false);
  const [consultationQuery, setConsultationQuery] = useState("");
  const [consultationSort, setConsultationSort] = useState<BatchConsultationSort>("queue");
  const [selectionState, setSelection] = useState(emptyBatchSelection);
  const [selectionNotice, setSelectionNotice] = useState<string | null>(null);
  const listRef = useRef<HTMLUListElement>(null);
  const pendingFocusRef = useRef(false);
  const stopButtonRef = useRef<HTMLButtonElement>(null);
  const pointerModsRef = useRef({ shiftKey: false, metaKey: false, ctrlKey: false });
  const overrideLabel = lanczosItemOverrideLabel(engineId, treatmentProfile);
  const overrideTitle = lanczosItemOverrideTitle(engineId, treatmentProfile);
  const geometryLabel = itemGeometryOverrideLabel(scale);
  const geometryTitle = itemGeometryOverrideTitle(scale);
  const executionOrderView = isBatchExecutionOrderView(consultationQuery, consultationSort);
  const issuesByPath = useMemo(() => {
    const grouped = new Map<string, BatchPreflightIssue[]>();
    for (const issue of preflightIssues) {
      const list = grouped.get(issue.path) ?? [];
      list.push(issue);
      grouped.set(issue.path, list);
    }
    return grouped;
  }, [preflightIssues]);
  const blockingCount = preflightIssues.filter((issue) => issue.severity === "blocking").length;
  const visibleImages = useMemo(
    () => batchConsultationView(images, consultationQuery, consultationSort),
    [consultationQuery, consultationSort, images],
  );
  const visiblePaths = useMemo(() => visibleImages.map((image) => image.path), [visibleImages]);
  const livePaths = useMemo(() => new Set(images.map((image) => image.path)), [images]);
  const selection = pruneSelectionState(selectionState, livePaths);
  if (selection !== selectionState) setSelection(selection);
  const selectedPaths = selectedPathList(selection.selected);
  const geometryState = overlayTriState(selectedPaths, geometryOverlayPaths);
  const formatState = formatSelectionState(selectedPaths, formatOverlays);
  const sharpeningState = overrideLabel
    ? overlayTriState(selectedPaths, overlayPaths)
    : ("hidden" as const);
  const overlayScaleLabel = itemGeometryOverrideLabel(scale);
  const selectionSummary = selectionValueSummary({
    count: selection.selected.size,
    geometry: geometryState,
    overlayScaleLabel,
    format: formatState,
    sharpening: sharpeningState,
    batchFormatLabel: itemFormatLabel(outputFormat),
  });
  const visibleState = visibleCheckboxState(visiblePaths, selection.selected);
  const hiddenCount = hiddenSelectedCount(selection.selected, visiblePaths);
  const moveUnavailableReason =
    "Le tri ou le filtre affiché ne change pas l’ordre d’exécution ni les identifiants.";

  useEffect(() => {
    if (!pendingFocusRef.current || !selection.focus) return;
    pendingFocusRef.current = false;
    const node = listRef.current?.querySelector(
      `[data-selection-path="${CSS.escape(selection.focus)}"]`,
    );
    if (node instanceof HTMLElement) node.focus();
  }, [selection.focus]);

  useEffect(() => {
    if (state === "running") stopButtonRef.current?.focus();
  }, [state]);

  function announce(message: string) {
    setSelectionNotice(message);
  }

  function handleSelectionKeyDown(event: KeyboardEvent<HTMLElement>) {
    if (busy) return;
    const target = event.target;
    if (
      target instanceof HTMLSelectElement ||
      target instanceof HTMLInputElement ||
      target instanceof HTMLTextAreaElement
    ) {
      return;
    }
    const command = selectionCommandFromKeyboard(event);
    if (!command) return;
    if (command.type === "toggle-focus") return;
    event.preventDefault();
    if (command.type === "move-focus") pendingFocusRef.current = true;
    setSelection((current) => applySelectionCommand(current, visiblePaths, command));
  }

  function applyPointerSelection(
    path: string,
    event: { shiftKey: boolean; metaKey: boolean; ctrlKey: boolean },
    source: "checkbox" | "row",
  ) {
    setSelection((current) =>
      applySelectionCommand(
        current,
        visiblePaths,
        selectionCommandFromPointer(path, event, source),
      ),
    );
  }

  return (
    <div {...stylex.props(styles.queuePane)}>
      <header {...stylex.props(styles.sectionHeader)}>
        <div>
          <p {...stylex.props(styles.eyebrow)}>Fichiers locaux</p>
          <h2 {...stylex.props(styles.sectionTitle)}>
            {result
              ? summary
              : images.length
                ? `${formatFrenchCount(images.length, "image", "images")} dans la file d’attente`
                : "Nouvelle file"}
          </h2>
        </div>
        <div {...stylex.props(styles.headerActions)}>
          <Button {...stylex.props(styles.secondaryButton)} onClick={onOpenBatch} disabled={busy}>
            <ListRestart aria-hidden="true" size={16} />
            Reprendre une file
          </Button>
          {!result ? (
            <>
              <Button
                {...stylex.props(styles.secondaryButton)}
                onClick={onChooseImages}
                disabled={busy}
              >
                <ImagePlus aria-hidden="true" size={16} />
                Ajouter
              </Button>
              {tauri ? (
                <>
                  <Button
                    {...stylex.props(styles.secondaryButton)}
                    onClick={() => onChooseFolder(includeSubfolders)}
                    disabled={busy}
                  >
                    <FolderOpen aria-hidden="true" size={16} />
                    Dossier
                  </Button>
                  <Checkbox.Root
                    {...stylex.props(styles.itemOverride)}
                    checked={includeSubfolders}
                    disabled={busy}
                    title="Sans cette case, seuls les fichiers du dossier choisi sont listés."
                    aria-label="Inclure les sous-dossiers"
                    onCheckedChange={(checked) => setIncludeSubfolders(checked === true)}
                  >
                    <span
                      {...stylex.props(
                        styles.itemOverrideBox,
                        includeSubfolders ? styles.itemOverrideBoxOn : null,
                      )}
                    >
                      <Checkbox.Indicator {...stylex.props(styles.itemOverrideMark)}>
                        <Check aria-hidden="true" size={11} />
                      </Checkbox.Indicator>
                    </span>
                    <span>Sous-dossiers</span>
                  </Checkbox.Root>
                </>
              ) : null}
            </>
          ) : null}
        </div>
      </header>

      {state === "running" || state === "pausing" || state === "cancelling" ? (
        <div {...stylex.props(styles.progressCard)} aria-live="polite" aria-busy="true">
          <div {...stylex.props(styles.progressTop)}>
            <span>
              <strong {...stylex.props(styles.progressHeading)}>
                <ActivitySpinner size={16} />
                {state === "pausing"
                  ? "Pause après l’image active"
                  : state === "cancelling"
                    ? "Arrêt du traitement en cours"
                    : phase.label}
              </strong>
              <span {...stylex.props(styles.progressDetail)}>
                {state === "pausing"
                  ? "L’image active se termine, puis la file sera enregistrée."
                  : (progress?.message ?? phase.detail)}
              </span>
            </span>
            <output {...stylex.props(styles.progressValue)}>
              {percent === null ? "…" : `${percent} %`}
            </output>
          </div>
          <progress
            {...stylex.props(styles.visuallyHidden)}
            aria-label={
              state === "pausing"
                ? "Pause après l’image active"
                : state === "cancelling"
                  ? "Arrêt du traitement en cours"
                  : phase.label
            }
            max={100}
            value={percent ?? undefined}
          />
          <div {...stylex.props(styles.progressTrack)} aria-hidden="true">
            <span {...stylex.props(styles.progressFill)} style={{ width: `${percent ?? 7}%` }} />
          </div>
          <span {...stylex.props(styles.progressActions)}>
            {state !== "cancelling" ? (
              <Button
                {...stylex.props(styles.pauseButton)}
                onClick={onPause}
                disabled={state === "pausing"}
              >
                {state === "pausing" ? (
                  <ActivitySpinner size={15} />
                ) : (
                  <Pause aria-hidden="true" size={15} />
                )}
                {state === "pausing" ? "Pause demandée" : "Pause"}
              </Button>
            ) : null}
            <Button
              ref={stopButtonRef}
              {...stylex.props(styles.stopButton)}
              onClick={onCancel}
              disabled={state === "cancelling"}
            >
              {state === "cancelling" ? (
                <ActivitySpinner size={15} />
              ) : (
                <CircleStop aria-hidden="true" size={15} />
              )}
              {state === "cancelling" ? "Arrêt demandé" : "Arrêter"}
            </Button>
          </span>
        </div>
      ) : null}

      {state === "preparing" && (images.length > 0 || result) ? (
        <output {...stylex.props(styles.progressCard)} aria-live="polite" aria-busy="true">
          <span {...stylex.props(styles.progressHeading)}>
            <ActivitySpinner size={16} />
            Lecture locale en cours
          </span>
          <span {...stylex.props(styles.progressDetail)}>
            {preparationProgress
              ? `Préparation bornée · ${preparationProgress.completed}/${preparationProgress.total} fichiers lus · 4 lectures maximum en parallèle.`
              : "Préparation des images ou ouverture de la file enregistrée."}
          </span>
        </output>
      ) : null}

      {state === "idle" && preparationReport ? (
        <BatchPreparationNotice
          busy={busy}
          onDismiss={onDismissPreparationReport}
          onRetry={onRetryPreparation}
          report={preparationReport}
        />
      ) : null}

      {!result && images.length === 0 ? (
        <button
          {...stylex.props(styles.dropZone, dragging && styles.dropActive)}
          type="button"
          aria-label="Choisir des images pour la file d’attente"
          aria-busy={state === "preparing"}
          disabled={state === "preparing"}
          onClick={onChooseImages}
          onDragEnter={(event) => {
            event.preventDefault();
            onDraggingChange(true);
          }}
          onDragOver={(event) => event.preventDefault()}
          onDragLeave={() => onDraggingChange(false)}
          onDrop={(event) => {
            event.preventDefault();
            onDraggingChange(false);
            onBrowserFiles(event.dataTransfer.files);
          }}
        >
          <span {...stylex.props(styles.dropGlyph)}>
            {state === "preparing" ? <ActivitySpinner size={26} /> : <FileImage size={26} />}
          </span>
          <strong>
            {preparationProgress
              ? `Préparation ${preparationProgress.completed}/${preparationProgress.total}`
              : dragging
                ? "Relâche les images ici"
                : "Dépose plusieurs images"}
          </strong>
          <span>
            Une seule session de moteur, des résultats enregistrés image par image. Les dossiers
            s’ajoutent avec Dossier ; les sous-dossiers restent une option explicite.
          </span>
          <span {...stylex.props(styles.dropAction)}>Choisir des images</span>
        </button>
      ) : null}

      {!result && images.length ? (
        <>
          <div {...stylex.props(styles.viewBar)}>
            <label {...stylex.props(styles.viewField)}>
              <span>Filtrer</span>
              <input
                {...stylex.props(styles.viewInput)}
                type="search"
                value={consultationQuery}
                disabled={busy}
                placeholder="Nom ou chemin relatif"
                aria-label="Filtrer la file affichée"
                onChange={(event) => setConsultationQuery(event.target.value)}
              />
            </label>
            <label {...stylex.props(styles.viewField)}>
              <span>Tri affiché</span>
              <select
                {...stylex.props(styles.viewSelect)}
                aria-label="Trier la file affichée"
                disabled={busy}
                value={consultationSort}
                onChange={(event) =>
                  setConsultationSort(event.target.value as BatchConsultationSort)
                }
              >
                <option value="queue">Ordre de la file</option>
                <option value="name">Nom</option>
                <option value="relative">Chemin relatif</option>
              </select>
            </label>
          </div>
          {executionOrderView ? null : (
            <p {...stylex.props(styles.queueHint)}>{moveUnavailableReason}</p>
          )}
          {blockingCount ? (
            <p {...stylex.props(styles.queueHint)}>
              {formatFrenchCount(blockingCount, "blocage", "blocages")} dans le plan actuel. Les
              images valides restent dans la file ; le lancement attend une correction.
            </p>
          ) : null}
          <BatchQueueSelectionBar
            busy={busy}
            visibleCount={visiblePaths.length}
            selectedCount={selection.selected.size}
            hiddenCount={hiddenCount}
            visibleState={visibleState}
            summary={selectionSummary}
            notice={selectionNotice}
            geometry={geometryState}
            overlayScaleLabel={overlayScaleLabel}
            format={formatState}
            batchFormat={outputFormat}
            sharpening={sharpeningState}
            sharpeningLabel={overrideLabel}
            onSelectVisible={() =>
              setSelection((current) =>
                applySelectionCommand(current, visiblePaths, { type: "select-visible" }),
              )
            }
            onDeselectVisible={() =>
              setSelection((current) =>
                applySelectionCommand(current, visiblePaths, { type: "deselect-visible" }),
              )
            }
            onDeselectAll={() =>
              setSelection((current) =>
                applySelectionCommand(current, visiblePaths, { type: "deselect-all" }),
              )
            }
            onApplyGeometry={(enabled) => {
              onApplySelectionOverlays({ paths: selectedPaths, geometry: enabled });
              announce(
                selectionChangeAnnouncement({
                  count: selectedPaths.length,
                  geometry: enabled,
                  overlayScaleLabel,
                  batchFormatLabel: itemFormatLabel(outputFormat),
                  sharpeningLabel: overrideLabel,
                }),
              );
            }}
            onApplyFormat={(format) => {
              onApplySelectionOverlays({ paths: selectedPaths, format });
              announce(
                selectionChangeAnnouncement({
                  count: selectedPaths.length,
                  overlayScaleLabel,
                  format,
                  batchFormatLabel: itemFormatLabel(outputFormat),
                  sharpeningLabel: overrideLabel,
                }),
              );
            }}
            onApplySharpening={(enabled) => {
              onApplySelectionOverlays({ paths: selectedPaths, sharpening: enabled });
              announce(
                selectionChangeAnnouncement({
                  count: selectedPaths.length,
                  overlayScaleLabel,
                  sharpening: enabled,
                  batchFormatLabel: itemFormatLabel(outputFormat),
                  sharpeningLabel: overrideLabel,
                }),
              );
            }}
            onRevertInheritance={() => {
              onApplySelectionOverlays({
                paths: selectedPaths,
                geometry: false,
                format: null,
                sharpening: overrideLabel ? false : undefined,
              });
              announce(
                selectionChangeAnnouncement({
                  count: selectedPaths.length,
                  inheritAll: true,
                  overlayScaleLabel,
                  batchFormatLabel: itemFormatLabel(outputFormat),
                  sharpeningLabel: overrideLabel,
                }),
              );
            }}
            onRemoveSelected={() => {
              onRemoveImages(selectedPaths);
              announce(
                selectionChangeAnnouncement({
                  count: selectedPaths.length,
                  overlayScaleLabel,
                  batchFormatLabel: itemFormatLabel(outputFormat),
                  sharpeningLabel: overrideLabel,
                  removed: true,
                }),
              );
              setSelection(emptyBatchSelection());
            }}
            onKeyDown={handleSelectionKeyDown}
          />
          <ul ref={listRef} {...stylex.props(styles.draftList)} aria-label="Images de la file">
            {visibleImages.map((image) => {
              const queueIndex = images.findIndex((entry) => entry.path === image.path);
              const itemScale = geometryOverlayPaths.has(image.path) ? overlayScale(scale) : scale;
              const itemFormat = itemEffectiveFormat(image.path, outputFormat, formatOverlays);
              const deliveryName = previewBatchDeliveryName(image.fileName, scale, itemFormat);
              const canReorder = executionOrderView && !busy;
              const selected = selection.selected.has(image.path);
              return (
                <li
                  key={image.path}
                  {...stylex.props(
                    styles.draftRow,
                    styles.draftRowWithOverride,
                    selected ? styles.draftRowSelected : null,
                  )}
                >
                  <Checkbox.Root
                    {...stylex.props(styles.itemOverride)}
                    checked={selected}
                    disabled={busy}
                    data-selection-control="true"
                    data-selection-path={image.path}
                    aria-label={`Sélectionner ${image.fileName}`}
                    onPointerDown={(event) => {
                      pointerModsRef.current = event;
                    }}
                    onKeyDown={handleSelectionKeyDown}
                    onCheckedChange={() => {
                      applyPointerSelection(image.path, pointerModsRef.current, "checkbox");
                      pointerModsRef.current = {
                        shiftKey: false,
                        metaKey: false,
                        ctrlKey: false,
                      };
                    }}
                  >
                    <span
                      {...stylex.props(
                        styles.itemOverrideBox,
                        selected ? styles.itemOverrideBoxOn : null,
                      )}
                    >
                      <Checkbox.Indicator {...stylex.props(styles.itemOverrideMark)}>
                        <Check aria-hidden="true" size={11} />
                      </Checkbox.Indicator>
                    </span>
                  </Checkbox.Root>
                  <QueueThumbnail
                    path={image.path}
                    tauri={tauri}
                    onDimensions={(width, height) =>
                      onRememberDimensions(image.path, width, height)
                    }
                  />
                  <span {...stylex.props(styles.itemMain)}>
                    <strong {...stylex.props(styles.itemName)}>{image.fileName}</strong>
                    <span {...stylex.props(styles.itemMeta)}>
                      {image.relativeSource && image.relativeSource !== image.fileName
                        ? `${image.relativeSource} · `
                        : ""}
                      {image.width && image.height
                        ? `${image.width} × ${image.height} → ${image.width * itemScale} × ${image.height * itemScale} · `
                        : ""}
                      {itemFormatLabel(itemFormat)} · {deliveryName} ·{" "}
                      {formatBytes(image.sizeBytes)}
                    </span>
                    {issuesByPath.get(image.path)?.map((issue) => (
                      <output
                        key={`${issue.code}:${issue.path}`}
                        {...stylex.props(
                          issue.severity === "blocking" ? styles.itemError : styles.queueHint,
                        )}
                      >
                        {issue.message} {issue.action}
                      </output>
                    ))}
                  </span>
                  <span {...stylex.props(styles.itemOverrides)}>
                    <ItemOverrideCheckbox
                      checked={geometryOverlayPaths.has(image.path)}
                      disabled={busy}
                      label={geometryLabel}
                      title={geometryTitle}
                      fileName={image.fileName}
                      onCheckedChange={(checked) => onToggleItemGeometry(image.path, checked)}
                    />
                    <label
                      {...stylex.props(styles.itemFormat)}
                      title="Format de livraison pour cette image seulement. L’ordre visuel ne change pas l’identifiant d’item."
                    >
                      <select
                        {...stylex.props(styles.itemFormatSelect)}
                        aria-label={`Format pour ${image.fileName}`}
                        disabled={busy}
                        value={formatOverlays.get(image.path) ?? ""}
                        onChange={(event) => {
                          const value = event.target.value;
                          onItemFormatChange(
                            image.path,
                            value === "" ? null : (value as OutputFormat),
                          );
                        }}
                      >
                        <option value="">{itemFormatLabel(outputFormat)} · lot</option>
                        {PRODUCT_OUTPUT_FORMATS.filter((format) => format !== outputFormat).map(
                          (format) => (
                            <option key={format} value={format}>
                              {itemFormatLabel(format)}
                            </option>
                          ),
                        )}
                      </select>
                    </label>
                    {overrideLabel && overrideTitle ? (
                      <ItemOverrideCheckbox
                        checked={overlayPaths.has(image.path)}
                        disabled={busy}
                        label={overrideLabel}
                        title={overrideTitle}
                        fileName={image.fileName}
                        onCheckedChange={(checked) => onToggleItemOverride(image.path, checked)}
                      />
                    ) : null}
                  </span>
                  <span {...stylex.props(styles.draftActions)}>
                    <Button
                      {...stylex.props(styles.iconButton)}
                      aria-label={`Monter ${image.fileName} dans l’ordre d’exécution`}
                      title={
                        executionOrderView
                          ? "Monter dans l’ordre d’exécution. L’identifiant d’item ne change pas."
                          : moveUnavailableReason
                      }
                      onClick={() => onMoveImage(image.path, "up")}
                      disabled={!canReorder || queueIndex <= 0}
                    >
                      <ArrowUp aria-hidden="true" size={14} />
                    </Button>
                    <Button
                      {...stylex.props(styles.iconButton)}
                      aria-label={`Descendre ${image.fileName} dans l’ordre d’exécution`}
                      title={
                        executionOrderView
                          ? "Descendre dans l’ordre d’exécution. L’identifiant d’item ne change pas."
                          : moveUnavailableReason
                      }
                      onClick={() => onMoveImage(image.path, "down")}
                      disabled={!canReorder || queueIndex < 0 || queueIndex >= images.length - 1}
                    >
                      <ArrowDown aria-hidden="true" size={14} />
                    </Button>
                    <Button
                      {...stylex.props(styles.iconButton, styles.removeButton)}
                      aria-label={`Retirer ${image.fileName}`}
                      title="Retirer"
                      onClick={() => onRemoveImage(image.path)}
                      disabled={busy}
                    >
                      <Trash2 aria-hidden="true" size={14} />
                    </Button>
                  </span>
                </li>
              );
            })}
          </ul>
        </>
      ) : null}

      {!result && images.length ? (
        <p {...stylex.props(styles.queueHint)}>{PER_ITEM_ENGINE_UNAVAILABLE_REASON}</p>
      ) : null}

      {result ? (
        <ul {...stylex.props(styles.resultList)}>
          {result.items.map((item) => (
            <QueueItemRow
              key={item.itemId}
              item={item}
              active={item.itemId === activeItem && busy}
              busy={busy}
              tauri={tauri}
              onCompare={(item, trigger) => setComparison({ item, trigger })}
              onReveal={onReveal}
              onRetry={onRetry}
            />
          ))}
        </ul>
      ) : null}
      <BatchComparisonDialog
        key={comparison?.item.itemId ?? "closed"}
        selection={comparison}
        portalContainer={portalContainer}
        onClose={() => setComparison(null)}
      />
    </div>
  );
}
