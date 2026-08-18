"""Probe the PiSA worker imports in the interpreter that will host the worker."""

from __future__ import annotations


def main() -> int:
    from raster_upscale.manifests.schema import ModelAssetRole, ModelStatus
    from raster_upscale.workers import pisasr_persistent

    assert ModelAssetRole.CHECKPOINT.value == "checkpoint"
    assert ModelStatus.READY.value == "ready"
    assert pisasr_persistent.PiSAEngine is not None
    print("PiSA Python compatibility import probe: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
