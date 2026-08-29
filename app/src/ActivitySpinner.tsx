import * as stylex from "@stylexjs/stylex";
import { LoaderCircle } from "lucide-react";

const reduceMotion = "@media (prefers-reduced-motion: reduce)";

const spin = stylex.keyframes({
  from: { transform: "rotate(0deg)" },
  to: { transform: "rotate(360deg)" },
});

const styles = stylex.create({
  spinner: {
    display: "inline-grid",
    placeItems: "center",
    flexShrink: 0,
    lineHeight: 0,
    transformOrigin: "center",
    willChange: "transform",
    animationName: spin,
    animationDuration: "850ms",
    animationIterationCount: "infinite",
    animationTimingFunction: "linear",
    [reduceMotion]: {
      animationDuration: "1600ms",
    },
  },
});

export function ActivitySpinner({ size = 18 }: { size?: number }) {
  return (
    <span
      {...stylex.props(styles.spinner)}
      data-activity-spinner="true"
      style={{ width: size, height: size }}
      aria-hidden="true"
    >
      <LoaderCircle size={size} />
    </span>
  );
}
