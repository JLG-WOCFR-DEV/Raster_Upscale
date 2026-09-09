import { describe, expect, it } from "vitest";

function relativeLuminance(hex: string): number {
  const value = hex.replace("#", "");
  const rgb = [0, 2, 4].map((offset) => {
    const channel = Number.parseInt(value.slice(offset, offset + 2), 16) / 255;
    return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2];
}

function contrastRatio(foreground: string, background: string): number {
  const [lighter, darker] = [relativeLuminance(foreground), relativeLuminance(background)].sort(
    (left, right) => right - left,
  );
  return (lighter + 0.05) / (darker + 0.05);
}

describe("readable text contrast on canvas", () => {
  it("keeps light copy above WCAG AA on the paper canvas", () => {
    const canvas = "#f5f2ec";
    expect(contrastRatio("#27231f", canvas)).toBeGreaterThanOrEqual(7);
    expect(contrastRatio("#676057", canvas)).toBeGreaterThanOrEqual(4.5);
    expect(contrastRatio("#6a635a", canvas)).toBeGreaterThanOrEqual(4.5);
  });

  it("keeps dark copy above WCAG AA on the dark canvas", () => {
    const canvas = "#1d1b18";
    expect(contrastRatio("#f2ede5", canvas)).toBeGreaterThanOrEqual(7);
    expect(contrastRatio("#bdb4a9", canvas)).toBeGreaterThanOrEqual(4.5);
    expect(contrastRatio("#8f877d", canvas)).toBeGreaterThanOrEqual(4.5);
  });
});
