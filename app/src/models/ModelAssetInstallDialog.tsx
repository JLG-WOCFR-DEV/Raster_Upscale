import { Button } from "@base-ui/react/button";
import { Dialog } from "@base-ui/react/dialog";
import * as stylex from "@stylexjs/stylex";
import { AlertTriangle, CheckCircle2, FileCheck2, FolderOpen, X } from "lucide-react";
import { useRef, useState } from "react";

import { ActivitySpinner } from "../ActivitySpinner";
import { formatBytes } from "../upscale/format";
import { modelStyles as styles } from "./modelStyles";
import type { ModelAssetSummary, ModelCatalogItem } from "./types";
import type { ModelAssetInstallRequest, ModelAssetInstallState } from "./useModelAssetInstall";

export interface ModelAssetInstallTarget {
  model: ModelCatalogItem;
  asset: ModelAssetSummary;
  trigger: HTMLButtonElement;
}

export function ModelAssetInstallDialog({
  state,
  target,
  onClose,
  onInstall,
}: {
  state: ModelAssetInstallState;
  target: ModelAssetInstallTarget;
  onClose: () => void;
  onInstall: (request: ModelAssetInstallRequest) => void;
}) {
  const checkbox = useRef<HTMLInputElement>(null);
  const [accepted, setAccepted] = useState(false);
  const { asset, model } = target;
  const replacing = asset.state === "corrupt";
  const requestMatches =
    state.status !== "idle" &&
    state.status !== "succeeded" &&
    state.request.modelId === model.id &&
    state.request.assetId === asset.id;
  const busy = state.status === "working" && requestMatches;
  const cancelled = state.status === "cancelled" && requestMatches;
  const failure = state.status === "failed" && requestMatches ? state.message : null;
  const success =
    state.status === "succeeded" &&
    state.result.modelId === model.id &&
    state.result.assetId === asset.id
      ? state.result
      : null;
  const installRequest = {
    modelId: model.id,
    assetId: asset.id,
    acceptedLicense: asset.license,
    replaceExisting: replacing,
  };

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
            initialFocus={checkbox}
          >
            <header {...stylex.props(styles.installHeader)}>
              <span {...stylex.props(styles.installGlyph)} aria-hidden="true">
                <FileCheck2 size={19} />
              </span>
              <div>
                <Dialog.Title {...stylex.props(styles.installTitle)}>
                  {replacing ? "Réparer" : "Installer"} {asset.filename ?? asset.id}
                </Dialog.Title>
                <Dialog.Description {...stylex.props(styles.installDescription)}>
                  {replacing
                    ? "Remplacement atomique depuis un fichier présent sur ce Mac"
                    : "Depuis un fichier déjà présent sur ce Mac · aucun téléchargement réseau"}
                </Dialog.Description>
              </div>
              <Dialog.Close
                {...stylex.props(styles.installClose)}
                aria-label="Fermer l’installation locale"
                disabled={busy}
              >
                <X aria-hidden="true" size={17} />
              </Dialog.Close>
            </header>

            <dl {...stylex.props(styles.installFacts)}>
              <div {...stylex.props(styles.installFact)}>
                <dt {...stylex.props(styles.installTerm)}>Modèle</dt>
                <dd {...stylex.props(styles.installValue)}>{model.displayName}</dd>
              </div>
              <div {...stylex.props(styles.installFact)}>
                <dt {...stylex.props(styles.installTerm)}>Taille attendue</dt>
                <dd {...stylex.props(styles.installValue)}>
                  {asset.sizeBytes === null ? "Non déclarée" : formatBytes(asset.sizeBytes)}
                </dd>
              </div>
              <div {...stylex.props(styles.installFact, styles.installFactWide)}>
                <dt {...stylex.props(styles.installTerm)}>SHA-256 attendu</dt>
                <dd {...stylex.props(styles.installValue)}>{asset.sha256 ?? "Non verrouillé"}</dd>
              </div>
            </dl>

            <label {...stylex.props(styles.licenseAcceptance)}>
              <input
                ref={checkbox}
                {...stylex.props(styles.licenseCheckbox)}
                checked={accepted}
                disabled={busy || Boolean(success)}
                onChange={(event) => setAccepted(event.currentTarget.checked)}
                type="checkbox"
              />
              <span>
                J’accepte explicitement la licence <strong>{asset.license}</strong> pour cet asset.
                {asset.licenseUrl ? (
                  <a
                    {...stylex.props(styles.licenseLink)}
                    href={asset.licenseUrl}
                    rel="noreferrer"
                    target="_blank"
                  >
                    Lire la licence
                  </a>
                ) : null}
              </span>
            </label>

            {busy ? (
              <output {...stylex.props(styles.installState, styles.installStateWorking)}>
                {state.showActivity ? (
                  <ActivitySpinner size={17} />
                ) : (
                  <FolderOpen aria-hidden="true" size={17} />
                )}
                <span>
                  {state.phase === "choosing"
                    ? "Choisissez le fichier dans le dialogue macOS. Annuler ce dialogue ne modifie rien."
                    : "Copie locale et contrôle de la taille, du format et du SHA-256…"}
                </span>
              </output>
            ) : null}
            {cancelled ? (
              <p {...stylex.props(styles.installState)}>
                <FolderOpen aria-hidden="true" size={17} />
                <span>Aucun fichier choisi. Rien n’a été modifié.</span>
              </p>
            ) : null}
            {failure ? (
              <p {...stylex.props(styles.installState, styles.installStateFailure)} role="alert">
                <AlertTriangle aria-hidden="true" size={17} />
                <span>{failure} Le cache précédent reste intact.</span>
              </p>
            ) : null}
            {success ? (
              <p {...stylex.props(styles.installState, styles.installStateSuccess)}>
                <CheckCircle2 aria-hidden="true" size={17} />
                <span>
                  Asset {replacing ? "remplacé" : "installé"} et SHA-256 vérifié. Le catalogue local
                  a été actualisé.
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
                    {...stylex.props(styles.installSecondary)}
                    disabled={busy}
                    onClick={onClose}
                  >
                    Annuler
                  </Button>
                  <Button
                    {...stylex.props(styles.installPrimary)}
                    disabled={!accepted || busy}
                    onClick={() => onInstall(installRequest)}
                  >
                    {busy && state.showActivity ? (
                      <ActivitySpinner size={15} />
                    ) : (
                      <FolderOpen aria-hidden="true" size={16} />
                    )}
                    {failure || cancelled ? "Choisir un autre fichier…" : "Choisir le fichier…"}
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
