import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import { FolderSearch, RefreshCw, X } from "lucide-react";

import { ActivitySpinner } from "../ActivitySpinner";
import { fileName } from "./format";
import { upscaleStyles as styles } from "./upscaleStyles";
import type { BatchRestoreIssue } from "./batchRestore";

export function BatchRestoreNotice({
  busy,
  issue,
  onForget,
  onRelocate,
  onRetry,
  relocating,
}: {
  busy: boolean;
  issue: BatchRestoreIssue;
  onForget: () => void;
  onRelocate: () => void;
  onRetry: () => void;
  relocating: boolean;
}) {
  return (
    <section
      {...stylex.props(styles.storedComparison, styles.storedComparisonRecoverable)}
      aria-labelledby="batch-restore-title"
      aria-busy={busy}
    >
      <span {...stylex.props(styles.storedComparisonGlyph)} aria-hidden="true">
        <FolderSearch size={18} />
      </span>
      <div {...stylex.props(styles.storedComparisonCopy)}>
        <h2 id="batch-restore-title" {...stylex.props(styles.storedComparisonTitle)}>
          {issue.title}
        </h2>
        <p {...stylex.props(styles.storedComparisonMeta)}>
          {fileName(issue.path)} · raccourci local vers les preuves enregistrées
        </p>
        <p {...stylex.props(styles.storedComparisonError)} role="alert">
          {issue.detail}
        </p>
      </div>
      <Button {...stylex.props(styles.storedComparisonAction)} disabled={busy} onClick={onRetry}>
        {busy && !relocating ? (
          <ActivitySpinner size={14} />
        ) : (
          <RefreshCw aria-hidden="true" size={15} />
        )}
        Réessayer
      </Button>
      <Button {...stylex.props(styles.storedComparisonAction)} disabled={busy} onClick={onRelocate}>
        {relocating ? <ActivitySpinner size={14} /> : <FolderSearch aria-hidden="true" size={15} />}
        {relocating ? "Relocalisation…" : "Relocaliser…"}
      </Button>
      <Button
        {...stylex.props(styles.storedComparisonForget, styles.storedComparisonForgetLabel)}
        aria-label="Oublier le raccourci vers la dernière file"
        disabled={busy}
        onClick={onForget}
      >
        <X aria-hidden="true" size={17} />
        <span>Oublier</span>
      </Button>
    </section>
  );
}
