import { Button } from "@base-ui/react/button";
import * as stylex from "@stylexjs/stylex";
import { AlertTriangle, RefreshCw } from "lucide-react";
import { Component, type ReactNode } from "react";

import { ActivitySpinner } from "./ActivitySpinner";
import { lazyScreenFailureCopy } from "./lazyScreens";
import { styles } from "./styles";

export function ScreenPending({ label }: { label: string }) {
  return (
    <section {...stylex.props(styles.state)} aria-busy="true" aria-live="polite">
      <div {...stylex.props(styles.stateInner)}>
        <div {...stylex.props(styles.stateIcon)}>
          <ActivitySpinner size={22} />
        </div>
        <h2 {...stylex.props(styles.stateTitle)}>{label}</h2>
        <p {...stylex.props(styles.stateText)}>Chargement de l’écran local…</p>
      </div>
    </section>
  );
}

export function ScreenLoadFailed({
  screenTitle,
  onRetry,
}: {
  screenTitle: string;
  onRetry: () => void;
}) {
  const copy = lazyScreenFailureCopy(screenTitle);
  return (
    <section {...stylex.props(styles.state)} role="alert">
      <div {...stylex.props(styles.stateInner)}>
        <div {...stylex.props(styles.stateIcon)}>
          <AlertTriangle aria-hidden="true" size={22} />
        </div>
        <h2 {...stylex.props(styles.stateTitle)}>{copy.title}</h2>
        <p {...stylex.props(styles.stateText)}>{copy.body}</p>
        <Button {...stylex.props(styles.primaryButton)} onClick={onRetry}>
          <RefreshCw aria-hidden="true" size={16} />
          {copy.retry}
        </Button>
      </div>
    </section>
  );
}

export class LazyScreenBoundary extends Component<
  { screenTitle: string; onRetry: () => void; children: ReactNode; failure?: ReactNode },
  { failed: boolean }
> {
  state = { failed: false };

  static getDerivedStateFromError(): { failed: boolean } {
    return { failed: true };
  }

  override componentDidCatch(): void {
    // Recovery is the fallback UI; Upscale stays on the eager path.
  }

  override render() {
    if (this.state.failed) {
      return (
        this.props.failure ?? (
          <ScreenLoadFailed screenTitle={this.props.screenTitle} onRetry={this.props.onRetry} />
        )
      );
    }
    return this.props.children;
  }
}
