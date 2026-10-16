import { describe, expect, it } from "vitest";

import {
  createdFileColorSentence,
  createdFileOrientationSentence,
} from "../src/upscale/createdFileFacts";
import type { CreatedFileFacts } from "../src/upscale/types";

const hash = "ab".repeat(32);

function facts(patch: Partial<CreatedFileFacts> = {}): CreatedFileFacts {
  return {
    color: "same",
    sourceIccProfileSha256: hash,
    outputIccProfileSha256: hash,
    orientation: "reading-order",
    ...patch,
  };
}

describe("created file facts", () => {
  it("states a preserved profile and reading-order pixels", () => {
    expect(createdFileColorSentence(facts())).toBe(
      "Profil couleur conservé. Empreinte abababab, identique à la source.",
    );
    expect(createdFileOrientationSentence(facts())).toBe(
      "Pixels dans le sens de lecture. Le fichier créé n’a pas de balise d’orientation.",
    );
  });

  it("states a missing profile without inventing one", () => {
    expect(
      createdFileColorSentence(
        facts({ color: "absent", sourceIccProfileSha256: null, outputIccProfileSha256: null }),
      ),
    ).toBe("Aucun profil couleur, sur la source comme sur le fichier créé.");
  });

  it("states a differing profile and a remaining orientation tag", () => {
    const value = facts({
      color: "different",
      outputIccProfileSha256: "cd".repeat(32),
      orientation: "tag-remains",
      outputOrientation: 6,
    });
    expect(createdFileColorSentence(value)).toBe(
      "Le profil couleur du fichier créé diffère de la source.",
    );
    expect(createdFileOrientationSentence(value)).toBe(
      "Le fichier créé porte l’orientation EXIF 6 (90° horaire).",
    );
  });

  it("stays silent when the proof did not measure the file", () => {
    expect(createdFileColorSentence(null)).toBeNull();
    expect(createdFileOrientationSentence(facts({ orientation: "unknown" }))).toBeNull();
    expect(createdFileColorSentence(facts({ outputIccProfileSha256: "not-a-hash" }))).toBeNull();
  });
});
