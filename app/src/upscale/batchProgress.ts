export function batchProgressOutcome(
  message: string | null,
): { itemId: string; status: "succeeded" | "failed" | "skipped" } | null {
  const match = message?.match(/^\[?(item-\d{6})\]?:\s+(succeeded|failed|skipped)$/);
  if (!match) return null;
  return {
    itemId: match[1],
    status: match[2] as "succeeded" | "failed" | "skipped",
  };
}
