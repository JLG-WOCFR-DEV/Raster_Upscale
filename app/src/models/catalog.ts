import type { ModelAssetState, ModelCatalogItem, ModelVerificationAssetStatus } from "./types";

export type ModelCatalogScope = "app" | "lab";

export function modelStatus(item: ModelCatalogItem): {
  label: string;
  tone: "success" | "accent" | "warning" | "failure" | "neutral";
} {
  if (item.readiness.runtimeReady) {
    if (item.id === "lanczos") {
      return { label: "Inclus, aucun téléchargement", tone: "success" };
    }
    return {
      label: item.appSupported ? "Prêt (runtime)" : "Prêt dans le Lab",
      tone: "success",
    };
  }
  if (item.readiness.assets.some((asset) => asset.state === "corrupt")) {
    return { label: "À réparer", tone: "failure" };
  }
  if (item.readiness.verified) return { label: "Assets vérifiés", tone: "accent" };
  if (
    !item.readiness.licenseResolved ||
    item.readiness.assets.some((asset) => asset.state === "unpinned")
  ) {
    return { label: "Recherche uniquement", tone: "warning" };
  }
  if (item.readiness.assets.some((asset) => asset.state === "installed-unverified")) {
    return { label: "À vérifier", tone: "warning" };
  }
  if (item.readiness.assets.some((asset) => asset.state === "missing")) {
    return { label: "À installer", tone: "neutral" };
  }
  return { label: "Indisponible", tone: "neutral" };
}

export function assetStateLabel(state: ModelAssetState): string {
  return {
    verified: "Vérifié",
    "installed-unverified": "Installé · à vérifier",
    missing: "Absent",
    unpinned: "Non verrouillé",
    external: "Géré hors de l’app",
    corrupt: "Empreinte invalide",
  }[state];
}

export function verificationStateLabel(state: ModelVerificationAssetStatus["state"]): string {
  return {
    unmanaged: "Non géré",
    missing: "Absent",
    valid: "Empreinte vérifiée",
    corrupt: "Empreinte invalide",
  }[state];
}

export function verifiableAssets(item: ModelCatalogItem): number {
  return item.readiness.assets.filter(
    (asset) => asset.required && asset.sha256 !== null && asset.filename !== null,
  ).length;
}

export function domainLabel(domain: string): string {
  return (
    {
      general: "Général",
      photo: "Photo",
      portrait: "Portrait",
      "document-text": "Document / texte",
      "illustration-screen": "Illustration / écran",
      archive: "Archive",
    }[domain] ?? domain
  );
}

export function visibleModels(
  models: ModelCatalogItem[],
  scope: ModelCatalogScope,
  search: string,
): ModelCatalogItem[] {
  const needle = search.trim().toLocaleLowerCase("fr");
  return models.filter((item) => {
    if (scope === "app" ? !item.appSupported : item.appSupported) return false;
    if (!needle) return true;
    return [
      item.displayName,
      item.id,
      item.modelContract.family,
      item.runtimeContract.framework,
      ...item.modelContract.domains.map(domainLabel),
    ].some((value) => value.toLocaleLowerCase("fr").includes(needle));
  });
}

export function declaredAssetBytes(item: ModelCatalogItem): number | null {
  let total = 0;
  for (const asset of item.readiness.assets) {
    if (!asset.required) continue;
    if (asset.sizeBytes === null) return null;
    total += asset.sizeBytes;
  }
  return total;
}
