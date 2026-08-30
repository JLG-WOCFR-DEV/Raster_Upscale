import { Button } from "@base-ui/react/button";
import { Dialog } from "@base-ui/react/dialog";
import * as stylex from "@stylexjs/stylex";
import { AlertTriangle, CheckCircle2, Trash2, X } from "lucide-react";
import { useRef } from "react";

import { ActivitySpinner } from "../ActivitySpinner";
import { formatBytes } from "../upscale/format";
import { modelStyles as styles } from "./modelStyles";
import type { ModelCatalogItem } from "./types";
import type { ModelRemovalState } from "./useModelRemoval";

export interface ModelRemovalTarget {
  model: ModelCatalogItem;
  trigger: HTMLButtonElement;
}

export function ModelRemovalDialog({
  state,
  target,
  onClose,
  onRemove,
}: {
  state: ModelRemovalState;
  target: ModelRemovalTarget;
  onClose: () => void;
  onRemove: (modelId: string) => void;
}) {
  const cancelButton = useRef<HTMLButtonElement>(null);
  const { model } = target;
  const installedAssets = model.readiness.assets.filter(
    ({ installedSizeBytes }) => installedSizeBytes !== null,
  );
  const installedBytes = installedAssets.reduce(
    (total, { installedSizeBytes }) => total + (installedSizeBytes ?? 0),
    0,
  );
  const busy = state.status === "removing" && state.modelId === model.id;
  const failure = state.status === "failed" && state.modelId === model.id ? state.message : null;
  const success = state.status === "succeeded" && state.result.modelId === model.id;

  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open && !busy) onClose();
      }}
    >
      <Dialog.Portal>
        <Dialog.Backdrop {...stylex.props(styles.installBackdrop)} />
        <Dialog.Viewport {...stylex.props(styles.installViewport)}>
          <Dialog.Popup
            {...stylex.props(styles.installDialog)}
            aria-busy={busy}
            finalFocus={() => target.trigger}
            initialFocus={cancelButton}
          >
            <header {...stylex.props(styles.installHeader)}>
              <span {...stylex.props(styles.installGlyph, styles.removalGlyph)} aria-hidden="true">
                <Trash2 size={19} />
              </span>
              <div>
                <Dialog.Title {...stylex.props(styles.installTitle)}>
                  Retirer les assets de {model.displayName} ?
                </Dialog.Title>
                <Dialog.Description {...stylex.props(styles.installDescription)}>
                  Suppression définitive du cache de ce Mac
                </Dialog.Description>
              </div>
              <Dialog.Close
                {...stylex.props(styles.installClose)}
                aria-label="Fermer la confirmation de suppression"
                disabled={busy}
              >
                <X aria-hidden="true" size={17} />
              </Dialog.Close>
            </header>

            <p {...stylex.props(styles.removalWarning)}>
              <AlertTriangle aria-hidden="true" size={17} />
              <span>
                Les poids et leurs reçus seront supprimés. Les images sources, résultats et preuves
                ne seront pas touchés. Cette action n’est pas annulable.
              </span>
            </p>

            <dl {...stylex.props(styles.installFacts)}>
              <div {...stylex.props(styles.installFact)}>
                <dt {...stylex.props(styles.installTerm)}>Assets présents</dt>
                <dd {...stylex.props(styles.installValue)}>{installedAssets.length}</dd>
              </div>
              <div {...stylex.props(styles.installFact)}>
                <dt {...stylex.props(styles.installTerm)}>Espace mesuré</dt>
                <dd {...stylex.props(styles.installValue)}>
                  {installedBytes > 0 ? formatBytes(installedBytes) : "Non mesuré"}
                </dd>
              </div>
            </dl>

            {busy ? (
              <output {...stylex.props(styles.installState, styles.installStateWorking)}>
                {state.showActivity ? (
                  <ActivitySpinner size={17} />
                ) : (
                  <Trash2 aria-hidden="true" size={17} />
                )}
                <span>Suppression locale des assets et de leurs reçus…</span>
              </output>
            ) : null}
            {failure ? (
              <p {...stylex.props(styles.installState, styles.installStateFailure)} role="alert">
                <AlertTriangle aria-hidden="true" size={17} />
                <span>{failure} Actualisez l’inventaire avant de réessayer.</span>
              </p>
            ) : null}
            {success ? (
              <p {...stylex.props(styles.installState, styles.installStateSuccess)}>
                <CheckCircle2 aria-hidden="true" size={17} />
                <span>
                  {state.result.removed
                    ? "Assets retirés. Le catalogue local a été actualisé."
                    : "Les assets étaient déjà absents. Le catalogue local a été actualisé."}
                </span>
              </p>
            ) : null}

            <footer {...stylex.props(styles.installActions)}>
              {success ? (
                <Button {...stylex.props(styles.verifyButton)} onClick={onClose}>
                  Terminer
                </Button>
              ) : (
                <>
                  <Button
                    ref={cancelButton}
                    {...stylex.props(styles.installSecondary)}
                    disabled={busy}
                    onClick={onClose}
                  >
                    Annuler
                  </Button>
                  <Button
                    {...stylex.props(styles.removalDestructive)}
                    disabled={busy}
                    onClick={() => onRemove(model.id)}
                  >
                    {busy && state.showActivity ? (
                      <ActivitySpinner size={15} />
                    ) : (
                      <Trash2 aria-hidden="true" size={16} />
                    )}
                    {failure ? "Réessayer la suppression" : "Retirer définitivement"}
                  </Button>
                </>
              )}
            </footer>
          </Dialog.Popup>
        </Dialog.Viewport>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
