import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import { FolderOpen } from "lucide-react";
import { deliveryError, type DeliveryPlan, type DeliveryReceipt } from "./deliverySets";
import { deliverySetStyles as styles } from "./deliverySetStyles";
import { fileName } from "./format";
import { revealOutput } from "./io";
import { upscaleStyles } from "./upscaleStyles";

const labels = {
  succeeded: "Créé et vérifié",
  failed: "Échec",
  cancelled: "Annulé",
  pending: "Non créé",
};

export function DeliverySetSummary({
  plan,
  receipt,
  onError,
}: {
  plan: DeliveryPlan;
  receipt?: DeliveryReceipt;
  onError: (message: string) => void;
}) {
  const record = receipt?.record;
  return (
    <>
      <p {...stylex.props(styles.hint)}>
        Master : {plan.intent.master.width} × {plan.intent.master.height} px ·{" "}
        {plan.intent.master.mode} · {plan.intent.master.bit_depth ?? 8} bits. Les noms ci-dessous
        sont fixés dans le plan, sans écrasement d’un fichier existant
        {plan.intent.master.bit_depth === 16
          ? ". L’aperçu écran n’est pas une mesure native16."
          : "."}
      </p>
      <ol {...stylex.props(styles.list)} aria-label="Noms et dimensions confirmés">
        {plan.intent.targets.map((target) => {
          const item = record?.items.find((candidate) => candidate.id === target.id);
          return (
            <li key={target.id} {...stylex.props(styles.row)}>
              <strong {...stylex.props(styles.fileName)}>{fileName(target.destination)}</strong>
              <p {...stylex.props(styles.meta)}>
                {target.geometry.target_width} × {target.geometry.target_height} px ·{" "}
                {target.delivery_spec.format?.toUpperCase()}
                {target.delivery_spec.quality ? ` · qualité ${target.delivery_spec.quality}` : ""}
                {target.geometry.requested.ppi ? ` · ${target.geometry.requested.ppi} PPI` : ""}
              </p>
              <span {...stylex.props(styles.path)}>{target.destination}</span>
              {target.warnings?.includes("larger-than-master") ? (
                <p {...stylex.props(styles.warning)}>
                  Agrandissement par rééchantillonnage, sans nouveaux détails IA.
                </p>
              ) : null}
              {target.warnings?.includes("aspect-ratio-changed") ? (
                <p {...stylex.props(styles.warning)}>
                  Les proportions changent : l’image sera déformée.
                </p>
              ) : null}
              {item ? (
                <p {...stylex.props(styles.meta)}>
                  {receipt?.inspection_error && item.status === "succeeded"
                    ? "Déclaré créé · relecture nécessaire"
                    : labels[item.status ?? "pending"]}
                </p>
              ) : null}
              {item?.error ? (
                <p {...stylex.props(styles.error)}>{deliveryError(item.error)}</p>
              ) : null}
              {item?.status === "succeeded" && item.delivery && !receipt?.inspection_error ? (
                <Button
                  {...stylex.props(upscaleStyles.secondaryAction, styles.secondary)}
                  aria-label={`Afficher ${fileName(target.destination)} dans le Finder`}
                  onClick={() => {
                    void revealOutput(target.destination).catch((reason) =>
                      onError(deliveryError(reason)),
                    );
                  }}
                >
                  <FolderOpen size={16} aria-hidden="true" />
                  Afficher dans le Finder
                </Button>
              ) : null}
            </li>
          );
        })}
      </ol>
      {receipt ? (
        <>
          {record?.error ? (
            <p {...stylex.props(styles.error)}>{deliveryError(record.error)}</p>
          ) : null}
          {receipt.inspection_error ? (
            <p role="alert" {...stylex.props(styles.error)}>
              La relecture finale a échoué. Revérifie les livrables avant de les utiliser :{" "}
              {deliveryError(receipt.inspection_error)}
            </p>
          ) : null}
          <p {...stylex.props(styles.hint)}>
            {receipt.inspection_error
              ? "Journal local à revérifier :"
              : "Journal local vérifié à la lecture :"}
          </p>
          <span {...stylex.props(styles.path)}>{receipt.record_path}</span>
        </>
      ) : (
        <p {...stylex.props(styles.hint)}>
          Si la source ou un nom change entre-temps, une nouvelle vérification sera nécessaire.
        </p>
      )}
    </>
  );
}
