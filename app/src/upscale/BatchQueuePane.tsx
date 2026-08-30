import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import {
  ArrowDown,
  ArrowUp,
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
import { useState, type RefObject } from "react";

import { ActivitySpinner } from "../ActivitySpinner";
import { BatchComparisonDialog, type BatchComparisonSelection } from "./BatchComparisonDialog";
import { batchQueueStyles as styles } from "./batchQueueStyles";
import { formatBytes } from "./format";
import { localImageUrl } from "./io";
import type { QueueState } from "./useBatchRunRequest";
import type {
  PreparedImage,
  UpscaleBatchItem,
  UpscaleBatchResult,
  UpscaleProgressEvent,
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
        <span {...stylex.props(styles.itemMeta)}>
          {item.sourceWidth} × {item.sourceHeight} → {item.targetWidth} × {item.targetHeight}
          {item.attemptCount > 1 ? ` · ${item.attemptCount} tentatives` : ""}
        </span>
        {item.error ? (
          <span {...stylex.props(styles.itemError)} title={item.error}>
            {item.error}
          </span>
        ) : null}
      </span>
      <span {...stylex.props(styles.itemState)}>{statusLabel(item.status, active)}</span>
      <span {...stylex.props(styles.rowActions)}>
        {item.outputPath ? (
          <Button
            {...stylex.props(styles.smallButton)}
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
  onOpenBatch,
  onChooseImages,
  onPause,
  onCancel,
  onDraggingChange,
  onBrowserFiles,
  onRememberDimensions,
  onRemoveImage,
  onMoveImage,
  onReveal,
  onRetry,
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
  onOpenBatch: () => void;
  onChooseImages: () => void;
  onPause: () => void;
  onCancel: () => void;
  onDraggingChange: (dragging: boolean) => void;
  onBrowserFiles: (files: FileList | null) => void;
  onRememberDimensions: (path: string, width: number, height: number) => void;
  onRemoveImage: (path: string) => void;
  onMoveImage: (path: string, direction: "up" | "down") => void;
  onReveal: (path: string) => void;
  onRetry: (itemId: string) => void;
  portalContainer: RefObject<HTMLDivElement | null>;
}) {
  const [comparison, setComparison] = useState<BatchComparisonSelection | null>(null);

  return (
    <div {...stylex.props(styles.queuePane)}>
      <header {...stylex.props(styles.sectionHeader)}>
        <div>
          <p {...stylex.props(styles.eyebrow)}>Fichiers locaux</p>
          <h2 {...stylex.props(styles.sectionTitle)}>
            {result
              ? summary
              : images.length
                ? `${images.length} image(s) dans la file d’attente`
                : "Nouvelle file"}
          </h2>
        </div>
        <div {...stylex.props(styles.headerActions)}>
          <Button {...stylex.props(styles.secondaryButton)} onClick={onOpenBatch} disabled={busy}>
            <ListRestart aria-hidden="true" size={16} />
            Reprendre une file
          </Button>
          {!result ? (
            <Button
              {...stylex.props(styles.secondaryButton)}
              onClick={onChooseImages}
              disabled={busy}
            >
              <ImagePlus aria-hidden="true" size={16} />
              Ajouter
            </Button>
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
            <span {...stylex.props(styles.progressValue)}>
              {percent === null ? "…" : `${percent} %`}
            </span>
          </div>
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
            Préparation des images ou ouverture de la file enregistrée.
          </span>
        </output>
      ) : null}

      {!result && images.length === 0 ? (
        <button
          {...stylex.props(styles.dropZone, dragging && styles.dropActive)}
          type="button"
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
          <strong>{dragging ? "Relâche les images ici" : "Dépose plusieurs images"}</strong>
          <span>Une seule session de moteur, des résultats enregistrés image par image.</span>
          <span {...stylex.props(styles.dropAction)}>Choisir des images</span>
        </button>
      ) : null}

      {!result && images.length ? (
        <ul {...stylex.props(styles.draftList)}>
          {images.map((image, index) => (
            <li key={image.path} {...stylex.props(styles.draftRow)}>
              <QueueThumbnail
                path={image.path}
                tauri={tauri}
                onDimensions={(width, height) => onRememberDimensions(image.path, width, height)}
              />
              <span {...stylex.props(styles.itemMain)}>
                <strong {...stylex.props(styles.itemName)}>{image.fileName}</strong>
                <span {...stylex.props(styles.itemMeta)}>
                  {image.width && image.height
                    ? `${image.width} × ${image.height} → ${image.width * scale} × ${image.height * scale} · `
                    : ""}
                  {image.extension.toUpperCase()} · {formatBytes(image.sizeBytes)}
                </span>
              </span>
              <span {...stylex.props(styles.draftActions)}>
                <Button
                  {...stylex.props(styles.iconButton)}
                  aria-label={`Monter ${image.fileName}`}
                  title="Monter"
                  onClick={() => onMoveImage(image.path, "up")}
                  disabled={busy || index === 0}
                >
                  <ArrowUp aria-hidden="true" size={14} />
                </Button>
                <Button
                  {...stylex.props(styles.iconButton)}
                  aria-label={`Descendre ${image.fileName}`}
                  title="Descendre"
                  onClick={() => onMoveImage(image.path, "down")}
                  disabled={busy || index === images.length - 1}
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
          ))}
        </ul>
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
        scale={result?.scale ?? scale}
        portalContainer={portalContainer}
        onClose={() => setComparison(null)}
      />
    </div>
  );
}
