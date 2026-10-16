import { describe, expect, it } from "vitest";

import { failureReading } from "../src/upscale/failureAction";

describe("failure action", () => {
  it("tells how to replace an unreadable source and keeps the machine text", () => {
    const reading = failureReading("cannot identify image file 'broken.png'");
    expect(reading.action).toMatch(/Remplace ce fichier/);
    expect(reading.detail).toBe("cannot identify image file 'broken.png'");
  });

  it("points a 16-bit JPEG refusal to PNG or TIFF", () => {
    expect(failureReading("native16 delivery refuses JPEG/WebP").action).toMatch(/PNG ou TIFF/);
  });

  it("names disk, permission and missing path as actions", () => {
    expect(failureReading("insufficient free disk").action).toMatch(/Libère de la place/);
    expect(failureReading("Operation not permitted").action).toMatch(
      /dossier que l’app peut écrire/,
    );
    expect(failureReading("No such file or directory (os error 2)").action).toMatch(
      /n’est plus là/,
    );
  });

  it("keeps an unknown machine error retryable without hiding it", () => {
    const reading = failureReading("RuntimeError: worker exited");
    expect(reading.action).toMatch(/réessayer/);
    expect(reading.action).toMatch(/original/);
    expect(reading.detail).toBe("RuntimeError: worker exited");
  });

  it("leaves an already readable sentence alone", () => {
    const sentence = "La source, les réglages ou les noms ont changé.";
    expect(failureReading(sentence)).toEqual({ action: sentence, detail: null });
  });
});
