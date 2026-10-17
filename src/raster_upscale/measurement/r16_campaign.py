"""Reproducible preparation and explicitly approved execution of R16-04a.

This module is campaign tooling, not a new product engine or a CLI recommendation.
Preparation probes Python/Metal without loading weights. Execution is a separate
command verifying the SHA-256 of the frozen manifest under the owner's explicit
R16-04b assignment. It reuses existing cached assets and accepts no new licence.
"""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import platform
import shutil
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone  # Python 3.10 worker compatibility.
from pathlib import Path
from typing import Any

import numpy as np
import psutil  # type: ignore[import-untyped]  # Runtime dependency has no bundled stubs.
from PIL import Image, ImageCms, ImageDraw, ImageFont

from raster_upscale import __version__
from raster_upscale.color.icc import freeze_icc_creation_datetime
from raster_upscale.corpus.repository import load_corpus, save_corpus, validate_corpus_files
from raster_upscale.corpus.schema import CorpusCase, CorpusManifest
from raster_upscale.image.io import sha256_file
from raster_upscale.measurement.campaign import (
    CampaignInterference,
    macos_pressure_level,
    run_timed_process,
)
from raster_upscale.network import https_context
from raster_upscale.runtimes.seedvr2 import status as managed_status
from raster_upscale.storage import write_json_atomic

RUNTIME_ACCEPTED = "b9a785c2574a839d2f4c982878b0a34b2126389cdfad2a378e3bea98d6b3c6a9"
WEIGHTS = [
    (
        "seedvr2_ema_3b_fp16.safetensors",
        6783018808,
        "2fd0e03a3dad24e07086750360727ca437de4ecd456f769856e960ae93e2b304",
    ),
    (
        "ema_vae_fp16.safetensors",
        501324814,
        "20678548f420d98d26f11442d3528f8b8c94e57ee046ef93dbb7633da8612ca1",
    ),
]
LICENSE_URL = "https://raw.githubusercontent.com/ByteDance-Seed/SeedVR/main/LICENSE"


def _foreign_inference_pids() -> list[int]:
    owned = {os.getpid()}
    owned.update(child.pid for child in psutil.Process().children(recursive=True))
    markers = (
        "raster_upscale.workers.mflux_seedvr2_persistent",
        "raster_upscale.workers.sesqui",
        "raster_upscale.workers.pisasr",
    )
    matches = []
    for process in psutil.process_iter(["pid", "cmdline"]):
        try:
            if process.pid not in owned and any(
                marker in argument
                for argument in (process.info["cmdline"] or [])
                for marker in markers
            ):
                matches.append(process.pid)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return matches


def _campaign_pressure() -> int:
    foreign = _foreign_inference_pids()
    if foreign:
        raise CampaignInterference(foreign)
    return macos_pressure_level()


def build_corpus(directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=False)
    rng = np.random.default_rng(42)
    x = np.arange(4096, dtype=np.uint16)
    pixels = np.empty((4096, 4096, 3), dtype=np.uint8)
    pixels[:, :, 0] = (x // 16)[None, :]
    pixels[:, :, 1] = (x // 16)[:, None]
    pixels[:, :, 2] = rng.integers(0, 256, (4096, 4096), dtype=np.uint8)
    master = Image.fromarray(pixels)
    draw = ImageDraw.Draw(master)
    font = ImageFont.load_default(size=96)
    if not isinstance(font, ImageFont.FreeTypeFont):
        raise ValueError("la mire R16 exige la police FreeType embarquée de Pillow")
    draw.rectangle((128, 128, 3968, 640), fill=(245, 245, 245))
    draw.text((180, 180), "Raster R16 0123456789 AaBb / 42", font=font, fill=(16, 16, 16))
    for step in range(1, 17):
        y = 720 + step * 150
        for offset in range(0, 1024, step * 2):
            draw.line((128 + offset, y, 128 + offset, y + 100), fill=(255, 255, 255), width=step)
    profile = freeze_icc_creation_datetime(
        ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    )
    (directory / "sRGB.icc").write_bytes(profile)
    master.save(directory / "master-4096.png", icc_profile=profile)
    cases = []
    for target in (1024, 2048, 4096):
        source = target // 2
        input_path = directory / f"input-{source}.png"
        reference_path = directory / f"reference-{target}.png"
        master.resize((source, source), Image.Resampling.LANCZOS).save(
            input_path, icc_profile=profile
        )
        master.resize((target, target), Image.Resampling.LANCZOS).save(
            reference_path, icc_profile=profile
        )
        cases.append(
            CorpusCase(
                id=f"r16-output-{target}",
                family="synthetic-performance",
                title=f"R16 sortie {target}",
                description="Mire RGB 8 bits synthétique, sans alpha ni image personnelle ; aucune conclusion de qualité.",
                seed=42,
                reference_path=reference_path.name,
                input_path=input_path.name,
                reference_sha256=sha256_file(reference_path),
                input_sha256=sha256_file(input_path),
                reference_width=target,
                reference_height=target,
                input_width=source,
                input_height=source,
                expected_scale=2.0,
                recipe_id="r16-seed42-master4096-lanczos",
                tags=["performance-only", "synthetic", "rgb8"],
            )
        )
    manifest = CorpusManifest(
        id="r16-performance-seed42",
        title="R16 performance locale 1K/2K/4K",
        created_at=datetime(2026, 10, 16, tzinfo=timezone.utc),  # noqa: UP017
        generator_version=__version__,
        seed=42,
        cases_per_family=3,
        families=["synthetic-performance"],
        cases=cases,
    )
    path = directory / "corpus.json"
    save_corpus(path, manifest)
    errors = validate_corpus_files(path, manifest)
    if errors:
        raise ValueError("\n".join(errors))
    write_json_atomic(
        directory / "generation.json",
        {
            "font": font.getname(),
            "font_size": 96,
            "icc_sha256": sha256_file(directory / "sRGB.icc"),
            "method": "R16 seed 42; master RGB8 4096; each source and reference independently resized from master",
            "manifest_timestamp_basis": "Protocol anchor 2026-10-16 for reproducible corpus hashes; actual preparation time is in campaign.json.",
        },
    )
    return path


def _git(root: Path, *arguments: str) -> str:
    return subprocess.check_output(["git", *arguments], cwd=root, text=True).strip()


def _command(*arguments: str) -> str:
    return subprocess.check_output(list(arguments), text=True, timeout=180).strip()


def _weights(root: Path) -> list[dict[str, Any]]:
    entries = []
    for name, size, expected in WEIGHTS:
        path = root / name
        if not path.is_file() or path.stat().st_size != size or sha256_file(path) != expected:
            raise ValueError(f"poids absent ou différent du verrou : {name}")
        receipt = path.with_name(path.name + ".receipt.json")
        entries.append(
            {
                "path": str(path),
                "bytes": size,
                "sha256": expected,
                "receipt_sha256": sha256_file(receipt),
                "license": "Apache-2.0",
                "hf_revision": "09ced71023636e9bc8cdf9cdecfb2625d1e691e8",
            }
        )
    return entries


def _runtime(root: Path) -> dict[str, Any]:
    active = json.loads((root / "active.json").read_text())
    if active["license_set_sha256"] != RUNTIME_ACCEPTED:
        raise ValueError("le dossier runtime installé n’est plus celui accepté en R16-03b")
    status = managed_status(root)
    if status["runtime_ready"] is not True:
        raise ValueError("runtime géré non prêt")
    python = str(status["python"])
    probe = json.loads(_command(python, "-I", "-m", "raster_upscale.runtimes.seedvr2_probe"))
    if not probe.get("ready_without_model_load"):
        raise ValueError("sonde Python/MLX/Metal refusée")
    return {
        "root": str(root),
        "python": python,
        "active": active,
        "active_sha256": sha256_file(root / "active.json"),
        "probe_without_weights": probe,
    }


def cases(corpus: Path, output: Path) -> list[dict[str, Any]]:
    entries = []
    for size, seed_budget in ((1024, 900), (2048, 1800), (4096, 3600)):
        for model, device, dtype, budget in (
            ("lanczos", "cpu", "uint8", 120),
            ("mflux-seedvr2-3b", "mlx", "fp16", seed_budget),
        ):
            identifier = f"output-{size}-{model}"
            argv = [
                sys.executable,
                "-m",
                "raster_upscale",
                "benchmark",
                "measure",
                "--corpus",
                str(corpus),
                "--case",
                f"r16-output-{size}",
                "--model",
                model,
                "--device",
                device,
                "--dtype",
                dtype,
                "--seed",
                "42",
                "--warmup",
                "1",
                "--repeats",
                "3",
                "--output-root",
                str(output / "measurements" / identifier),
                "--json",
            ]
            if model != "lanczos":
                argv += [
                    "--param",
                    "quantize_bits=8",
                    "--param",
                    "softness=0.0",
                    "--param",
                    "mlx_cache_limit_gb=0",
                ]
            entries.append(
                {
                    "id": identifier,
                    "model": model,
                    "output_size": size,
                    "budget_seconds": budget,
                    "argv": argv,
                }
            )
    return entries


def prepare(repository: Path, directory: Path) -> Path:
    if _git(repository, "status", "--porcelain"):
        raise ValueError("commiter le code avant de figer la campagne")
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        raise ValueError("cette campagne R16 est réservée à l’hôte Mac arm64 déclaré")
    if _foreign_inference_pids():
        raise ValueError(
            "un autre worker d’inférence du Lab est actif ; ne pas le déplacer ni l’arrêter"
        )
    directory.mkdir(parents=True, exist_ok=False)
    runtime_root = (
        Path.home()
        / "Library/Application Support/dev.wocfr.raster-upscale-evidence/runtimes/seedvr2-v1"
    )
    weights_root = Path.home() / "Library/Caches/Raster_Upscale/models/mflux-seedvr2-3b"
    runtime = _runtime(runtime_root)
    weights = _weights(weights_root)
    corpus = build_corpus(directory / "corpus")
    doctor = json.loads(_command(sys.executable, "-m", "raster_upscale", "doctor", "--json"))
    write_json_atomic(directory / "doctor.json", doctor)
    with urllib.request.urlopen(LICENSE_URL, timeout=30, context=https_context()) as response:
        license_text = response.read(1024 * 1024)
    if b"Apache License" not in license_text or b"Version 2.0" not in license_text:
        raise ValueError("notice des poids différente d’Apache-2.0 ; revue requise")
    (directory / "LICENCE_POIDS.txt").write_bytes(license_text)
    ram = int(_command("/usr/sbin/sysctl", "-n", "hw.memsize"))
    manifest: dict[str, Any] = {
        "schema_version": 1,
        "campaign": "R16-04b-initiale",
        "prepared_at_utc": datetime.now(timezone.utc).isoformat(),  # noqa: UP017
        "source_commit": _git(repository, "rev-parse", "HEAD"),
        "repository": str(repository),
        "protocol_sha256": sha256_file(repository / "docs/r16/R16-04a-protocole-perf.md"),
        "corpus": str(corpus),
        "corpus_sha256": sha256_file(corpus),
        "runtime": runtime,
        "weights": weights,
        "weight_license": {
            "url": LICENSE_URL,
            "file": "LICENCE_POIDS.txt",
            "sha256": sha256_file(directory / "LICENCE_POIDS.txt"),
        },
        "doctor_sha256": sha256_file(directory / "doctor.json"),
        "host": {
            "platform": platform.platform(),
            "os_build": _command("/usr/bin/sw_vers", "-buildVersion"),
            "architecture": platform.machine(),
            "model": _command("/usr/sbin/sysctl", "-n", "hw.model"),
            "cpu": _command("/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string"),
            "ram_bytes": ram,
            "power": _command("/usr/bin/pmset", "-g", "batt"),
            "pressure_dispatch_mask": macos_pressure_level(),
            "free_disk_bytes": shutil.disk_usage(directory).free,
            "load_average": os.getloadavg(),
            "isolation": "Hôte partagé, autres charges non contrôlées ; aucune garantie de latence ni attribution à un GPU RTX.",
        },
        "environment_overrides": {
            "RASTER_UPSCALE_MFLUX_PYTHON": runtime["python"],
            "RASTER_UPSCALE_MFLUX_MODEL_PATH": str(weights_root),
            "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            "HF_HUB_DISABLE_TELEMETRY": "1",
        },
        "memory_interval_seconds": 0.1,
        "rss_limit_bytes": ram * 80 // 100,
        "total_process_budget_seconds": 6660,
        "maximum_inferences": 30,
        "p95_publication": "non estimé",
        "cases": cases(corpus, directory),
    }
    path = directory / "campaign.json"
    write_json_atomic(path, manifest)
    (directory / "CADRE_CAMPAGNE.md").write_text(
        "# Campagne R16-04b préparée\n\n"
        f"Manifeste : `{sha256_file(path)}`. Code : `{manifest['source_commit']}`.\n\n"
        "Les deux poids locaux SeedVR2/VAE sont présents et vérifiés (7 284 343 622 octets). "
        "Leur licence Apache-2.0 figure dans LICENCE_POIDS.txt ; sa source et son empreinte sont dans campaign.json. "
        "Le runtime reste celui déjà accepté et installé. Aucun téléchargement de poids ni réinstallation.\n\n"
        "L’étape suivante charge les poids pour une seule inférence à la fois : au maximum trente passages, "
        "six combinaisons, plafonds 120 s par cas Lanczos et 900/1 800/3 600 s pour SeedVR2 1K/2K/4K, "
        "6 660 s de processus au total. Nettoyage des seuls processus de la tentative après un arrêt. "
        "Arrêt au RSS de l’arbre > 80 % de RAM trois fois, pression macOS critique ou refus du worker ; "
        "pas de taille SeedVR2 supérieure après échec. Hôte partagé, résultats descriptifs, aucun p95 publié.\n\n"
        "La reprise des lots Grok demandée par le propriétaire le 17 octobre couvre les mesures IA "
        "prévues en R16-04b et leurs plafonds préenregistrés. Les assets sont déjà dans le cache et leur "
        "licence est déclarée résolue dans le catalogue ; aucune nouvelle acquisition ni acceptation "
        "de licence n’est effectuée. Toute acquisition différente ou modification de licence reste "
        "un geste du propriétaire. La commande run vérifie l’empreinte de ce manifeste figé.\n"
    )
    return path


def verify_ready_manifest(manifest: dict[str, Any]) -> None:
    repository = Path(manifest["repository"])
    if _git(repository, "rev-parse", "HEAD") != manifest["source_commit"] or _git(
        repository, "status", "--porcelain"
    ):
        raise ValueError("révision ou arbre modifié après préparation")
    if (
        sha256_file(repository / "docs/r16/R16-04a-protocole-perf.md")
        != manifest["protocol_sha256"]
        or sha256_file(Path(manifest["corpus"])) != manifest["corpus_sha256"]
    ):
        raise ValueError("protocole ou corpus modifié")
    corpus_path = Path(manifest["corpus"])
    errors = validate_corpus_files(corpus_path, load_corpus(corpus_path))
    if errors:
        raise ValueError("\n".join(errors))
    if (
        _weights(Path(manifest["environment_overrides"]["RASTER_UPSCALE_MFLUX_MODEL_PATH"]))
        != manifest["weights"]
    ):
        raise ValueError("identité des poids modifiée")
    if (
        _runtime(Path(manifest["runtime"]["root"]))["active_sha256"]
        != manifest["runtime"]["active_sha256"]
    ):
        raise ValueError("runtime modifié")
    if "AC Power" not in _command("/usr/bin/pmset", "-g", "batt"):
        raise ValueError("alimentation secteur requise")
    if (
        platform.machine() != manifest["host"]["architecture"]
        or int(_command("/usr/sbin/sysctl", "-n", "hw.memsize")) != manifest["host"]["ram_bytes"]
        or _command("/usr/bin/sw_vers", "-buildVersion") != manifest["host"]["os_build"]
        or _command("/usr/sbin/sysctl", "-n", "hw.model") != manifest["host"]["model"]
    ):
        raise ValueError("identité de l’hôte modifiée")


def run(path: Path, expected_hash: str) -> None:
    if sha256_file(path) != expected_hash:
        raise ValueError("manifeste différent du verrou préparé")
    manifest = json.loads(path.read_text())
    verify_ready_manifest(manifest)
    repository = Path(manifest["repository"])
    output = path.parent
    results_path = output / "campaign-results.json"
    with (output / "campaign.lock").open("a") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        if results_path.exists():
            raise FileExistsError("une tentative existe ; aucune relance automatique")
        environment = {
            key: value
            for key, value in os.environ.items()
            if key in {"PATH", "HOME", "TMPDIR", "LANG", "LC_ALL"}
        }
        environment.update(manifest["environment_overrides"])
        results: dict[str, Any] = {
            "schema_version": 1,
            "manifest_sha256": expected_hash,
            "status": "running",
            "rows": [],
        }
        write_json_atomic(results_path, results)
        started = time.monotonic()
        stop_seedvr2 = False
        try:
            for case in manifest["cases"]:
                if _foreign_inference_pids():
                    raise RuntimeError(
                        "autre worker d’inférence détecté ; campagne interrompue sans le toucher"
                    )
                remaining = 6660 - (time.monotonic() - started)
                if stop_seedvr2 and case["model"] != "lanczos":
                    row = {"id": case["id"], "status": "not_executed_after_seedvr2_stop"}
                elif remaining <= 0:
                    row = {"id": case["id"], "status": "not_executed_total_budget"}
                else:
                    write_json_atomic(
                        output / "contexts" / f"{case['id']}.json",
                        {
                            "at_utc": datetime.now(timezone.utc).isoformat(),  # noqa: UP017
                            "load_average": os.getloadavg(),
                            "free_disk_bytes": shutil.disk_usage(output).free,
                            "power": _command("/usr/bin/pmset", "-g", "batt"),
                            "pressure_dispatch_mask": macos_pressure_level(),
                        },
                    )
                    row = run_timed_process(
                        argv=case["argv"],
                        environment=environment,
                        working_directory=repository,
                        output_directory=output / "processes" / case["id"],
                        budget_seconds=min(case["budget_seconds"], remaining),
                        rss_limit_bytes=manifest["rss_limit_bytes"],
                        pressure_reader=_campaign_pressure,
                    )
                    row["id"] = case["id"]
                    if row["status"] != "succeeded" and case["model"] != "lanczos":
                        stop_seedvr2 = True
                results["rows"].append(row)
                write_json_atomic(results_path, results)
            results["status"] = "completed_with_all_attempts_preserved"
        except BaseException as exc:
            results["status"] = (
                "environment_perturbed"
                if isinstance(exc, CampaignInterference)
                else "owner_or_campaign_interrupted"
            )
            results["error"] = f"{type(exc).__name__}: {exc}"
            recorded = {row["id"] for row in results["rows"]}
            for case in manifest["cases"]:
                if case["id"] not in recorded:
                    results["rows"].append(
                        {"id": case["id"], "status": "not_completed_after_campaign_stop"}
                    )
            raise
        finally:
            results["wall_seconds"] = time.monotonic() - started
            write_json_atomic(results_path, results)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    preparation = sub.add_parser("prepare")
    preparation.add_argument("--repository", type=Path, required=True)
    preparation.add_argument("--output-root", type=Path, required=True)
    execution = sub.add_parser("run")
    execution.add_argument("--manifest", type=Path, required=True)
    execution.add_argument("--expected-manifest-sha256", required=True)
    args = parser.parse_args()
    if args.action == "prepare":
        path = prepare(args.repository.resolve(), args.output_root.resolve())
        print(
            json.dumps(
                {"manifest": str(path), "sha256": sha256_file(path), "model_weights_loaded": False}
            )
        )
    else:
        run(args.manifest.resolve(), args.expected_manifest_sha256)


if __name__ == "__main__":
    main()
