from __future__ import annotations

import argparse
import importlib.metadata
import json
import platform
import re
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psutil
from PIL import Image, ImageCms

from raster_upscale.color.icc import freeze_icc_creation_datetime
from raster_upscale.image.io import inspect_image, sha256_file
from raster_upscale.image.io_benchmark import (
    ImageIoBackendProbe,
    ImageIoBenchmarkRecord,
    ImageIoCaseResult,
    ImageIoSample,
)
from raster_upscale.storage import write_json_atomic


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Benchmark Pillow and optional libvips on lossless TIFF transport without "
            "automatically selecting a dependency."
        )
    )
    parser.add_argument("--input", action="append", type=Path, default=[])
    parser.add_argument(
        "--fixtures-dir",
        type=Path,
        help="Generate the frozen RGB+ICC, RGBA and 16-bit fixtures in this directory.",
    )
    parser.add_argument("--fixture-edge", type=int, default=4096)
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--minimum-large-image-pixels", type=int, default=16_000_000)
    parser.add_argument("--timeout", type=float, default=600.0)
    parser.add_argument("--output", type=Path, default=Path("image-io-benchmark.json"))
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--overwrite-fixtures", action="store_true")
    parser.add_argument("--worker", choices=("pillow", "libvips"), help=argparse.SUPPRESS)
    parser.add_argument("--worker-input", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--worker-output", type=Path, help=argparse.SUPPRESS)
    return parser


def main() -> None:
    args = _parser().parse_args()
    if args.worker:
        if args.worker_input is None or args.worker_output is None:
            raise SystemExit("worker mode requires --worker-input and --worker-output")
        print(
            json.dumps(
                _run_worker(args.worker, args.worker_input, args.worker_output),
                separators=(",", ":"),
            )
        )
        return
    if args.repeat < 1 or args.fixture_edge < 1 or args.minimum_large_image_pixels < 1:
        raise SystemExit("repeat, fixture edge, and minimum pixel count must be positive")
    inputs = [path.expanduser().resolve() for path in args.input]
    if args.fixtures_dir is not None:
        inputs.extend(
            _generate_fixtures(
                args.fixtures_dir.expanduser().resolve(),
                args.fixture_edge,
                overwrite=args.overwrite_fixtures,
            )
        )
    inputs = list(dict.fromkeys(inputs))
    if not inputs:
        raise SystemExit("provide at least one --input or --fixtures-dir")
    for source in inputs:
        if source.is_symlink() or not source.is_file():
            raise SystemExit(f"unsafe or missing benchmark input: {source}")
    if (args.output.exists() or args.output.is_symlink()) and not args.overwrite:
        raise SystemExit(f"benchmark output already exists (use --overwrite): {args.output}")

    probes = [_probe_backend("pillow"), _probe_backend("libvips")]
    cases: list[ImageIoCaseResult] = []
    with tempfile.TemporaryDirectory(prefix="raster-image-io-") as temporary:
        work_root = Path(temporary)
        for backend in ("pillow", "libvips"):
            probe = next(item for item in probes if item.backend == backend)
            for index, source in enumerate(inputs, start=1):
                case_id = _case_id(source, index)
                if probe.status == "unavailable":
                    metadata = inspect_image(source)
                    cases.append(
                        _unavailable_case(case_id, source, metadata, backend, probe.reason)
                    )
                    continue
                cases.append(
                    _benchmark_case(
                        backend,
                        case_id,
                        source,
                        work_root,
                        repeat=args.repeat,
                        timeout=args.timeout,
                    )
                )
    source_metadata = [inspect_image(path) for path in inputs]
    coverage = {
        "large_image": any(
            metadata.width * metadata.height >= args.minimum_large_image_pixels
            for metadata in source_metadata
        ),
        "alpha": any(metadata.has_alpha for metadata in source_metadata),
        "icc": any(metadata.icc_profile_sha256 is not None for metadata in source_metadata),
        "sixteen_bit": any(metadata.bit_depth == 16 for metadata in source_metadata),
    }
    complete = all(coverage.values()) and all(case.status == "succeeded" for case in cases)
    limitations: list[str] = [
        "Raw transport timing is not an inference-quality or product-quality measurement.",
        "No backend is selected automatically; packaging, LGPL compliance, and cross-platform "
        "results require human review.",
    ]
    if not complete:
        limitations.append(
            "The protocol is incomplete: every required fixture and both backends must succeed."
        )
    record = ImageIoBenchmarkRecord(
        created_at=datetime.now(UTC),
        repeat_count=args.repeat,
        minimum_large_image_pixels=args.minimum_large_image_pixels,
        environment={
            "platform": platform.platform(),
            "python": platform.python_version(),
            "pillow": importlib.metadata.version("Pillow"),
        },
        backends=probes,
        cases=cases,
        coverage=coverage,
        decision_status="ready-for-human-review" if complete else "incomplete",
        selected_backend=None,
        limitations=limitations,
    )
    write_json_atomic(args.output, record.model_dump(mode="json"))
    print(f"Wrote {args.output}: {record.decision_status}")


def _generate_fixtures(directory: Path, edge: int, *, overwrite: bool) -> list[Path]:
    directory.mkdir(parents=True, exist_ok=True)
    icc = freeze_icc_creation_datetime(
        ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    )
    rgb = directory / "large-rgb-icc.png"
    rgba = directory / "large-rgba.png"
    sixteen = directory / "large-gray16.tif"
    existing = [path for path in (rgb, rgba, sixteen) if path.exists() or path.is_symlink()]
    if existing and not overwrite:
        raise SystemExit(
            "benchmark fixtures already exist (use --overwrite-fixtures): "
            + ", ".join(str(path) for path in existing)
        )
    Image.new("RGB", (edge, edge), (37, 89, 143)).save(rgb, icc_profile=icc)
    Image.new("RGBA", (edge, edge), (37, 89, 143, 173)).save(rgba)
    Image.new("I;16", (edge, edge), 32768).save(sixteen, compression="tiff_deflate")
    return [path.resolve() for path in (rgb, rgba, sixteen)]


def _probe_backend(backend: str) -> ImageIoBackendProbe:
    if backend == "pillow":
        return ImageIoBackendProbe(
            backend="pillow",
            status="available",
            version=importlib.metadata.version("Pillow"),
        )
    try:
        import pyvips

        version = ".".join(str(pyvips.version(index)) for index in range(3))
    except (ImportError, OSError) as exc:
        return ImageIoBackendProbe(
            backend="libvips",
            status="unavailable",
            reason=f"pyvips/libvips unavailable: {type(exc).__name__}: {exc}",
        )
    return ImageIoBackendProbe(backend="libvips", status="available", version=version)


def _benchmark_case(
    backend: str,
    case_id: str,
    source: Path,
    work_root: Path,
    *,
    repeat: int,
    timeout: float,
) -> ImageIoCaseResult:
    metadata = inspect_image(source)
    samples: list[ImageIoSample] = []
    verification: dict[str, bool] | None = None
    for repetition in range(1, repeat + 1):
        output = work_root / f"{backend}-{case_id}-{repetition}.tif"
        try:
            payload, peak_rss = _spawn_worker(backend, source, output, timeout=timeout)
        except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
            return _failed_case(case_id, source, metadata, backend, str(exc))
        current_verification = dict(payload["verification"])
        if verification is not None and current_verification != verification:
            return _failed_case(
                case_id,
                source,
                metadata,
                backend,
                "transport verification changed between repetitions",
            )
        verification = current_verification
        samples.append(
            ImageIoSample(
                seconds=float(payload["seconds"]),
                peak_rss_bytes=peak_rss,
                output_bytes=int(payload["output_bytes"]),
                output_sha256=str(payload["output_sha256"]),
            )
        )
    assert verification is not None
    failed_checks = sorted(key for key, value in verification.items() if not value)
    if failed_checks:
        return _failed_case(
            case_id,
            source,
            metadata,
            backend,
            "transport parity failed: " + ", ".join(failed_checks),
        )
    return ImageIoCaseResult(
        **_case_identity(case_id, source, metadata, backend),
        status="succeeded",
        samples=samples,
        median_seconds=statistics.median(sample.seconds for sample in samples),
        max_peak_rss_bytes=max(sample.peak_rss_bytes for sample in samples),
        geometry_preserved=verification["geometry_preserved"],
        alpha_preserved=verification["alpha_preserved"],
        bit_depth_preserved=verification["bit_depth_preserved"],
        icc_preserved=verification["icc_preserved"],
    )


def _spawn_worker(
    backend: str,
    source: Path,
    output: Path,
    *,
    timeout: float,
) -> tuple[dict[str, Any], int]:
    process = subprocess.Popen(
        [
            sys.executable,
            str(Path(__file__).resolve()),
            "--worker",
            backend,
            "--worker-input",
            str(source),
            "--worker-output",
            str(output),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    monitored = psutil.Process(process.pid)
    deadline = time.monotonic() + timeout
    peak_rss = 0
    while process.poll() is None:
        if time.monotonic() >= deadline:
            process.kill()
            process.wait()
            raise subprocess.TimeoutExpired(process.args, timeout)
        try:
            processes = [monitored, *monitored.children(recursive=True)]
            peak_rss = max(
                peak_rss,
                sum(child.memory_info().rss for child in processes if child.is_running()),
            )
        except (psutil.Error, OSError):
            pass
        time.sleep(0.01)
    stdout, stderr = process.communicate()
    if process.returncode != 0:
        detail = stderr.strip()[-2000:] or stdout.strip()[-2000:] or "worker failed"
        raise RuntimeError(f"{backend} worker exited {process.returncode}: {detail}")
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{backend} worker returned invalid JSON") from exc
    return payload, peak_rss


def _run_worker(backend: str, source: Path, output: Path) -> dict[str, Any]:
    source_metadata = inspect_image(source)
    started = time.perf_counter()
    if backend == "pillow":
        with Image.open(source) as image:
            image.load()
            save_kwargs: dict[str, Any] = {"compression": "tiff_deflate"}
            icc = image.info.get("icc_profile")
            if icc:
                save_kwargs["icc_profile"] = icc
            image.save(output, format="TIFF", **save_kwargs)
    else:
        import pyvips

        image = pyvips.Image.new_from_file(str(source), access="sequential")
        image.tiffsave(str(output), compression="deflate")
    seconds = time.perf_counter() - started
    output_metadata = inspect_image(output)
    return {
        "seconds": seconds,
        "output_bytes": output.stat().st_size,
        "output_sha256": sha256_file(output),
        "verification": {
            "geometry_preserved": (source_metadata.width, source_metadata.height)
            == (output_metadata.width, output_metadata.height),
            "alpha_preserved": source_metadata.has_alpha == output_metadata.has_alpha,
            "bit_depth_preserved": source_metadata.bit_depth == output_metadata.bit_depth,
            "icc_preserved": source_metadata.icc_profile_sha256
            == output_metadata.icc_profile_sha256,
        },
    }


def _case_id(source: Path, index: int) -> str:
    slug = re.sub(r"[^a-z0-9_-]+", "-", source.stem.casefold()).strip("-") or "image"
    return f"{index:02d}-{slug}"


def _case_identity(case_id: str, source: Path, metadata: Any, backend: str) -> dict[str, Any]:
    return {
        "case_id": case_id,
        "input_sha256": sha256_file(source),
        "width": metadata.width,
        "height": metadata.height,
        "mode": metadata.mode,
        "bit_depth": metadata.bit_depth,
        "has_alpha": metadata.has_alpha,
        "icc_profile_sha256": metadata.icc_profile_sha256,
        "backend": backend,
    }


def _failed_case(
    case_id: str,
    source: Path,
    metadata: Any,
    backend: str,
    error: str,
) -> ImageIoCaseResult:
    return ImageIoCaseResult(
        **_case_identity(case_id, source, metadata, backend),
        status="failed",
        error=error,
    )


def _unavailable_case(
    case_id: str,
    source: Path,
    metadata: Any,
    backend: str,
    reason: str | None,
) -> ImageIoCaseResult:
    return ImageIoCaseResult(
        **_case_identity(case_id, source, metadata, backend),
        status="unavailable",
        error=reason or f"{backend} is unavailable",
    )


if __name__ == "__main__":
    main()
