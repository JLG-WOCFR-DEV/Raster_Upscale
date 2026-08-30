import { Button } from "@base-ui/react/button";
import { Dialog } from "@base-ui/react/dialog";
import * as stylex from "@stylexjs/stylex";
import { AlertTriangle, CheckCircle2, Download, FileCheck2, FolderOpen, X } from "lucide-react";
import { useRef, useState } from "react";

import { ActivitySpinner } from "../ActivitySpinner";
import { formatBytes, formatProgressDuration, progressPercentage } from "../upscale/format";
import { modelStyles as styles } from "./modelStyles";
import type { ModelAssetSummary, ModelCatalogItem } from "./types";
import type { ModelAssetDownloadRequest, ModelAssetDownloadState } from "./useModelAssetDownload";
import type { ModelAssetInstallRequest, ModelAssetInstallState } from "./useModelAssetInstall";

export interface ModelAssetInstallTarget {
  model: ModelCatalogItem;
  asset: ModelAssetSummary;
  trigger: HTMLButtonElement;
}

function matchesRequest(
  request: { modelId: string; assetId: string },
  modelId: string,
  assetId: string,
) {
  return request.modelId === modelId && request.assetId === assetId;
}

export function ModelAssetInstallDialog({
  downloadState,
  installState,
  target,
  onCancelDownload,
  onClose,
  onDownload,
  onInstall,
}: {
  downloadState: ModelAssetDownloadState;
  installState: ModelAssetInstallState;
  target: ModelAssetInstallTarget;
  onCancelDownload: () => void;
  onClose: () => void;
  onDownload: (request: ModelAssetDownloadRequest) => void;
  onInstall: (request: ModelAssetInstallRequest) => void;
}) {
  const checkbox = useRef<HTMLInputElement>(null);
  const [accepted, setAccepted] = useState(false);
  const { asset, model } = target;
  const replacing = asset.state === "corrupt";
  const request = {
    modelId: model.id,
    assetId: asset.id,
    acceptedLicense: asset.license,
    replaceExisting: replacing,
  };
  const installMatches =
    installState.status !== "idle" &&
    installState.status !== "succeeded" &&
    matchesRequest(installState.request, model.id, asset.id);
  const downloadMatches =
    downloadState.status !== "idle" &&
    downloadState.status !== "succeeded" &&
    matchesRequest(downloadState.request, model.id, asset.id);
  const installBusy = installState.status === "working" && installMatches;
  const downloadBusy = downloadState.status === "downloading" && downloadMatches;
  const busy = installBusy || downloadBusy;
  const manuallyCancelled = installState.status === "cancelled" && installMatches;
  const interrupted = downloadState.status === "interrupted" && downloadMatches;
  const failure =
    installState.status === "failed" && installMatches
      ? installState.message
      : downloadState.status === "failed" && downloadMatches
        ? downloadState.message
        : null;
  const success =
    installState.status === "succeeded" &&
    installState.result.modelId === model.id &&
    installState.result.assetId === asset.id
      ? installState.result
      : downloadState.status === "succeeded" &&
          downloadState.result.modelId === model.id &&
          downloadState.result.assetId === asset.id
        ? downloadState.result
        : null;
  const downloadable =
    model.id === "mflux-seedvr2-3b" &&
    ["seedvr2-transformer", "seedvr2-vae"].includes(asset.id) &&
    asset.source.startsWith("https://") &&
    asset.revision !== null &&
    asset.filename !== null &&
    asset.sha256 !== null &&
    asset.sizeBytes !== null &&
    asset.license === "Apache-2.0" &&
    asset.licenseStatus === "resolved" &&
    model.readiness.storage.fitsAvailableSpace !== false;
  const progress = downloadBusy ? downloadState.progress : null;
  const progressTotal = progress?.total ?? asset.sizeBytes;
  const progressCurrent = progress?.current ?? 0;
  const percentage = progressPercentage(progressCurrent, progressTotal);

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
                  Téléchargement explicite ou fichier déjà présent sur ce Mac · vérification avant
                  installation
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

            {downloadBusy ? (
              <output
                {...stylex.props(styles.installState, styles.installStateWorking)}
                aria-live="polite"
              >
                <ActivitySpinner size={17} />
                <span {...stylex.props(styles.downloadProgress)}>
                  <strong>
                    {downloadState.cancelRequested
                      ? "Interruption en cours…"
                      : percentage === null
                        ? "Téléchargement en cours…"
                        : `Téléchargement · ${percentage} %`}
                  </strong>
                  <progress
                    {...stylex.props(styles.downloadProgressBar)}
                    aria-label="Progression du téléchargement du modèle"
                    max={progressTotal ?? undefined}
                    value={progressTotal === null ? undefined : progressCurrent}
                  />
                  <span {...stylex.props(styles.downloadProgressMeta)}>
                    {formatBytes(progressCurrent)}
                    {progressTotal === null ? " reçus" : ` sur ${formatBytes(progressTotal)}`}
                    {progress?.etaIsEstimate && progress.etaSeconds !== null
                      ? ` · encore ≈ ${formatProgressDuration(progress.etaSeconds)}`
                      : ""}
                  </span>
                  {downloadState.cancelError ? (
                    <span {...stylex.props(styles.downloadCancelError)}>
                      {downloadState.cancelError}
                    </span>
                  ) : null}
                </span>
              </output>
            ) : null}
            {installBusy ? (
              <output {...stylex.props(styles.installState, styles.installStateWorking)}>
                {installState.showActivity ? (
                  <ActivitySpinner size={17} />
                ) : (
                  <FolderOpen aria-hidden="true" size={17} />
                )}
                <span>
                  {installState.phase === "choosing"
                    ? "Choisissez le fichier dans le dialogue macOS. Annuler ce dialogue ne modifie rien."
                    : "Copie locale et contrôle de la taille, du format et du SHA-256…"}
                </span>
              </output>
            ) : null}
            {manuallyCancelled ? (
              <p {...stylex.props(styles.installState)}>
                <FolderOpen aria-hidden="true" size={17} />
                <span>Aucun fichier choisi. Rien n’a été modifié.</span>
              </p>
            ) : null}
            {interrupted ? (
              <p {...stylex.props(styles.installState)}>
                <Download aria-hidden="true" size={17} />
                <span>
                  Téléchargement interrompu. La partie valide est conservée et sera reprise au
                  prochain essai.
                </span>
              </p>
            ) : null}
            {failure ? (
              <p {...stylex.props(styles.installState, styles.installStateFailure)} role="alert">
                <AlertTriangle aria-hidden="true" size={17} />
                <span>
                  {failure} Une partie valide peut être conservée pour reprendre sans repartir de
                  zéro.
                </span>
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
              ) : downloadBusy ? (
                <Button
                  {...stylex.props(styles.installSecondary)}
                  disabled={downloadState.cancelRequested}
                  onClick={onCancelDownload}
                >
                  {downloadState.cancelRequested ? "Interruption…" : "Interrompre"}
                </Button>
              ) : (
                <>
                  <Button
                    {...stylex.props(styles.installSecondary)}
                    disabled={installBusy}
                    onClick={onClose}
                  >
                    Annuler
                  </Button>
                  <Button
                    {...stylex.props(styles.installSecondary)}
                    disabled={!accepted || busy}
                    onClick={() => onInstall(request)}
                  >
                    <FolderOpen aria-hidden="true" size={16} />
                    Choisir un fichier…
                  </Button>
                  {downloadable ? (
                    <Button
                      {...stylex.props(styles.installPrimary)}
                      disabled={!accepted || busy}
                      onClick={() => onDownload(request)}
                    >
                      <Download aria-hidden="true" size={16} />
                      {interrupted || failure
                        ? "Reprendre le téléchargement"
                        : "Télécharger et vérifier"}
                    </Button>
                  ) : null}
                </>
              )}
            </footer>
          </Dialog.Popup>
        </Dialog.Viewport>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
