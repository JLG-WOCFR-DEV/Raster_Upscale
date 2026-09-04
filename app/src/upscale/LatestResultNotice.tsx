import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import { AlertTriangle, CheckCircle2, History, RefreshCw, X } from "lucide-react";

import { ActivitySpinner } from "../ActivitySpinner";
import { fileName } from "./format";
import { upscaleStyles as styles } from "./upscaleStyles";
import type { LatestResultDiscoveryState } from "./useLatestResultDiscovery";

export function LatestResultNotice({
  onForget,
  onOpen,
  onRetry,
  state,
}: {
  onForget: () => void;
  onOpen: () => void;
  onRetry: () => void;
  state: LatestResultDiscoveryState;
}) {
  if (state.status === "idle" || state.status === "empty") return null;
  if (state.status === "discovering" && !state.showActivity) return null;
  if (state.status === "forgetting" && !state.showActivity) return null;

  const busy = state.status === "discovering" || state.status === "forgetting";
  const ready = state.status === "ready";
  const failed = state.status === "failed";
  const title = ready
    ? "Dernier résultat vérifié"
    : failed
      ? "Dernier résultat indisponible"
      : state.status === "forgetting"
        ? "Oubli du raccourci local…"
        : "Recherche du dernier résultat…";
  const detail = ready
    ? `${fileName(state.inspection.result.outputPath)}${state.inspection.result.scale ? ` · ${state.inspection.result.scale}×` : ""} · ${state.inspection.result.outputWidth} × ${state.inspection.result.outputHeight} px · empreintes SHA-256 conformes`
    : failed
      ? state.message
      : state.status === "forgetting"
        ? "Le résultat et ses preuves restent intacts sur ce Mac."
        : "Lecture de l’index privé et vérification de la source, de la sortie et des preuves.";

  return (
    <section
      {...stylex.props(styles.storedComparison)}
      aria-labelledby="latest-result-title"
      aria-busy={busy}
    >
      <span {...stylex.props(styles.storedComparisonGlyph)} aria-hidden="true">
        {ready ? (
          <CheckCircle2 size={18} />
        ) : failed ? (
          <AlertTriangle size={18} />
        ) : (
          <ActivitySpinner size={18} />
        )}
      </span>
      <div {...stylex.props(styles.storedComparisonCopy)}>
        <h2 id="latest-result-title" {...stylex.props(styles.storedComparisonTitle)}>
          {title}
        </h2>
        <p
          {...stylex.props(styles.storedComparisonMeta, failed && styles.storedComparisonError)}
          role={failed ? "alert" : undefined}
        >
          {detail}
        </p>
      </div>
      <Button
        {...stylex.props(styles.storedComparisonAction)}
        disabled={busy}
        onClick={ready ? onOpen : onRetry}
      >
        {busy ? (
          <ActivitySpinner size={14} />
        ) : ready ? (
          <History aria-hidden="true" size={15} />
        ) : (
          <RefreshCw aria-hidden="true" size={15} />
        )}
        {ready
          ? "Rouvrir le résultat"
          : failed
            ? "Réessayer"
            : state.status === "forgetting"
              ? "Oubli en cours…"
              : "Vérification en cours…"}
      </Button>
      <Button
        {...stylex.props(styles.storedComparisonForget)}
        aria-label="Oublier le raccourci vers le dernier résultat"
        disabled={busy}
        onClick={onForget}
      >
        <X aria-hidden="true" size={17} />
      </Button>
    </section>
  );
}
