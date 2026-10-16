import { describe, expect, it } from "vitest";

import {
  batchLaunchException,
  singleImageLaunchBrief,
  verifiedFileSentence,
} from "../src/upscale/launchBrief";

const hash = "a".repeat(64);

describe("single image launch brief", () => {
  it("states size, depth and destination without estimating time or file size", () => {
    const brief = singleImageLaunchBrief({
      width: 320,
      height: 240,
      format: "png",
      bitDepth: 8,
      destinationLabel: "dossier à choisir",
      workingSetBytes: 921_600,
      sourceIccSha256: null,
      colorKnown: false,
      reducesImage: false,
      aspectChanged: false,
    });
    expect(brief.summary).toBe("1 image · 320 × 240 px · PNG · 8 bits · dossier à choisir");
    expect(brief.limits).toMatch(/Taille du fichier et durée non estimées/);
    expect(brief.limits).toMatch(/Mémoire de travail minimale/);
    expect(brief.limits).not.toMatch(/s$|minute|ETA/i);
    expect(brief.exception).toBeNull();
    expect(brief.color).toBeNull();
  });

  it("refuses a 16-bit JPEG before mentioning geometry", () => {
    const brief = singleImageLaunchBrief({
      width: 16,
      height: 12,
      format: "jpeg",
      bitDepth: 16,
      destinationLabel: "Sorties",
      workingSetBytes: null,
      sourceIccSha256: hash,
      colorKnown: true,
      reducesImage: true,
      aspectChanged: true,
    });
    expect(brief.exception).toMatch(/JPEG et WebP sont refusés/);
    expect(brief.color).toBe(
      "Profil couleur source : empreinte aaaaaaaa. La conservation se vérifie sur le fichier créé.",
    );
    expect(brief.limits).toBe("Taille du fichier et durée non estimées.");
  });

  it("says when the source has no color profile", () => {
    const brief = singleImageLaunchBrief({
      width: null,
      height: null,
      format: "tiff",
      bitDepth: 8,
      destinationLabel: "Sorties",
      workingSetBytes: null,
      sourceIccSha256: null,
      colorKnown: true,
      reducesImage: false,
      aspectChanged: true,
    });
    expect(brief.color).toBe("Aucun profil couleur source.");
    expect(brief.exception).toBe("Les proportions seront modifiées.");
    expect(brief.summary).toContain("dimensions après vérification");
  });
});

describe("batch launch exception", () => {
  it("names a 16-bit source blocked by JPEG", () => {
    expect(batchLaunchException([{ bitDepth: 16, width: 8, height: 6 }], "jpeg")).toMatch(
      /16 bits/,
    );
    expect(batchLaunchException([{ bitDepth: 8, width: 8, height: 6 }], "jpeg")).toBeNull();
  });

  it("counts images whose dimensions are still unknown", () => {
    expect(
      batchLaunchException(
        [
          { width: 8, height: 6 },
          { width: 0, height: 6 },
        ],
        "png",
      ),
    ).toMatch(/1 image/);
  });
});

describe("verified file sentence", () => {
  it("shows a short fingerprint without calling it fidelity", () => {
    expect(verifiedFileSentence(hash)).toBe(
      "Empreinte aaaaaaaaaaaa…. Ce n’est pas une fidélité ni une qualité certifiée.",
    );
    expect(verifiedFileSentence(null)).toMatch(/Ce n’est pas une fidélité/);
    expect(verifiedFileSentence("court")).toMatch(/Ce n’est pas une fidélité/);
  });
});
