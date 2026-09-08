import { describe, expect, it } from "vitest";

import { filterEvidenceRecords } from "../src/evidence/libraryView";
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
});
