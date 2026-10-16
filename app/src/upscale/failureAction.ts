export interface FailureReading {
  action: string;
  detail: string | null;
}

const RETRY = "Tu peux réessayer. L’original n’a pas été modifié.";

export function failureReading(message: string): FailureReading {
  const detail = message.trim();
  const known = knownFailureAction(detail);
  if (known) return { action: known, detail };
  if (looksMachine(detail)) return { action: RETRY, detail };
  return { action: detail, detail: null };
}

function knownFailureAction(message: string): string | null {
  if (/cannot identify image file|UnidentifiedImageError|not an image/i.test(message)) {
    return "Remplace ce fichier par une image lisible, puis relance seulement celui-ci.";
  }
  if (/native16 delivery refuses JPEG\/WebP|JPEG and WebP|refuses JPEG/i.test(message)) {
    return "Choisis PNG ou TIFF. JPEG et WebP restent refusés en 16 bits.";
  }
  if (/insufficient free disk|No space left|ENOSPC/i.test(message)) {
    return "Libère de la place dans le dossier de destination, ou choisis-en un autre.";
  }
  if (/Operation not permitted|Permission denied|EACCES|EPERM/i.test(message)) {
    return "Choisis un dossier que l’app peut écrire. L’original n’a pas été modifié.";
  }
  if (/Not a directory|not a directory/i.test(message)) {
    return "Choisis un dossier de destination. L’original n’a pas été modifié.";
  }
  if (/No such file or directory|os error 2/i.test(message)) {
    return "Le fichier ou le dossier n’est plus là. Remplace la source, ou choisis une autre destination.";
  }
  return null;
}

function looksMachine(message: string): boolean {
  return /Error|Exception|traceback|errno|\.py\b|\.rs:|cannot |refuses |failed\b/i.test(message);
}
