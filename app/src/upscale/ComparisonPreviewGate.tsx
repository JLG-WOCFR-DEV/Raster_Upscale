import * as stylex from "@stylexjs/stylex";
import { AlertTriangle, ImageDown, RefreshCw } from "lucide-react";

import { ActivitySpinner } from "../ActivitySpinner";
import { variantComparisonStyles as styles } from "./variantComparisonStyles";

function gridStyle(count: number) {
  if (count === 2) return styles.twoPaneGrid;
  if (count === 3) return styles.threePaneGrid;
  return styles.fourPaneGrid;
}

export function ComparisonPreviewPending({
  count,
  showActivity,
}: {
  count: number;
  showActivity: boolean;
}) {
  return (
    <section {...stylex.props(styles.previewState)} aria-busy="true" aria-live="polite">
      <output {...stylex.props(styles.previewStateStatus)}>
        {showActivity ? <ActivitySpinner size={16} /> : null}
        <span>Préparation des aperçus locaux…</span>
      </output>
      <div {...stylex.props(styles.grid, gridStyle(count))} aria-hidden="true">
        {Array.from({ length: count }, (_, index) => (
          <div
            key={index}
            {...stylex.props(
              styles.previewSkeletonPane,
              showActivity && styles.previewSkeletonPulse,
            )}
          >
            <div {...stylex.props(styles.previewSkeletonCaption)}>
              <span {...stylex.props(styles.previewSkeletonLineStrong)} />
              <span {...stylex.props(styles.previewSkeletonLine)} />
            </div>
            <div {...stylex.props(styles.previewSkeletonImage)} />
          </div>
        ))}
      </div>
    </section>
  );
}

export function ComparisonPreviewFailure({
  message,
  onRetry,
}: {
  message: string;
  onRetry: () => void;
}) {
  return (
    <section {...stylex.props(styles.previewFailure)} role="alert">
      <span {...stylex.props(styles.previewFailureIcon)} aria-hidden="true">
        <AlertTriangle size={20} />
      </span>
      <div {...stylex.props(styles.previewFailureCopy)}>
        <h3 {...stylex.props(styles.previewFailureTitle)}>Aperçus locaux indisponibles</h3>
        <p {...stylex.props(styles.previewFailureMessage)}>{message}</p>
      </div>
      <button {...stylex.props(styles.previewRetryButton)} type="button" onClick={onRetry}>
        <RefreshCw aria-hidden="true" size={15} />
        Réessayer les aperçus
      </button>
    </section>
  );
}

export function ComparisonPreviewNotice({ text }: { text: string }) {
  return (
    <output
      {...stylex.props(styles.previewNotice)}
      aria-label="État des aperçus comparatifs"
      data-comparison-preview-notice="true"
    >
      <ImageDown aria-hidden="true" size={14} />
      <span>{text}</span>
    </output>
  );
}
