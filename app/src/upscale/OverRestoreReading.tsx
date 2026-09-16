import { AlertTriangle } from "lucide-react";
import * as stylex from "@stylexjs/stylex";

import { overRestoreNotice } from "./overRestore";
import type { UpscaleDomain } from "./types";
import { upscaleStyles as styles } from "./upscaleStyles";
import type { WorkspaceMode } from "../workspaceMode";

export function OverRestoreReading({
  domain,
  effectiveScaleX,
  effectiveScaleY,
  geometryMode,
  scale,
  sourceExtension,
  workspaceMode,
}: {
  domain: UpscaleDomain;
  effectiveScaleX?: number | null;
  effectiveScaleY?: number | null;
  geometryMode: string;
  scale: 2 | 4;
  sourceExtension: string;
  workspaceMode: WorkspaceMode;
}) {
  const notice = overRestoreNotice({
    domain,
    effectiveScaleX,
    effectiveScaleY,
    geometryMode,
    scale,
    sourceExtension,
    workspaceMode,
  });
  if (!notice) return null;
  return (
    <p {...stylex.props(styles.engineWarning)} data-over-restore-reading="true">
      <AlertTriangle aria-hidden="true" size={15} />
      <span>
        <strong>{notice.title}.</strong> {notice.body} {notice.limitation}
      </span>
    </p>
  );
}
