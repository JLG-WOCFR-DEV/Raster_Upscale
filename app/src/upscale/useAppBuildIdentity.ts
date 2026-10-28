import { useEffect, useState } from "react";

import type { AppBuildIdentityState } from "./appBuildIdentity";
import { readAppBuildIdentity } from "./io";

export function useAppBuildIdentity(insideApp: boolean): AppBuildIdentityState {
  const [state, setState] = useState<AppBuildIdentityState>(
    insideApp ? { status: "loading" } : { status: "outside-app" },
  );

  useEffect(() => {
    if (!insideApp) return;
    let active = true;
    readAppBuildIdentity()
      .then((identity) => {
        if (active) setState({ status: "ready", identity });
      })
      .catch(() => {
        if (active) setState({ status: "unavailable" });
      });
    return () => {
      active = false;
    };
  }, [insideApp]);

  return state;
}
