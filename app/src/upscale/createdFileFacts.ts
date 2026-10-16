import type { CreatedFileFacts } from "./types";

const SHA256 = /^[0-9a-f]{64}$/;

const EXIF_LABEL: Record<number, string> = {
  1: "sens de lecture",
  2: "miroir horizontal",
  3: "180°",
  4: "miroir vertical",
  5: "miroir et 90° antihoraire",
  6: "90° horaire",
  7: "miroir et 90° horaire",
  8: "90° antihoraire",
};

export function createdFileColorSentence(
  facts: CreatedFileFacts | null | undefined,
): string | null {
  if (!facts) return null;
  if (facts.color === "absent") {
    return "Aucun profil couleur, sur la source comme sur le fichier créé.";
  }
  if (facts.color === "same") {
    const hash = facts.outputIccProfileSha256 ?? null;
    if (!hash || !SHA256.test(hash) || hash !== facts.sourceIccProfileSha256) return null;
    return `Profil couleur conservé. Empreinte ${hash.slice(0, 8)}, identique à la source.`;
  }
  if (facts.color === "different") {
    return "Le profil couleur du fichier créé diffère de la source.";
  }
  return null;
}

export function createdFileOrientationSentence(
  facts: CreatedFileFacts | null | undefined,
): string | null {
  if (!facts) return null;
  if (facts.orientation === "reading-order") {
    return "Pixels dans le sens de lecture. Le fichier créé n’a pas de balise d’orientation.";
  }
  if (facts.orientation === "tag-remains") {
    const value = facts.outputOrientation;
    const label = value ? EXIF_LABEL[value] : undefined;
    if (!label) return null;
    return `Le fichier créé porte l’orientation EXIF ${value} (${label}).`;
  }
  return null;
}
