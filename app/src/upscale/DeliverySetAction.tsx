import { Button } from "@base-ui/react/button";
import { Dialog } from "@base-ui/react/dialog";
import * as stylex from "@stylexjs/stylex";
import { Files, FolderOpen, X } from "lucide-react";
import { type RefObject, useEffect, useRef, useState } from "react";
import { ActivitySpinner } from "../ActivitySpinner";
import { DeliverySetEditor } from "./DeliverySetEditor";
import { DeliverySetSummary } from "./DeliverySetSummary";
import {
  deliveryError,
  deliveryRequest,
  latestDeliveryPointer,
  newDeliveryTarget,
  storeDeliveryPointer,
  targetErrors,
} from "./deliverySets";
import { deliverySetStyles as styles } from "./deliverySetStyles";
import { fileName } from "./format";
import { chooseOutputDirectory } from "./io";
import { upscaleStyles } from "./upscaleStyles";
import { useDeliverySet } from "./useDeliverySet";
import type { UpscaleResult } from "./types";

export function DeliverySetAction({
  result,
  portalContainer,
  onOpenChange,
}: {
  result: UpscaleResult;
  portalContainer: RefObject<HTMLDivElement | null>;
  onOpenChange: (open: boolean) => void;
}) {
  const [open, setOpen] = useState(false);
  const [targets, setTargets] = useState(() => [
    newDeliveryTarget(result.outputBitDepth === 16 ? 16 : 8),
  ]);
  const [expanded, setExpanded] = useState(targets[0].id);
  const [directory, setDirectory] = useState(() => result.outputPath.replace(/[\\/][^\\/]+$/, ""));
  const [picking, setPicking] = useState(false);
  const [validate, setValidate] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [savedPath, setSavedPath] = useState<string | null>(null);
  const title = useRef<HTMLHeadingElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const form = useRef<HTMLFormElement>(null);
  const request = deliveryRequest(result, directory, targets);
  const delivery = useDeliverySet(request, result.runId, (receipt) => {
    setSavedPath(receipt.record_path);
    try {
      storeDeliveryPointer(localStorage, result, receipt);
    } catch (reason) {
      setNotice(
        `Les fichiers restent disponibles, mais le raccourci local n’a pas pu être enregistré : ${deliveryError(reason)}`,
      );
    }
  });
  const { state } = delivery;
  const locked = delivery.busy || picking;
  const plan =
    state.status === "planned" || state.status === "running"
      ? state.plan
      : state.status === "completed"
        ? state.receipt.record.plan
        : null;
  const phase = state.status;
  useEffect(() => {
    if (phase === "planned" || phase === "completed") title.current?.focus();
  }, [phase]);
  useEffect(() => () => onOpenChange(false), [onOpenChange]);
  const changeOpen = (next: boolean) => {
    if (!next && locked) return;
    setOpen(next);
    onOpenChange(next);
    if (next) {
      try {
        setSavedPath(latestDeliveryPointer(localStorage, result));
      } catch (reason) {
        setNotice(deliveryError(reason));
      }
    }
  };
  const verify = () => {
    setValidate(true);
    setNotice(null);
    if (!request) {
      const invalid = targets.find((target) => Object.values(targetErrors(target)).some(Boolean));
      if (invalid) setExpanded(invalid.id);
      setNotice("Vérifie les champs signalés avant de continuer.");
      requestAnimationFrame(() =>
        form.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus(),
      );
      return;
    }
    void delivery.verify();
  };
  const chooseDirectory = async () => {
    setPicking(true);
    setNotice(null);
    try {
      const selected = await chooseOutputDirectory();
      if (selected) setDirectory(selected);
    } catch (reason) {
      setNotice(deliveryError(reason));
    } finally {
      setPicking(false);
    }
  };
  const receipt = state.status === "completed" ? state.receipt : undefined;
  const successful =
    receipt?.record.items.filter((item) => item.status === "succeeded").length ?? 0;
  const status =
    state.status === "checking"
      ? "Vérification des noms, dimensions et espace disque…"
      : state.status === "inspecting"
        ? "Relecture des fichiers et de leurs preuves…"
        : state.status === "running"
          ? delivery.cancelling
            ? "Annulation demandée. Collecte du journal en cours…"
            : "Création des livrables depuis le master…"
          : receipt?.inspection_error
            ? "Export terminé · vérification finale indisponible"
            : receipt
              ? `${successful} livrable${successful > 1 ? "s" : ""} créé${successful > 1 ? "s" : ""} sur ${receipt.record.items.length}${receipt.record.status === "cancelled" ? " · export annulé" : receipt.record.status === "partial" ? " · export partiel" : receipt.record.status === "failed" ? " · export en échec" : ""}`
              : null;
  return (
    <>
      <Button
        ref={trigger}
        {...stylex.props(upscaleStyles.secondaryAction)}
        onClick={() => changeOpen(true)}
      >
        <Files size={17} aria-hidden="true" />
        Exporter plusieurs formats
      </Button>
      <Dialog.Root open={open} onOpenChange={changeOpen}>
        <Dialog.Portal container={portalContainer}>
          <Dialog.Backdrop {...stylex.props(styles.backdrop)} />
          <Dialog.Viewport {...stylex.props(styles.viewport)}>
            <Dialog.Popup
              {...stylex.props(styles.popup)}
              initialFocus={() => title.current}
              finalFocus={() => trigger.current}
            >
              <header {...stylex.props(styles.header)}>
                <div>
                  <Dialog.Title ref={title} tabIndex={-1} {...stylex.props(styles.title)}>
                    Livrables depuis le master
                  </Dialog.Title>
                  <Dialog.Description {...stylex.props(styles.description)}>
                    {fileName(result.outputPath)} · Jusqu’à 8 livrables, sans relancer l’IA. Le
                    master reste inchangé.
                  </Dialog.Description>
                </div>
                <Dialog.Close
                  {...stylex.props(upscaleStyles.secondaryAction, styles.secondary)}
                  disabled={locked}
                  aria-label="Fermer les livrables"
                >
                  <X size={18} aria-hidden="true" />
                </Dialog.Close>
              </header>
              <form
                ref={form}
                {...stylex.props(styles.content)}
                onSubmit={(event) => {
                  event.preventDefault();
                  if (!locked && state.status === "idle") verify();
                }}
              >
                {status ? (
                  <output {...stylex.props(styles.status)}>
                    {delivery.busy ? <ActivitySpinner size={18} /> : null}
                    {status}
                  </output>
                ) : null}
                {notice || (state.status === "idle" && state.error) || delivery.cancelError ? (
                  <p role="alert" {...stylex.props(styles.error)}>
                    {notice ??
                      (state.status === "idle" ? state.error : null) ??
                      delivery.cancelError}
                  </p>
                ) : null}
                {plan ? (
                  <DeliverySetSummary plan={plan} receipt={receipt} onError={setNotice} />
                ) : state.status === "idle" ? (
                  <>
                    {savedPath ? (
                      <Button
                        {...stylex.props(upscaleStyles.secondaryAction)}
                        onClick={() => {
                          setNotice(null);
                          void delivery.inspect(savedPath);
                        }}
                      >
                        Revoir les derniers livrables
                      </Button>
                    ) : null}
                    <DeliverySetEditor
                      targets={targets}
                      onChange={setTargets}
                      expanded={expanded}
                      setExpanded={setExpanded}
                      validate={validate}
                      onSubmit={verify}
                    />
                    <div {...stylex.props(styles.label)}>
                      <span>Destination</span>
                      <span {...stylex.props(styles.path)}>{directory}</span>
                      <Button
                        {...stylex.props(upscaleStyles.secondaryAction)}
                        disabled={picking}
                        onClick={() => void chooseDirectory()}
                      >
                        {picking ? (
                          <ActivitySpinner size={16} />
                        ) : (
                          <FolderOpen size={16} aria-hidden="true" />
                        )}
                        Changer de dossier
                      </Button>
                    </div>
                    <p {...stylex.props(styles.hint)}>
                      {result.outputBitDepth === 16
                        ? "PNG et TIFF · 16 bits · 16,78 mégapixels maximum. JPEG et WebP restent refusés. L’aperçu écran n’est pas une preuve native16."
                        : "PNG, JPEG, WebP et TIFF · 8 bits · 100 mégapixels maximum par image. Les dimensions partent du master, pas de l’original."}
                    </p>
                  </>
                ) : null}
              </form>
              <footer {...stylex.props(styles.footer)}>
                {locked ? (
                  state.status === "checking" || state.status === "running" ? (
                    <Button
                      {...stylex.props(upscaleStyles.secondaryAction, styles.secondary)}
                      disabled={delivery.cancelling}
                      onClick={() => void delivery.cancel()}
                    >
                      {delivery.cancelling ? "Annulation…" : "Annuler"}
                    </Button>
                  ) : null
                ) : state.status === "planned" ? (
                  <>
                    <Button
                      {...stylex.props(upscaleStyles.secondaryAction, styles.secondary)}
                      onClick={delivery.edit}
                    >
                      Modifier
                    </Button>
                    <Button
                      {...stylex.props(upscaleStyles.primaryAction, styles.primary)}
                      onClick={() => void delivery.run()}
                    >
                      Exporter {state.plan.intent.targets.length} livrable
                      {state.plan.intent.targets.length > 1 ? "s" : ""}
                    </Button>
                  </>
                ) : receipt ? (
                  <>
                    <Button
                      {...stylex.props(upscaleStyles.secondaryAction, styles.secondary)}
                      onClick={() => {
                        setNotice(null);
                        void delivery.inspect(receipt.record_path);
                      }}
                    >
                      Revérifier les livrables
                    </Button>
                    <Button
                      {...stylex.props(upscaleStyles.secondaryAction, styles.secondary)}
                      onClick={delivery.edit}
                    >
                      Préparer d’autres livrables
                    </Button>
                    <Dialog.Close {...stylex.props(upscaleStyles.primaryAction, styles.primary)}>
                      Terminer
                    </Dialog.Close>
                  </>
                ) : (
                  <Button
                    {...stylex.props(upscaleStyles.primaryAction, styles.primary)}
                    onClick={verify}
                  >
                    Vérifier les livrables
                  </Button>
                )}
              </footer>
            </Dialog.Popup>
          </Dialog.Viewport>
        </Dialog.Portal>
      </Dialog.Root>
    </>
  );
}
