import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import { AlertTriangle, CheckCircle2, Fingerprint, Info } from "lucide-react";

import { ActivitySpinner } from "../ActivitySpinner";
import { formatBytes } from "../upscale/format";
import { verifiableAssets, verificationStateLabel } from "./catalog";
import { modelStyles as styles } from "./modelStyles";
import type { ModelCatalogItem, ModelVerificationAssetStatus } from "./types";
import type { ModelVerificationState } from "./useModelVerification";

function VerificationStatuses({ statuses }: { statuses: ModelVerificationAssetStatus[] }) {
  return (
    <ul {...stylex.props(styles.verificationList)}>
      {statuses.map((status) => (
        <li
          {...stylex.props(styles.verificationStatus)}
          key={`${status.assetId ?? "checkpoint"}:${status.expectedSha256 ?? "unmanaged"}`}
        >
          <div {...stylex.props(styles.verificationStatusHeader)}>
            <strong>{status.assetId ?? status.modelId}</strong>
            <span>{verificationStateLabel(status.state)}</span>
          </div>
          {status.expectedSizeBytes !== null ? (
            <span {...stylex.props(styles.verificationMeta)}>
              Attendu {formatBytes(status.expectedSizeBytes)}
              {status.actualSizeBytes === null
                ? ""
                : ` · lu ${formatBytes(status.actualSizeBytes)}`}
            </span>
          ) : null}
          {status.actualSha256 ? (
            <span {...stylex.props(styles.verificationHash)}>SHA-256 lu {status.actualSha256}</span>
          ) : null}
          {status.reason ? <span {...stylex.props(styles.reason)}>{status.reason}</span> : null}
        </li>
      ))}
    </ul>
  );
}

export function ModelVerificationControl({
  catalogBusy,
  model,
  state,
  onVerify,
}: {
  catalogBusy: boolean;
  model: ModelCatalogItem;
  state: ModelVerificationState;
  onVerify: (modelId: string) => void;
}) {
  const assetCount = verifiableAssets(model);
  const verifying = state.status === "verifying";
  const verifyingThisModel = verifying && state.modelId === model.id;
  const result =
    state.status === "succeeded" && state.result.modelId === model.id ? state.result : null;
  const failure = state.status === "failed" && state.modelId === model.id ? state.message : null;
  const unavailableReason =
    assetCount === 0
      ? "Ce manifeste ne déclare aucun asset local verrouillé par SHA-256."
      : verifying && !verifyingThisModel
        ? "Une autre vérification locale est en cours."
        : catalogBusy
          ? "Actualisation de l’inventaire local en cours."
          : null;

  return (
    <section
      {...stylex.props(styles.verificationCard)}
      aria-label="Vérification d’intégrité locale"
    >
      <div {...stylex.props(styles.verificationHeader)}>
        <div>
          <h3 {...stylex.props(styles.sectionTitle)}>Intégrité locale</h3>
          <p {...stylex.props(styles.verificationCopy)}>
            Relit les octets et actualise uniquement le reçu local. Aucun poids n’est modifié.
          </p>
        </div>
        <Button
          {...stylex.props(styles.verifyButton)}
          aria-busy={verifyingThisModel}
          disabled={Boolean(unavailableReason) || verifyingThisModel}
          onClick={() => onVerify(model.id)}
          title={unavailableReason ?? "Calculer et comparer les empreintes SHA-256 locales"}
        >
          {verifyingThisModel && state.showActivity ? (
            <ActivitySpinner size={15} />
          ) : (
            <Fingerprint aria-hidden="true" size={16} />
          )}
          {verifyingThisModel ? "Vérification…" : "Vérifier les assets"}
        </Button>
      </div>

      {assetCount === 0 ? (
        <p {...stylex.props(styles.verificationResult, styles.verificationNeutral)}>
          <Info aria-hidden="true" size={16} />
          <span>{unavailableReason}</span>
        </p>
      ) : null}
      {verifyingThisModel ? (
        <output
          {...stylex.props(styles.verificationResult, styles.verificationNeutral)}
          aria-busy="true"
        >
          {state.showActivity ? <ActivitySpinner size={15} /> : <Fingerprint size={16} />}
          <span>
            Calcul des empreintes locales. Les gros poids peuvent demander plusieurs minutes.
          </span>
        </output>
      ) : null}
      {failure ? (
        <p {...stylex.props(styles.verificationResult, styles.verificationFailure)} role="alert">
          <AlertTriangle aria-hidden="true" size={16} />
          <span>{failure} Vous pouvez réessayer sans télécharger de fichier.</span>
        </p>
      ) : null}
      {result ? (
        <div aria-live="polite">
          <p
            {...stylex.props(
              styles.verificationResult,
              result.valid ? styles.verificationSuccess : styles.verificationWarning,
            )}
          >
            {result.valid ? (
              <CheckCircle2 aria-hidden="true" size={16} />
            ) : (
              <AlertTriangle aria-hidden="true" size={16} />
            )}
            <span>
              {result.valid
                ? `${result.statuses.length} asset(s) conforme(s). Le reçu d’intégrité local est actualisé.`
                : "Vérification terminée sans modifier les poids. Les assets signalés restent inutilisables."}
            </span>
          </p>
          <VerificationStatuses statuses={result.statuses} />
        </div>
      ) : null}
    </section>
  );
}
