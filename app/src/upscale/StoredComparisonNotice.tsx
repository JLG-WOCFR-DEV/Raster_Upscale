import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import { FolderSearch, GalleryHorizontal, X } from "lucide-react";

import { ActivitySpinner } from "../ActivitySpinner";
import { upscaleStyles as styles } from "./upscaleStyles";
import type { StoredVariantComparison } from "./variantPersistence";

export function StoredComparisonNotice({
  comparison,
  error,
  onForget,
  onRelocalize,
  onRestore,
  relocalizing,
  restoring,
}: {
  comparison: StoredVariantComparison;
  error: string | null;
  onForget: () => void;
  onRelocalize: () => void;
  onRestore: () => void;
  relocalizing: boolean;
  restoring: boolean;
}) {
  const count = comparison.runDirectories.length;
  const busy = restoring || relocalizing;
  return (
    <section
      {...stylex.props(
        styles.storedComparison,
        Boolean(error) && styles.storedComparisonRecoverable,
      )}
      aria-labelledby="stored-comparison-title"
      aria-busy={busy}
    >
      <span {...stylex.props(styles.storedComparisonGlyph)} aria-hidden="true">
        <GalleryHorizontal size={18} />
      </span>
      <div {...stylex.props(styles.storedComparisonCopy)}>
        <h2 id="stored-comparison-title" {...stylex.props(styles.storedComparisonTitle)}>
          {count === 1 ? "Une version précédente" : `${count} versions précédentes`}
        </h2>
        <p {...stylex.props(styles.storedComparisonMeta)}>
          {comparison.sourceFileName} · raccourci local vers les preuves enregistrées
        </p>
        {error ? (
          <p {...stylex.props(styles.storedComparisonError)} role="alert">
            {error}
          </p>
        ) : null}
      </div>
      <Button
        {...stylex.props(styles.storedComparisonAction)}
        disabled={busy}
        onClick={error ? onRelocalize : onRestore}
      >
        {busy ? (
          <ActivitySpinner size={14} />
        ) : error ? (
          <FolderSearch aria-hidden="true" size={15} />
        ) : (
          <GalleryHorizontal aria-hidden="true" size={15} />
        )}
        {relocalizing
          ? "Relocalisation…"
          : restoring
            ? "Vérification des preuves…"
            : error
              ? "Relocaliser les preuves…"
              : count === 1
                ? "Restaurer la version"
                : "Rouvrir la comparaison"}
      </Button>
      <Button
        {...stylex.props(
          styles.storedComparisonForget,
          Boolean(error) && styles.storedComparisonForgetLabel,
        )}
        aria-label="Oublier le raccourci vers les versions précédentes"
        disabled={busy}
        onClick={onForget}
      >
        <X aria-hidden="true" size={17} />
        {error ? <span>Oublier</span> : null}
      </Button>
    </section>
  );
}
