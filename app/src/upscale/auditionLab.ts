import { verifiedSha256 } from "./faithfulIntermediate";
import { displayAuditionProfileLabel } from "./useAudition";
import type { AuditionLabEvidence, AuditionPixelRect } from "./types";

function verifiedRect(rect: AuditionPixelRect | null | undefined): AuditionPixelRect | null {
  if (
    !rect ||
    !Number.isInteger(rect.x) ||
    !Number.isInteger(rect.y) ||
    !Number.isInteger(rect.width) ||
    !Number.isInteger(rect.height) ||
    rect.x < 0 ||
    rect.y < 0 ||
    rect.width < 32 ||
    rect.height < 32 ||
    rect.width > 1024 ||
    rect.height > 1024
  ) {
    return null;
  }
  return rect;
}

export function verifiedAuditionLab(
  value: AuditionLabEvidence | null | undefined,
): AuditionLabEvidence | null {
  if (!value) return null;
  const planSha256 = verifiedSha256(value.planSha256);
  const sourceSha256 = verifiedSha256(value.sourceSha256);
  const cropSha256 = verifiedSha256(value.cropSha256);
  const sourceRoiSha256 = verifiedSha256(value.sourceRoiSha256);
  const roi = verifiedRect(value.roi);
  const crop = value.crop;
  const outputRoi = value.outputRoi;
  if (
    !planSha256 ||
    !sourceSha256 ||
    !cropSha256 ||
    !sourceRoiSha256 ||
    !roi ||
    !crop ||
    !outputRoi ||
    (value.scale !== 2 && value.scale !== 4) ||
    value.candidates.length < 2 ||
    value.candidates.length > 4
  ) {
    return null;
  }
  const candidates = value.candidates.map((candidate) => {
    const recipeSha256 = verifiedSha256(candidate.recipeSha256);
    const treatmentSha256 = verifiedSha256(candidate.treatmentSha256);
    if (!recipeSha256 || !treatmentSha256 || candidate.candidateId.trim().length === 0) return null;
    return {
      ...candidate,
      recipeSha256,
      treatmentSha256,
    };
  });
  if (candidates.some((candidate) => candidate === null)) return null;
  return {
    ...value,
    planSha256,
    sourceSha256,
    cropSha256,
    sourceRoiSha256,
    roi,
    candidates: candidates.filter((candidate) => candidate !== null),
  };
}

export function auditionRoiCopy(rect: AuditionPixelRect): string {
  return `${rect.x}, ${rect.y} · ${rect.width} × ${rect.height} px source`;
}

export function auditionCacheHitCopy(hit: boolean): string {
  return hit ? "cache" : "recalculé";
}

export function auditionCandidateLabCopy(
  candidate: AuditionLabEvidence["candidates"][number],
): string {
  const label = displayAuditionProfileLabel(candidate.label);
  const runtime = [candidate.runtimeId, candidate.device, candidate.dtype]
    .filter((part): part is string => Boolean(part && part.trim()))
    .join(" · ");
  const hit = auditionCacheHitCopy(candidate.cacheHit);
  return runtime ? `${label} · ${hit} · ${runtime}` : `${label} · ${hit}`;
}
