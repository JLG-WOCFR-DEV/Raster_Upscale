import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import { join } from "@tauri-apps/api/path";
import { useEffect, useRef, useState } from "react";
import { ActivitySpinner } from "../ActivitySpinner";
import { formatDate, statusLabel } from "../format";
import { styles } from "../styles";
import { inspectDeliverySet } from "../upscale/deliveryIo";
import { deliveryError, type DeliveryReceipt } from "../upscale/deliverySets";
import { deliverySetStyles } from "../upscale/deliverySetStyles";
import { DeliverySetSummary } from "../upscale/DeliverySetSummary";
import { verifyLibraryDelivery } from "./libraryDeliveries";
import type { EvidenceSummary } from "./types";

type Inspection =
  | { status: "idle" | "loading" }
  | { status: "failed"; message: string }
  | { status: "ready"; receipt: DeliveryReceipt; checkedAt: string };

export function LibraryDeliveryInspector({
  rootPath,
  summary,
  canInspect,
}: {
  rootPath: string | null;
  summary: EvidenceSummary;
  canInspect: boolean;
}) {
  const [state, setState] = useState<Inspection>({ status: "idle" });
  const [openError, setOpenError] = useState<string | null>(null);
  const alive = useRef(true);
  const pending = useRef(false);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);
  const verify = async () => {
    if (!rootPath || !canInspect || pending.current) return;
    pending.current = true;
    setOpenError(null);
    setState({ status: "loading" });
    try {
      const receipt = await verifyLibraryDelivery(summary, async (relativePath) =>
        inspectDeliverySet(await join(rootPath, ...relativePath.split("/"))),
      );
      if (alive.current)
        setState({ status: "ready", receipt, checkedAt: new Date().toISOString() });
    } catch (error) {
      if (alive.current) setState({ status: "failed", message: deliveryError(error) });
    } finally {
      pending.current = false;
    }
  };
  const busy = state.status === "loading";
  return (
    <section {...stylex.props(styles.inspectorSection)} aria-label="Livraison enregistrée">
      <h3 {...stylex.props(styles.sectionTitle)}>Livraison depuis le master</h3>
      <p {...stylex.props(deliverySetStyles.hint)}>
        {summary.delivery?.sourceName} · {summary.itemCount} livrables · état enregistré :{" "}
        {statusLabel(summary.status)}. Aucun nouveau calcul IA.
      </p>
      <p {...stylex.props(deliverySetStyles.hint)}>
        La lecture du journal ne vérifie pas les fichiers. Revérifie les empreintes avant de les
        ouvrir.
      </p>
      <Button
        {...stylex.props(styles.primaryButton, deliverySetStyles.secondary)}
        disabled={busy || !canInspect || !rootPath}
        onClick={() => void verify()}
        aria-busy={busy}
      >
        {busy ? <ActivitySpinner size={16} /> : null}
        {busy ? "Vérification…" : "Revérifier les livrables"}
      </Button>
      {!canInspect ? (
        <p {...stylex.props(deliverySetStyles.hint)}>
          Ouvre l’app macOS pour vérifier les fichiers locaux.
        </p>
      ) : null}
      {busy ? (
        <output {...stylex.props(deliverySetStyles.hint, styles.inspectionFeedback)}>
          Relecture des fichiers et de leurs preuves…
        </output>
      ) : null}
      {state.status === "failed" ? (
        <p role="alert" {...stylex.props(deliverySetStyles.error)}>
          {state.message}
        </p>
      ) : null}
      {openError ? (
        <p role="alert" {...stylex.props(deliverySetStyles.error)}>
          {openError}
        </p>
      ) : null}
      {state.status === "ready" ? (
        <>
          <output {...stylex.props(deliverySetStyles.hint, styles.inspectionFeedback)}>
            Journal relu le {formatDate(state.checkedAt)}. Les fichiers peuvent changer après cette
            vérification.
          </output>
          <DeliverySetSummary
            plan={state.receipt.record.plan}
            receipt={state.receipt}
            onError={setOpenError}
          />
        </>
      ) : null}
    </section>
  );
}
