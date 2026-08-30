import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import { GalleryHorizontal, X } from "lucide-react";

import { ActivitySpinner } from "../ActivitySpinner";
import { upscaleStyles as styles } from "./upscaleStyles";
import type { StoredVariantComparison } from "./variantPersistence";

export function StoredComparisonNotice({
  comparison,
  error,
  onForget,
  onRestore,
  restoring,
}: {
  comparison: StoredVariantComparison;
  error: string | null;
  onForget: () => void;
  onRestore: () => void;
  restoring: boolean;
}) {
  const count = comparison.runDirectories.length;
  return (
    <section
      {...stylex.props(styles.storedComparison)}
      aria-labelledby="stored-comparison-title"
      aria-busy={restoring}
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
        disabled={restoring}
        onClick={onRestore}
      >
        {restoring ? (
          <ActivitySpinner size={14} />
        ) : (
          <GalleryHorizontal aria-hidden="true" size={15} />
        )}
        {restoring
          ? "Vérification des preuves…"
          : count === 1
            ? "Restaurer la version"
            : "Rouvrir la comparaison"}
      </Button>
      <Button
        {...stylex.props(styles.storedComparisonForget)}
        aria-label="Oublier le raccourci vers les versions précédentes"
        disabled={restoring}
        onClick={onForget}
      >
        <X aria-hidden="true" size={17} />
      </Button>
    </section>
  );
}
