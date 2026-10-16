import { afterEach, describe, expect, it, vi } from "vitest";

import { readSeedvr2Plan, readSeedvr2Status } from "../src/models/seedvr2Runtime";
import { readSeedvr2Overview, runSeedvr2Operation } from "../src/models/seedvr2Io";

const { invoke } = vi.hoisted(() => ({
  invoke: vi.fn<(command: string, args?: Record<string, unknown>) => Promise<unknown>>(),
}));
vi.mock("@tauri-apps/api/core", () => ({
  invoke,
  Channel: class {
    onmessage = () => {};
  },
}));

const plan = {
  schema_version: 1,
  prepared: true,
  download_bytes: 0,
  unpacked_bytes: 1000,
  required_free_bytes: 2000,
  license_set_sha256: "b".repeat(64),
  notices: [
    {
      artifact: "runtime.whl",
      sha256: "a".repeat(64),
      documents: [{ path: "LICENSE", text: "Licence exacte" }],
    },
  ],
};
const status = {
  schema_version: 1,
  managed: {
    state: "verified",
    runtime_ready: true,
    last_operation: { state: "interrupted", error: "Tentative suivante interrompue" },
  },
  selection: { source: "managed" },
};
afterEach(() => vi.clearAllMocks());

describe("SeedVR2 runtime IPC contract", () => {
  it("keeps the active instance separate from the last interrupted attempt", () => {
    expect(readSeedvr2Status(status).managed).toMatchObject({
      runtime_ready: true,
      last_operation: { state: "interrupted" },
    });
    expect(
      readSeedvr2Status({
        ...status,
        selection: { source: null, error: "Override explicite invalide" },
      }).selection,
    ).toMatchObject({ source: null, error: "Override explicite invalide" });
  });
  it.each([
    { ...plan, schema_version: 2 },
    { ...plan, notices: [] },
    { ...plan, license_set_sha256: null },
    { ...plan, prepared: false },
    { ...plan, required_free_bytes: -1 },
    { ...plan, download_bytes: Number.MAX_SAFE_INTEGER + 1 },
    { ...plan, notices: [{ ...plan.notices[0], documents: [] }] },
  ])("refuses incomplete or contradictory license sets", (value) => {
    expect(() => readSeedvr2Plan(value)).toThrow(/runtime|licences|préparé|préparation/i);
  });
  it("preserves a prepared set's exact fingerprint and all notice texts", () => {
    expect(readSeedvr2Plan(plan)).toEqual(plan);
    expect(
      readSeedvr2Plan({
        ...plan,
        prepared: false,
        license_set_sha256: null,
        unpacked_bytes: null,
        required_free_bytes: null,
        notices: [],
      }).prepared,
    ).toBe(false);
  });
  it("joins simultaneous integrity requests and starts a new read only after settlement", async () => {
    let finishStatus: (value: unknown) => void = () => {};
    invoke.mockImplementation((command) =>
      command === "seedvr2_runtime_status"
        ? new Promise((resolve) => {
            finishStatus = resolve;
          })
        : Promise.resolve(plan),
    );
    const first = readSeedvr2Overview();
    expect(readSeedvr2Overview()).toBe(first);
    expect(invoke).toHaveBeenCalledTimes(2);
    finishStatus(status);
    expect((await first).status?.managed.runtime_ready).toBe(true);
    invoke.mockResolvedValueOnce(status).mockResolvedValueOnce(plan);
    await readSeedvr2Overview();
    expect(invoke).toHaveBeenCalledTimes(4);
  });
  it("retains an active runtime even when the host refuses a new installation plan", async () => {
    invoke.mockImplementation((command) =>
      command === "seedvr2_runtime_status"
        ? Promise.resolve(status)
        : Promise.reject(new Error("macOS 14 arm64 natif requis")),
    );
    const result = await readSeedvr2Overview();
    expect(result.status?.managed.runtime_ready).toBe(true);
    expect(result.plan).toBeNull();
    expect(result.planError).toContain("arm64 natif");
  });
  it("sends only the fixed IPC contract, with an explicit fingerprint for installation", async () => {
    invoke.mockResolvedValue({});
    await runSeedvr2Operation("install", "seedvr2-runtime-test", () => {}, "b".repeat(64));
    expect(invoke).toHaveBeenCalledWith("install_seedvr2_runtime", {
      operationId: "seedvr2-runtime-test",
      acceptedLicenseSet: "b".repeat(64),
      onEvent: expect.any(Object),
    });
  });
});
