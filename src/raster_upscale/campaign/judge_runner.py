"""Run automatic judges against one or more benchmark sessions."""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from raster_upscale.env import getenv
from raster_upscale.jobs.cancellation import CancellationToken
from raster_upscale.progress import ProgressCallback, ProgressTracker

KNOWN_JUDGES = (
    "lpips",
    "redgradation",
    "ocr",
    "annotation_ocr",  # OCR vs dataset annotation GT (FUNSD/XFUND)
    "roi",
    "face",
    "face_artifact",
    "scoreboard",
    "matrix_slice",  # post-process rank JSON into scale×JPEG tables
    "summary",  # one-page SUMMARY.md
)

_SCRIPT_DIR = Path(__file__).resolve().parents[3] / "scripts" / "metrics"


def _repo_root() -> Path:
    # src/raster_upscale/campaign/ -> repo root
    return Path(__file__).resolve().parents[3]


def run_judges(
    *,
    sessions: list[Path],
    output_directory: Path,
    judges: list[str],
    ocr_rois: bool = True,
    annotations_dir: Path | None = None,
    progress: ProgressCallback | None = None,
    operation_id: str | None = None,
    cancellation: CancellationToken | None = None,
) -> dict[str, Any]:
    """Execute selected rank scripts; return paths and exit codes."""
    if not sessions:
        raise ValueError("At least one session is required")
    requested_judges = list(dict.fromkeys(judges))
    unknown = [j for j in requested_judges if j not in KNOWN_JUDGES]
    if unknown:
        raise ValueError(f"Unknown judges: {unknown}; known={list(KNOWN_JUDGES)}")

    output_directory = output_directory.resolve()
    output_directory.mkdir(parents=True, exist_ok=True)
    results: dict[str, Any] = {"judges": {}, "output": str(output_directory)}
    progress_tracker = ProgressTracker(progress, operation_id=operation_id)
    progress_tracker.begin(
        "judges",
        total=len(requested_judges),
        unit="judges",
        message=f"Running {len(requested_judges)} automatic judges",
    )
    completed_judges = 0

    def mark_judge_complete(name: str) -> None:
        nonlocal completed_judges
        completed_judges += 1
        payload = results["judges"].get(name) or {}
        status = "succeeded" if payload.get("ok") else "failed"
        progress_tracker.update(completed_judges, message=f"{name}: {status}")

    python = sys.executable
    session_args: list[str] = []
    for path in sessions:
        session_args.extend(["--session", str(path.resolve())])

    def run_script(
        name: str,
        script: str,
        extra: list[str] | None = None,
        *,
        executable: str | None = None,
    ) -> dict[str, Any]:
        out = output_directory / name
        cmd = [
            executable or python,
            str(_SCRIPT_DIR / script),
            *session_args,
            "--output",
            str(out),
            *(extra or []),
        ]
        return _run_command(
            cmd,
            cwd=_repo_root(),
            output_directory=out,
            cancellation=cancellation,
        )

    post = {"scoreboard", "matrix_slice", "summary"}
    ordered = [j for j in requested_judges if j not in post]
    for judge in ordered:
        _check_cancellation(cancellation)
        if judge == "lpips":
            results["judges"]["lpips"] = run_script("lpips", "lpips_rank_sessions.py")
        elif judge == "redgradation":
            results["judges"]["redgradation"] = run_script(
                "redgradation", "redgradation_rank_sessions.py"
            )
        elif judge == "ocr":
            ocr_python = getenv("RASTER_UPSCALE_OCR_PYTHON") or python
            extra = ["--rois"] if ocr_rois else []
            results["judges"]["ocr"] = run_script(
                "ocr",
                "ocr_rank_sessions.py",
                extra,
                executable=ocr_python,
            )
        elif judge == "annotation_ocr":
            ocr_python = getenv("RASTER_UPSCALE_OCR_PYTHON") or python
            ann = annotations_dir
            if ann is None:
                env_ann = getenv("RASTER_UPSCALE_ANNOTATIONS")
                ann = Path(env_ann) if env_ann else None
            if ann is None or not ann.is_dir():
                results["judges"]["annotation_ocr"] = {
                    "ok": False,
                    "exit_code": 2,
                    "error": (
                        "annotation_ocr requires annotations_dir or "
                        "RASTER_UPSCALE_ANNOTATIONS pointing at source-annotations/"
                    ),
                    "output_dir": str(output_directory / "annotation-ocr"),
                }
            else:
                results["judges"]["annotation_ocr"] = run_script(
                    "annotation-ocr",
                    "annotation_ocr_rank_sessions.py",
                    ["--annotations", str(ann.resolve())],
                    executable=ocr_python,
                )
        elif judge == "roi":
            results["judges"]["roi"] = run_script(
                "roi",
                "roi_rank_sessions.py",
                [
                    "--lpips",
                    "--family",
                    "portrait",
                    "--family",
                    "deg-portrait",
                ],
            )
        elif judge == "face":
            results["judges"]["face"] = run_script(
                "face",
                "face_rank_sessions.py",
                ["--family", "portrait", "--family", "deg-portrait"],
            )
        elif judge == "face_artifact":
            results["judges"]["face_artifact"] = run_script(
                "face-artifact",
                "face_artifact_rank_sessions.py",
                ["--family", "portrait", "--family", "deg-portrait"],
            )
        mark_judge_complete(judge)
        _check_cancellation(cancellation)

    # Collect rank JSON paths once for scoreboard + matrix slice
    rank_reports: list[Path] = []
    seen_reports: set[str] = set()
    for payload in results["judges"].values():
        if not payload.get("ok"):
            continue
        out = Path(payload["output_dir"])
        if not out.is_dir():
            continue
        for match in sorted(out.glob("*.json")):
            if "rank" not in match.name:
                continue
            key = str(match)
            if key in seen_reports:
                continue
            seen_reports.add(key)
            rank_reports.append(match)

    if "scoreboard" in requested_judges:
        score_out = output_directory / "scoreboard"
        report_args: list[str] = []
        for path in rank_reports:
            report_args.extend(["--report", str(path)])
        cmd = [
            python,
            str(_SCRIPT_DIR / "lab_scoreboard.py"),
            *report_args,
            "--output",
            str(score_out),
        ]
        if not report_args:
            results["judges"]["scoreboard"] = {
                "ok": False,
                "exit_code": 2,
                "error": "No rank JSON reports to consolidate",
                "output_dir": str(score_out),
            }
        else:
            results["judges"]["scoreboard"] = _run_command(
                cmd,
                cwd=_repo_root(),
                output_directory=score_out,
                cancellation=cancellation,
            )
        mark_judge_complete("scoreboard")
        _check_cancellation(cancellation)

    if "matrix_slice" in requested_judges:
        slice_out = output_directory / "matrix-slice"
        report_args = []
        for path in rank_reports:
            report_args.extend(["--rank", str(path)])
        cmd = [
            python,
            str(_SCRIPT_DIR / "matrix_slice_report.py"),
            *report_args,
            "--full-view-only",
            "--output",
            str(slice_out),
        ]
        if not report_args:
            results["judges"]["matrix_slice"] = {
                "ok": False,
                "exit_code": 2,
                "error": "No rank JSON for matrix slice",
                "output_dir": str(slice_out),
            }
        else:
            results["judges"]["matrix_slice"] = _run_command(
                cmd,
                cwd=_repo_root(),
                output_directory=slice_out,
                cancellation=cancellation,
            )
        mark_judge_complete("matrix_slice")
        _check_cancellation(cancellation)

    if "summary" in requested_judges:
        _check_cancellation(cancellation)
        from raster_upscale.campaign.summary import write_campaign_summary

        try:
            summary_path = write_campaign_summary(
                output_directory,
                judge_results=results["judges"],
            )
            results["judges"]["summary"] = {
                "ok": True,
                "exit_code": 0,
                "output_dir": str(summary_path),
            }
        except Exception as exc:
            results["judges"]["summary"] = {
                "ok": False,
                "exit_code": 1,
                "error": f"{type(exc).__name__}: {exc}",
                "output_dir": str(output_directory / "SUMMARY.md"),
            }
        mark_judge_complete("summary")
        _check_cancellation(cancellation)

    results["all_ok"] = all(
        item.get("ok") for item in results["judges"].values() if item
    )
    return results


def _run_command(
    command: list[str],
    *,
    cwd: Path,
    output_directory: Path,
    cancellation: CancellationToken | None,
) -> dict[str, Any]:
    with (
        tempfile.TemporaryFile(mode="w+", encoding="utf-8") as stdout,
        tempfile.TemporaryFile(mode="w+", encoding="utf-8") as stderr,
    ):
        process = subprocess.Popen(
            command,
            cwd=str(cwd),
            stdout=stdout,
            stderr=stderr,
            text=True,
        )
        try:
            while process.poll() is None:
                _check_cancellation(cancellation)
                try:
                    process.wait(timeout=0.25)
                except subprocess.TimeoutExpired:
                    continue
        except BaseException:
            _terminate_process(process)
            raise
        stdout.seek(0)
        stderr.seek(0)
        stdout_tail = stdout.read()[-2000:]
        stderr_tail = stderr.read()[-2000:]
    return {
        "command": command,
        "exit_code": process.returncode,
        "output_dir": str(output_directory),
        "stdout_tail": stdout_tail,
        "stderr_tail": stderr_tail,
        "ok": process.returncode == 0,
    }


def _terminate_process(process: subprocess.Popen[str]) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def _check_cancellation(cancellation: CancellationToken | None) -> None:
    if cancellation is not None:
        cancellation.raise_if_requested()
