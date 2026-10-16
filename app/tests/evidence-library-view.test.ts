import { describe, expect, it } from "vitest";

import { filterEvidenceRecords, libraryResultCopy } from "../src/evidence/libraryView";
import type { EvidenceSummary } from "../src/evidence/types";

function record(
  kind: EvidenceSummary["kind"],
  id: string,
  extras: Partial<EvidenceSummary> = {},
): EvidenceSummary {
  return {
    id,
    kind,
    relativePath: `${kind}/${id}.json`,
    status: "succeeded",
    createdAt: "2026-09-08T10:00:00Z",
    schemaVersion: 7,
    modelId: "lanczos",
    device: "cpu",
    dtype: "uint8",
    itemCount: 1,
    ...extras,
  };
}

describe("evidence library consultation filter", () => {
  it("keeps screen kinds, explicit filters and search without changing records", () => {
    const records = [
      record("session", "session-1"),
      record("job", "job-1"),
      record("run", "run-photo", { modelId: "mflux-seedvr2-3b" }),
    ];

    expect(filterEvidenceRecords(records, "jobs", "all", "").map((item) => item.id)).toEqual([
      "job-1",
    ]);
    expect(filterEvidenceRecords(records, "sessions", "run", "").map((item) => item.id)).toEqual([
      "run-photo",
    ]);
    expect(
      filterEvidenceRecords(records, "sessions", "all", "seedvr").map((item) => item.id),
    ).toEqual(["run-photo"]);
  });

  it("puts the source or result name before lab schema details", () => {
    expect(
      libraryResultCopy(
        record("delivery", "delivery-abc", {
          delivery: { sourceName: "scan.png", runId: "run-1", succeededCount: 2 },
          itemCount: 2,
        }),
      ),
    ).toEqual({
      title: "scan.png",
      meta: "2026-09-08T10:00:00Z · 2/2 fichiers",
    });
    expect(libraryResultCopy(record("run", "run-photo")).title).toBe("run-photo");
  });
});
