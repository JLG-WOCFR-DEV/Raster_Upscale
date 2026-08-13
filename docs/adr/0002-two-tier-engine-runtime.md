# ADR 0002 — Two-tier engine runtime

- Status: **proposed** (owner acceptance required; not in force)
- Date: 2026-08-13
- Package: R17 / `docs/ROADMAP_EXECUTION_2026H2.md` §7.5

## Context

Product engines that ship PyTorch in the installer exceed the size and
support budget. Research engines (PiSA, SeedVR2, future VOSR) already run as
isolated workers. The M7 bakeoff is still fail-closed and has not selected a
portable runtime.

## Decision (proposed)

Two tiers, without selecting a runtime:

1. **Product engines** target a portable non-Python runtime (ncnn or ONNX
   Runtime / Windows ML). Installer budget stays under 500 MB.
2. **Research engines** stay in isolated Python workers, installed on demand.

The future Tauri sidecar (U1) remains a Python *controller*. It never embeds
PyTorch.

This ADR does not promote ncnn, ONNX Runtime, or Windows ML. M7 stays
fail-closed: no silent fallback, no selection from package availability.

## Consequences

- Bakeoff Windows matrix lists WinML / constructor EP, ncnn/Vulkan,
  ORT/CUDA, and CPU. DirectML is a legacy control measurement only
  (sustained engineering, not a final target).
- New product slots must declare a portable-runtime path or an explicit
  exception.
- Research workers (PiSA in use, SeedVR2, planned VOSR) are unaffected.

## Owner

- [ ] accepted
- [ ] rejected
- [ ] superseded
