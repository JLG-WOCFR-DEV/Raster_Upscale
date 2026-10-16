import { Button } from "@base-ui/react/button";
import { Dialog } from "@base-ui/react/dialog";
import * as stylex from "@stylexjs/stylex";
import { ImageUp, ShieldCheck, X } from "lucide-react";
import { useRef, type RefObject } from "react";

import { tokens } from "./tokens.stylex";
import { FIRST_FILE_PROFILE_COPY } from "./upscale/presets";

const narrow = "@media (max-width: 680px)";
const hoverFine = "@media (hover: hover) and (pointer: fine)";

const styles = stylex.create({
  backdrop: {
    position: "fixed",
    inset: 0,
    zIndex: 80,
    backgroundColor: "rgba(22, 18, 14, 0.52)",
    backdropFilter: "blur(3px)",
  },
  viewport: {
    position: "fixed",
    inset: 0,
    zIndex: 81,
    padding: "48px 20px 20px",
    display: "grid",
    placeItems: "center",
    overflowY: "auto",
    [narrow]: { padding: "44px 12px 12px" },
  },
  popup: {
    position: "relative",
    width: "min(680px, 100%)",
    maxHeight: "calc(100vh - 68px)",
    overflowY: "auto",
    borderWidth: "1px",
    borderStyle: "solid",
    borderColor: tokens.lineDefault,
    borderRadius: "14px",
    backgroundColor: tokens.overlay,
    color: tokens.textPrimary,
    boxShadow: "0 28px 80px rgba(24, 19, 14, 0.24), 0 2px 8px rgba(24, 19, 14, 0.14)",
    outline: "none",
  },
  close: {
    position: "absolute",
    top: "14px",
    right: "14px",
    width: "44px",
    height: "44px",
    display: "grid",
    placeItems: "center",
    borderWidth: 0,
    borderRadius: "6px",
    backgroundColor: "transparent",
    color: tokens.textSecondary,
    cursor: "pointer",
    ":focus-visible": { outline: `3px solid ${tokens.focus}`, outlineOffset: "2px" },
    [hoverFine]: { ":hover": { backgroundColor: tokens.sunken, color: tokens.textPrimary } },
  },
  header: {
    padding: "28px 76px 22px 28px",
    borderBottomWidth: "1px",
    borderBottomStyle: "solid",
    borderBottomColor: tokens.lineSubtle,
    [narrow]: { padding: "24px 64px 20px 22px" },
  },
  local: {
    marginBottom: "12px",
    display: "inline-flex",
    alignItems: "center",
    gap: "7px",
    color: tokens.success,
    fontSize: "11px",
    fontWeight: 650,
  },
  title: {
    margin: 0,
    maxWidth: "540px",
    fontSize: "26px",
    lineHeight: 1.15,
    letterSpacing: "-0.025em",
    textWrap: "balance",
    [narrow]: { fontSize: "22px" },
  },
  description: {
    margin: "10px 0 0",
    color: tokens.textSecondary,
    fontSize: "13px",
    lineHeight: 1.55,
  },
  timing: {
    color: tokens.textPrimary,
    fontFamily: tokens.fontData,
    fontSize: "11px",
    fontVariantNumeric: "tabular-nums",
  },
  routeWrap: { position: "relative" },
  route: {
    margin: 0,
    padding: "24px 28px 6px",
    display: "grid",
    gap: "4px",
    listStyle: "none",
    [narrow]: { padding: "20px 22px 4px" },
  },
  rail: {
    position: "absolute",
    top: "41px",
    bottom: "35px",
    left: "44px",
    width: "1px",
    backgroundColor: tokens.lineDefault,
    [narrow]: { left: "38px" },
  },
  routeItem: {
    position: "relative",
    display: "grid",
    gridTemplateColumns: "34px minmax(0, 1fr)",
    alignItems: "start",
    gap: "14px",
    padding: "10px 0 14px",
  },
  marker: {
    position: "relative",
    zIndex: 1,
    width: "34px",
    height: "34px",
    display: "grid",
    placeItems: "center",
    borderRadius: "50%",
    backgroundColor: tokens.accentSoft,
    color: tokens.accentText,
    fontFamily: tokens.fontData,
    fontSize: "11px",
    fontWeight: 700,
  },
  stepTitle: { display: "block", marginTop: "1px", fontSize: "13px", fontWeight: 680 },
  stepText: {
    margin: "5px 0 0",
    maxWidth: "520px",
    color: tokens.textSecondary,
    fontSize: "12px",
    lineHeight: 1.5,
  },
  footer: {
    padding: "18px 28px 24px",
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    gap: "16px",
    [narrow]: { padding: "16px 22px 22px", alignItems: "stretch", flexDirection: "column-reverse" },
  },
  skip: {
    minHeight: "44px",
    padding: "0 4px",
    borderWidth: 0,
    backgroundColor: "transparent",
    color: tokens.textSecondary,
    fontFamily: tokens.fontBody,
    fontSize: "12px",
    textDecorationLine: "underline",
    textUnderlineOffset: "3px",
    cursor: "pointer",
    ":focus-visible": { outline: `3px solid ${tokens.focus}`, outlineOffset: "2px" },
    [hoverFine]: { ":hover": { color: tokens.textPrimary } },
  },
  start: {
    minHeight: "44px",
    padding: "0 18px",
    display: "inline-flex",
    alignItems: "center",
    justifyContent: "center",
    gap: "9px",
    borderWidth: 0,
    borderRadius: "6px",
    backgroundColor: tokens.accent,
    color: "#fffaf5",
    fontFamily: tokens.fontBody,
    fontSize: "13px",
    fontWeight: 680,
    cursor: "pointer",
    ":focus-visible": { outline: `3px solid ${tokens.focus}`, outlineOffset: "3px" },
    ":active": { backgroundColor: tokens.accentActive },
    [hoverFine]: { ":hover": { backgroundColor: tokens.accentHover } },
  },
});

const STEPS = [
  {
    title: "Dépose une image",
    text: "PNG, JPEG, WebP, TIFF ou BMP. Elle reste sur ce Mac et l’original n’est jamais remplacé.",
  },
  {
    title: "Garde Fidèle, ou lis l’autre profil",
    text: FIRST_FILE_PROFILE_COPY,
  },
  {
    title: "Choisis le dossier avant de créer",
    text: "La destination est juste sous le profil. Le fichier et sa preuve y sont écrits ensemble. L’aperçu écran n’est pas cette preuve.",
  },
  {
    title: "Rouvre le résultat",
    text: "Depuis l’accueil, Rouvrir le résultat retrouve le fichier vérifié. L’empreinte atteste le fichier, pas une fidélité certifiée.",
  },
] as const;

export function FirstRunGuide({
  finalFocus,
  onDismiss,
  onStart,
  open,
  portalContainer,
}: {
  finalFocus: () => HTMLElement | null;
  onDismiss: () => void;
  onStart: () => void;
  open: boolean;
  portalContainer: RefObject<HTMLDivElement | null>;
}) {
  const startButton = useRef<HTMLButtonElement>(null);
  return (
    <Dialog.Root open={open} onOpenChange={(nextOpen) => !nextOpen && onDismiss()}>
      <Dialog.Portal container={portalContainer}>
        <Dialog.Backdrop {...stylex.props(styles.backdrop)} />
        <Dialog.Viewport {...stylex.props(styles.viewport)}>
          <Dialog.Popup
            {...stylex.props(styles.popup)}
            finalFocus={finalFocus}
            initialFocus={startButton}
          >
            <Dialog.Close {...stylex.props(styles.close)} aria-label="Fermer le guide de démarrage">
              <X aria-hidden="true" size={18} />
            </Dialog.Close>
            <header {...stylex.props(styles.header)}>
              <span {...stylex.props(styles.local)}>
                <ShieldCheck aria-hidden="true" size={15} />
                Local uniquement
              </span>
              <Dialog.Title {...stylex.props(styles.title)}>
                De l’image au résultat, sans quitter ce Mac
              </Dialog.Title>
              <Dialog.Description {...stylex.props(styles.description)}>
                <span {...stylex.props(styles.timing)}>4 repères · moins d’une minute.</span> Aucun
                compte. Aucun envoi pendant le traitement. Le fichier livré, la preuve et l’aperçu
                restent distincts.
              </Dialog.Description>
            </header>
            <div {...stylex.props(styles.routeWrap)}>
              <span {...stylex.props(styles.rail)} aria-hidden="true" />
              <ol {...stylex.props(styles.route)}>
                {STEPS.map((step, index) => (
                  <li key={step.title} {...stylex.props(styles.routeItem)}>
                    <span {...stylex.props(styles.marker)} aria-hidden="true">
                      {index + 1}
                    </span>
                    <span>
                      <strong {...stylex.props(styles.stepTitle)}>{step.title}</strong>
                      <p {...stylex.props(styles.stepText)}>{step.text}</p>
                    </span>
                  </li>
                ))}
              </ol>
            </div>
            <footer {...stylex.props(styles.footer)}>
              <Dialog.Close {...stylex.props(styles.skip)}>Passer le guide</Dialog.Close>
              <Button ref={startButton} {...stylex.props(styles.start)} onClick={onStart}>
                <ImageUp aria-hidden="true" size={17} />
                Déposer ma première image
              </Button>
            </footer>
          </Dialog.Popup>
        </Dialog.Viewport>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
