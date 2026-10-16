from __future__ import annotations

import sys
from collections.abc import Sequence

from raster_upscale.cli_entrypoint import run_cli

_CLI_MODULE = "raster_upscale"
_CONTROLLER_MODULE = "raster_upscale.desktop.controller"


def run_sidecar(arguments: Sequence[str] | None = None) -> int:
    """Dispatch the two fixed module shapes used by the Tauri owner."""
    values = list(sys.argv[1:] if arguments is None else arguments)
    if len(values) < 2 or values[0] != "-m":
        return 2
    module = values[1]
    sys.argv = [sys.argv[0], *values[2:]]
    if module == _CONTROLLER_MODULE:
        from raster_upscale.desktop.controller import main as controller_main

        return controller_main()
    if module != _CLI_MODULE:
        return 2
    try:
        run_cli(prog_name="raster-upscale")
    except SystemExit as error:
        return error.code if isinstance(error.code, int) else 1
    return 0


def main() -> None:
    raise SystemExit(run_sidecar())


if __name__ == "__main__":
    main()
