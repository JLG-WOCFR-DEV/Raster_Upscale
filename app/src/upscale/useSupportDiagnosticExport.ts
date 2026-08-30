import { useCallback, useEffect, useRef, useState } from "react";

import { exportSupportDiagnostic } from "./io";
import type { SupportDiagnosticExport } from "./types";

export type SupportDiagnosticExportState =
  | { status: "idle" }
  | { status: "exporting"; requestId: number; showActivity: boolean }
  | { status: "cancelled" }
  | { status: "succeeded"; diagnostic: SupportDiagnosticExport }
  | { status: "failed"; message: string };

function errorMessage(reason: unknown): string {
  return reason instanceof Error ? reason.message : String(reason);
}

export function useSupportDiagnosticExport() {
  const requestId = useRef(0);
  const activityTimer = useRef<number | null>(null);
  const [state, setState] = useState<SupportDiagnosticExportState>({ status: "idle" });

  useEffect(
    () => () => {
      requestId.current += 1;
      if (activityTimer.current !== null) window.clearTimeout(activityTimer.current);
    },
    [],
  );

  const exportDiagnostic = useCallback(async () => {
    if (state.status === "exporting") return;
    const currentRequest = requestId.current + 1;
    requestId.current = currentRequest;
    setState({ status: "exporting", requestId: currentRequest, showActivity: false });
    if (activityTimer.current !== null) window.clearTimeout(activityTimer.current);
    activityTimer.current = window.setTimeout(() => {
      setState((current) =>
        current.status === "exporting" && current.requestId === currentRequest
          ? { ...current, showActivity: true }
          : current,
      );
    }, 200);
    try {
      const diagnostic = await exportSupportDiagnostic();
      if (requestId.current !== currentRequest) return;
      setState(diagnostic ? { status: "succeeded", diagnostic } : { status: "cancelled" });
    } catch (reason) {
      if (requestId.current !== currentRequest) return;
      setState({
        status: "failed",
        message: `Diagnostic non créé : ${errorMessage(reason)}`,
      });
    } finally {
      if (activityTimer.current !== null) {
        window.clearTimeout(activityTimer.current);
        activityTimer.current = null;
      }
    }
  }, [state.status]);

  return { exportDiagnostic, state };
}
