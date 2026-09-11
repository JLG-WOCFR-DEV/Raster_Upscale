import * as stylex from "@stylexjs/stylex";
import { ImagePlus, ImageUp } from "lucide-react";

import { ActivitySpinner } from "../ActivitySpinner";
import { upscaleStyles as styles } from "./upscaleStyles";

export function UpscaleDropSurface({
  active,
  hero,
  loading,
  onChoose,
  onBrowserDrag,
  onBrowserDrop,
  runtimeChecking,
  runtimeLabel,
}: {
  active: boolean;
  hero?: boolean;
  loading: boolean;
  onChoose: () => void;
  onBrowserDrag: (active: boolean) => void;
  onBrowserDrop: (file: File | null) => void;
  runtimeChecking?: boolean;
  runtimeLabel?: string | null;
}) {
  return (
    <button
      {...stylex.props(styles.dropZone, hero && styles.dropZoneHero, active && styles.dropActive)}
      id="upscale-drop-zone"
      type="button"
      aria-label="Déposer ou choisir une image à agrandir"
      aria-busy={loading}
      disabled={loading}
      onClick={onChoose}
      onDragEnter={(event) => {
        event.preventDefault();
        onBrowserDrag(true);
      }}
      onDragOver={(event) => event.preventDefault()}
      onDragLeave={(event) => {
        if (event.currentTarget.contains(event.relatedTarget as Node | null)) return;
        onBrowserDrag(false);
      }}
      onDrop={(event) => {
        event.preventDefault();
        onBrowserDrag(false);
        onBrowserDrop(event.dataTransfer.files.item(0));
      }}
    >
      <span {...stylex.props(styles.dropInner)}>
        <span {...stylex.props(styles.dropGlyph)} aria-hidden="true">
          {loading ? <ActivitySpinner size={30} /> : <ImageUp size={30} />}
        </span>
        <span {...stylex.props(styles.dropTitle)}>
          {active ? "Relâche l’image ici" : loading ? "Lecture de l’image…" : "Dépose une image"}
        </span>
        <span {...stylex.props(styles.dropText)}>
          2× ou 4×, dossier local. L’original n’est pas remplacé.
        </span>
        <span {...stylex.props(styles.dropAction)}>
          <ImagePlus aria-hidden="true" size={17} />
          Choisir une image
        </span>
        <span {...stylex.props(styles.dropFormats)}>PNG · JPEG · WebP · TIFF · BMP</span>
        {runtimeLabel ? (
          <span
            {...stylex.props(styles.runtimeQuiet)}
            aria-live="polite"
            aria-busy={runtimeChecking}
          >
            {runtimeChecking ? <ActivitySpinner size={10} /> : null}
            {runtimeLabel}
          </span>
        ) : null}
      </span>
    </button>
  );
}
