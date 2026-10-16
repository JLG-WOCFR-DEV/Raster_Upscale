import { Button } from "@base-ui/react/button";
import { Dialog } from "@base-ui/react/dialog";
import * as stylex from "@stylexjs/stylex";
import { lazy, Suspense, useRef, useState, type ComponentType, type RefObject } from "react";

import { ActivitySpinner } from "./ActivitySpinner";
import { LazyScreenBoundary } from "./LazyScreenBoundary";
import { styles as shared } from "./styles";
import { tokens } from "./tokens.stylex";

const styles = stylex.create({
  backdrop: { position: "fixed", inset: 0, zIndex: 90, backgroundColor: "rgba(22, 18, 14, 0.56)" },
  viewport: {
    position: "fixed",
    inset: 0,
    zIndex: 91,
    display: "grid",
    placeItems: "center",
    padding: "24px",
    overflowY: "auto",
  },
  popup: {
    width: "min(540px, 100%)",
    padding: "24px",
    borderRadius: "14px",
    backgroundColor: tokens.overlay,
    color: tokens.textPrimary,
    borderWidth: "1px",
    borderStyle: "solid",
    borderColor: tokens.lineDefault,
  },
  actions: { display: "flex", flexWrap: "wrap", gap: "12px", marginTop: "24px" },
  close: { backgroundColor: tokens.sunken, color: tokens.textPrimary },
});

interface DialogContext {
  title: string;
  onClose: () => void;
  portalContainer: RefObject<HTMLDivElement | null>;
  trigger: HTMLButtonElement;
}

function DialogLoadState({
  title,
  onClose,
  portalContainer,
  trigger,
  onRetry,
}: DialogContext & { onRetry?: () => void }) {
  const heading = useRef<HTMLHeadingElement>(null);
  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <Dialog.Portal container={portalContainer}>
        <Dialog.Backdrop {...stylex.props(styles.backdrop)} />
        <Dialog.Viewport {...stylex.props(styles.viewport)}>
          <Dialog.Popup
            {...stylex.props(styles.popup)}
            initialFocus={() => heading.current}
            finalFocus={() => trigger}
          >
            <Dialog.Title ref={heading} tabIndex={-1}>
              {title}
            </Dialog.Title>
            <Dialog.Description>
              {onRetry
                ? "Ce dialogue local n’a pas pu se charger. Réessaie ou ferme pour revenir à ton image."
                : "Chargement du dialogue local…"}
            </Dialog.Description>
            <div role={onRetry ? "alert" : "status"} aria-busy={!onRetry}>
              {onRetry ? "Dialogue indisponible" : <ActivitySpinner size={22} />}
            </div>
            <div {...stylex.props(styles.actions)}>
              {onRetry ? (
                <Button {...stylex.props(shared.primaryButton)} onClick={onRetry}>
                  Réessayer
                </Button>
              ) : null}
              <Dialog.Close {...stylex.props(shared.primaryButton, styles.close)}>
                Fermer
              </Dialog.Close>
            </div>
          </Dialog.Popup>
        </Dialog.Viewport>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

// A fresh lazy component on retry matches the screen boundary's recovery contract.
// Keep the loader at module scope; no import is started until this dialog is mounted.
export function DeferredDialog<P extends object>({
  load,
  dialogProps,
  ...context
}: DialogContext & {
  load: () => Promise<{ default: ComponentType<P> }>;
  dialogProps: P;
}) {
  const [attempt, setAttempt] = useState(() => ({ Component: lazy(load), generation: 0 }));
  const retry = () =>
    setAttempt((current) => ({ Component: lazy(load), generation: current.generation + 1 }));
  const Content = attempt.Component;
  return (
    <LazyScreenBoundary
      key={attempt.generation}
      screenTitle={context.title}
      onRetry={retry}
      failure={<DialogLoadState {...context} onRetry={retry} />}
    >
      <Suspense fallback={<DialogLoadState {...context} />}>
        <Content {...dialogProps} />
      </Suspense>
    </LazyScreenBoundary>
  );
}
