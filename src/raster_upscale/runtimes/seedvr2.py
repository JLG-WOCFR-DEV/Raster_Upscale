"""Installation transactionnelle du runtime SeedVR2, distincte des poids."""

from __future__ import annotations

import email.policy
import hashlib
import json
import os
import platform
import re
import shutil
import signal
import subprocess
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from datetime import UTC, datetime
from email.parser import BytesParser
from pathlib import Path, PurePosixPath
from typing import Any

from raster_upscale.network import https_context
from raster_upscale.storage import write_json_atomic

MAX_RUNTIME_DOWNLOAD = 1024**3
MAX_UNPACKED_BYTES = 4 * 1024**3
MAX_NOTICE_BYTES = 8 * 1024**2
MAX_INTEGRITY_BYTES = 8 * 1024**2
SPACE_RESERVE = 2 * 1024**3
_HASH = re.compile(r"^[0-9a-f]{64}$")
_INSTANCE = re.compile(r"^seedvr2-[0-9a-f]{32}$")
RUNTIME_ID = "seedvr2-mflux-0.18.0-py312-macos-arm64"
Progress = Callable[[str, int, int, str], None]


class RuntimeInstallError(RuntimeError):
    pass


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024**2):
            value.update(block)
    return value.hexdigest()


def _json_digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def read_object(path: Path, limit: int = 2 * 1024**2) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > limit:
        raise RuntimeInstallError(
            "document runtime absent, trop volumineux ou remplacé par un lien"
        )
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeError, ValueError) as error:
        raise RuntimeInstallError("document runtime JSON invalide") from error
    if not isinstance(value, dict):
        raise RuntimeInstallError("objet JSON runtime requis")
    return value


def load_recipe(path: Path) -> dict[str, Any]:
    value = read_object(path)
    if value.get("schema_version") != 1 or value.get("id") != RUNTIME_ID:
        raise RuntimeInstallError("contrat runtime inconnu")
    minimum = value.get("minimum_macos")
    if (
        not isinstance(minimum, list)
        or len(minimum) != 2
        or any(type(v) is not int or v < 0 for v in minimum)
        or minimum < [14, 0]
    ):
        raise RuntimeInstallError("compatibilité macOS runtime invalide")
    artifacts = value.get("artifacts")
    if not isinstance(artifacts, list) or not 2 <= len(artifacts) <= 150:
        raise RuntimeInstallError("liste des archives runtime invalide")
    names: set[str] = set()
    for artifact in artifacts:
        if not isinstance(artifact, dict):
            raise RuntimeInstallError("archive runtime invalide")
        filename = artifact.get("filename", "")
        if (
            not isinstance(filename, str)
            or not filename
            or Path(filename).name != filename
            or filename in names
            or "\\" in filename
        ):
            raise RuntimeInstallError("nom d’archive runtime invalide")
        names.add(filename)
        if not isinstance(artifact.get("sha256"), str) or not _HASH.fullmatch(artifact["sha256"]):
            raise RuntimeInstallError("empreinte runtime absente ou invalide")
        size = artifact.get("size_bytes")
        if (
            isinstance(size, bool)
            or not isinstance(size, int)
            or not 0 < size <= MAX_RUNTIME_DOWNLOAD
        ):
            raise RuntimeInstallError("taille d’archive runtime invalide")
        if not isinstance(artifact.get("url"), str):
            raise RuntimeInstallError("source runtime invalide")
        source = urllib.parse.urlsplit(artifact["url"])
        if (
            source.scheme != "https"
            or source.username
            or source.password
            or source.hostname not in {"github.com", "files.pythonhosted.org"}
        ):
            raise RuntimeInstallError("une source HTTPS publique est requise")
        if not isinstance(artifact.get("kind"), str) or artifact["kind"] not in {"python", "wheel"}:
            raise RuntimeInstallError("type d’archive runtime inconnu")
        if not all(
            isinstance(artifact.get(key), str)
            and re.fullmatch(r"[a-zA-Z0-9_.+-]{1,128}", artifact[key])
            for key in ("name", "version")
        ):
            raise RuntimeInstallError("nom ou version runtime invalide")
        if artifact["kind"] == "python" and (
            artifact["name"] != "cpython"
            or artifact["version"] != "3.12.13"
            or not filename.endswith(".tar.gz")
        ):
            raise RuntimeInstallError("distribution Python hors contrat")
        if artifact["kind"] == "wheel" and not filename.endswith(".whl"):
            raise RuntimeInstallError("roue binaire requise")
        supplemental_documents(artifact)
    if (
        sum(a["kind"] == "python" for a in artifacts) != 1
        or sum(a["size_bytes"] for a in artifacts) > MAX_RUNTIME_DOWNLOAD
    ):
        raise RuntimeInstallError("budget de téléchargement runtime dépassé ou Python ambigu")
    return value


def compatible_host(recipe: dict[str, Any]) -> None:
    current = platform.mac_ver()[0].split(".")
    minimum = tuple(recipe["minimum_macos"])
    version = tuple(int(part) for part in current[:2]) if current[0].isdigit() else (0, 0)
    if platform.system() != "Darwin" or platform.machine().lower() != "arm64" or version < minimum:
        raise RuntimeInstallError(
            f"SeedVR2 demande macOS {'.'.join(map(str, minimum))} ou plus récent, en arm64 natif"
        )


def _root(path: Path, *, create: bool) -> Path:
    if not path.is_absolute() or path.is_symlink():
        raise RuntimeInstallError("le runtime géré demande une racine absolue sans lien symbolique")
    if create:
        path.mkdir(parents=True, exist_ok=True)
    resolved = path.resolve()
    for name in ("cache", "instances"):
        child = resolved / name
        if child.is_symlink():
            raise RuntimeInstallError("sous-dossier runtime remplacé par un lien symbolique")
        if create:
            child.mkdir(exist_ok=True)
    return resolved


@contextmanager
def operation_lock(root: Path) -> Iterator[None]:
    import fcntl

    lock = root / "operation.lock"
    if lock.is_symlink():
        raise RuntimeInstallError("verrou runtime invalide")
    descriptor = os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeInstallError(
                "runtime occupé par une installation ou une inférence ; réessaie après sa fin"
            ) from error
        yield
    finally:
        os.close(descriptor)


def _check_space(root: Path, required: int) -> None:
    if shutil.disk_usage(root).free < required + SPACE_RESERVE:
        raise RuntimeInstallError(
            f"espace insuffisant : {required + SPACE_RESERVE} octets libres requis sur le volume du runtime"
        )


def _verify(path: Path, artifact: dict[str, Any]) -> bool:
    return (
        path.is_file()
        and not path.is_symlink()
        and path.stat().st_size == artifact["size_bytes"]
        and digest(path) == artifact["sha256"]
    )


class _HTTPSRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self, req: urllib.request.Request, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> urllib.request.Request | None:
        if urllib.parse.urlsplit(newurl).scheme != "https":
            raise RuntimeInstallError("redirection runtime hors HTTPS refusée")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def open_download(request: urllib.request.Request, *, timeout: int) -> Any:
    return urllib.request.build_opener(
        _HTTPSRedirectHandler(), urllib.request.HTTPSHandler(context=https_context())
    ).open(request, timeout=timeout)


def fetch_artifact(root: Path, artifact: dict[str, Any], progress: Progress) -> Path:
    destination = root / "cache" / str(artifact["filename"])
    if _verify(destination, artifact):
        progress("download", artifact["size_bytes"], artifact["size_bytes"], artifact["filename"])
        return destination
    if destination.exists() or destination.is_symlink():
        raise RuntimeInstallError(
            "archive en cache corrompue ; retirer le cache géré concerné puis reprendre"
        )
    partial = destination.with_name(destination.name + ".part")
    receipt = partial.with_name(partial.name + ".json")
    offset, etag = 0, None
    if partial.exists() or partial.is_symlink() or receipt.exists() or receipt.is_symlink():
        try:
            previous = read_object(receipt, 16 * 1024)
            if (
                partial.is_symlink()
                or not partial.is_file()
                or previous["artifact_sha256"] != artifact["sha256"]
                or previous["url"] != artifact["url"]
                or previous["prefix_sha256"] != digest(partial)
            ):
                raise ValueError("identité du téléchargement partiel différente")
            offset = partial.stat().st_size
            if offset >= artifact["size_bytes"]:
                raise ValueError("taille partielle invalide")
            etag = previous.get("etag")
        except (OSError, ValueError, KeyError, TypeError, RuntimeInstallError):
            partial.unlink(missing_ok=True)
            receipt.unlink(missing_ok=True)
            offset = 0
    _check_space(root, artifact["size_bytes"] - offset)
    headers = {"User-Agent": "Raster-Upscale/runtime-installer-v1"}
    if offset:
        headers["Range"] = f"bytes={offset}-"
        if etag:
            headers["If-Range"] = etag
    try:
        with open_download(
            urllib.request.Request(artifact["url"], headers=headers), timeout=15
        ) as response:
            if urllib.parse.urlsplit(response.geturl()).scheme != "https":
                raise RuntimeInstallError("redirection runtime hors HTTPS refusée")
            if offset and response.status != 206:
                offset = 0
            elif offset:
                content_range = re.fullmatch(
                    r"bytes ([0-9]+)-([0-9]+)/([0-9]+)", response.headers.get("Content-Range", "")
                )
                if content_range is None or tuple(map(int, content_range.groups())) != (
                    offset,
                    artifact["size_bytes"] - 1,
                    artifact["size_bytes"],
                ):
                    raise RuntimeInstallError("réponse de reprise runtime incohérente")
            etag = response.headers.get("ETag") or etag
            received = offset
            with partial.open("ab" if offset else "wb") as target:
                while block := response.read(1024**2):
                    received += len(block)
                    if received > artifact["size_bytes"]:
                        raise RuntimeInstallError(
                            "archive runtime plus volumineuse que sa déclaration"
                        )
                    target.write(block)
                    progress("download", received, artifact["size_bytes"], artifact["filename"])
                target.flush()
                os.fsync(target.fileno())
    except RuntimeInstallError:
        partial.unlink(missing_ok=True)
        receipt.unlink(missing_ok=True)
        raise
    except BaseException:
        if partial.is_file() and not partial.is_symlink():
            write_json_atomic(
                receipt,
                {
                    "artifact_sha256": artifact["sha256"],
                    "url": artifact["url"],
                    "etag": etag,
                    "prefix_sha256": digest(partial),
                },
            )
        raise
    if partial.stat().st_size < artifact["size_bytes"]:
        write_json_atomic(
            receipt,
            {
                "artifact_sha256": artifact["sha256"],
                "url": artifact["url"],
                "etag": etag,
                "prefix_sha256": digest(partial),
            },
        )
        raise RuntimeInstallError("téléchargement runtime incomplet ; reprendre la préparation")
    if not _verify(partial, artifact):
        partial.unlink(missing_ok=True)
        receipt.unlink(missing_ok=True)
        raise RuntimeInstallError("taille ou SHA-256 runtime invalide")
    os.replace(partial, destination)
    receipt.unlink(missing_ok=True)
    return destination


def _notice_path(name: str) -> bool:
    parts = PurePosixPath(name).parts
    return any(part.lower() in {"licenses", "licences"} for part in parts) or bool(
        re.search(r"(^|/)(license|licence|notice|copying|copyright)([^/]*)$", name, re.I)
    )


def supplemental_documents(artifact: dict[str, Any]) -> list[dict[str, str]]:
    supplement = artifact.get("supplemental_notices")
    if supplement is None:
        return []
    if (
        not isinstance(supplement, dict)
        or not isinstance(supplement.get("source_url"), str)
        or urllib.parse.urlsplit(supplement["source_url"]).hostname != "files.pythonhosted.org"
        or urllib.parse.urlsplit(supplement["source_url"]).scheme != "https"
        or not isinstance(supplement.get("source_sha256"), str)
        or not _HASH.fullmatch(supplement["source_sha256"])
    ):
        raise RuntimeInstallError("provenance des notices complémentaires invalide")
    documents = supplement.get("documents")
    if not isinstance(documents, list) or not 1 <= len(documents) <= 500:
        raise RuntimeInstallError("notices complémentaires absentes")
    result = []
    for document in documents:
        if (
            not isinstance(document, dict)
            or not isinstance(document.get("path"), str)
            or not isinstance(document.get("text"), str)
            or len(document["text"]) < 100
        ):
            raise RuntimeInstallError("texte de notice complémentaire invalide")
        result.append(
            {
                "path": supplement["source_url"] + "#" + document["path"],
                "source_sha256": supplement["source_sha256"],
                "text": document["text"],
            }
        )
    if len(json.dumps(result).encode()) > MAX_NOTICE_BYTES:
        raise RuntimeInstallError("notices complémentaires trop volumineuses")
    return result


def archive_facts(
    path: Path, kind: str, additional: list[dict[str, str]] | None = None
) -> tuple[int, list[dict[str, str]]]:
    notices: list[dict[str, str]] = list(additional or [])
    total, notice_bytes = 0, 0
    if kind == "wheel":
        with zipfile.ZipFile(path) as archive:
            if len(archive.infolist()) > 100_000:
                raise RuntimeInstallError("trop de fichiers dans une roue runtime")
            for member in archive.infolist():
                total += member.file_size
                if _notice_path(member.filename) and not member.is_dir():
                    notice_bytes += member.file_size
                    if notice_bytes > MAX_NOTICE_BYTES:
                        raise RuntimeInstallError("notices runtime trop volumineuses")
                    text = archive.read(member).decode("utf-8", errors="replace")
                    notices.append({"path": member.filename, "text": text})
            if not notices:
                # Some wheels (including MFLUX 0.18) embed the complete notice
                # in the standard License metadata field instead of LICENSE.
                metadata_paths = [
                    p
                    for p in archive.namelist()
                    if p.endswith(".dist-info/METADATA") and p.count("/") == 1
                ]
                if (
                    len(metadata_paths) == 1
                    and archive.getinfo(metadata_paths[0]).file_size <= MAX_NOTICE_BYTES
                ):
                    metadata = BytesParser(policy=email.policy.compat32).parsebytes(
                        archive.read(metadata_paths[0])
                    )
                    embedded = str(metadata.get("License", "")).strip()
                    if "\n" in embedded and len(embedded) > 100:
                        notices.append({"path": metadata_paths[0] + "#License", "text": embedded})
    else:
        with tarfile.open(path) as archive:
            members = archive.getmembers()
            if len(members) > 100_000:
                raise RuntimeInstallError("trop de fichiers dans l’archive Python")
            for tar_member in members:
                total += max(tar_member.size, 0)
                if _notice_path(tar_member.name) and tar_member.isfile():
                    notice_bytes += tar_member.size
                    if notice_bytes > MAX_NOTICE_BYTES:
                        raise RuntimeInstallError("notices Python trop volumineuses")
                    stream = archive.extractfile(tar_member)
                    if stream is not None:
                        notices.append(
                            {
                                "path": tar_member.name,
                                "text": stream.read().decode("utf-8", errors="replace"),
                            }
                        )
    if total > MAX_UNPACKED_BYTES or not notices:
        raise RuntimeInstallError("archive trop volumineuse ou notices de licence absentes")
    return total, notices


def _wheel_identity(path: Path) -> tuple[str, str]:
    with zipfile.ZipFile(path) as archive:
        metadata_paths = [
            p for p in archive.namelist() if p.endswith(".dist-info/METADATA") and p.count("/") == 1
        ]
        if (
            len(metadata_paths) != 1
            or archive.getinfo(metadata_paths[0]).file_size > MAX_NOTICE_BYTES
        ):
            raise RuntimeInstallError("métadonnées de roue absentes ou ambiguës")
        metadata = BytesParser(policy=email.policy.default).parsebytes(
            archive.read(metadata_paths[0])
        )
        return re.sub(r"[-_.]+", "-", str(metadata["Name"])).lower(), str(metadata["Version"])


def payload_wheel(payload: Path) -> tuple[Path, dict[str, Any]]:
    receipt = read_object(payload / "payload.json", 16 * 1024)
    artifact = receipt.get("core_wheel")
    if not isinstance(artifact, dict):
        raise RuntimeInstallError("roue embarquée du cœur non décrite")
    filename = artifact.get("filename")
    if (
        not isinstance(filename, str)
        or Path(filename).name != filename
        or "\\" in filename
        or not filename.endswith(".whl")
        or not isinstance(artifact.get("sha256"), str)
        or not _HASH.fullmatch(artifact["sha256"])
        or type(artifact.get("size_bytes")) is not int
    ):
        raise RuntimeInstallError("identité de la roue du cœur invalide")
    wheel = payload / filename
    if not _verify(wheel, artifact):
        raise RuntimeInstallError(
            "roue embarquée du cœur absente ou corrompue ; reconstruire l’app"
        )
    if _wheel_identity(wheel) != ("raster-upscale", artifact.get("version")):
        raise RuntimeInstallError("identité de la roue du cœur invalide")
    return wheel, artifact


def prepared_plan(root: Path, recipe: dict[str, Any], payload: Path) -> dict[str, Any]:
    compatible_host(recipe)
    https_context()
    root = _root(root, create=False)
    core, core_artifact = payload_wheel(payload)
    download_bytes, unpacked = 0, 0
    notices = []
    for artifact in [*recipe["artifacts"], dict(core_artifact, kind="wheel")]:
        path = root / "cache" / artifact["filename"]
        if artifact["filename"] == core_artifact["filename"]:
            path = core
        if not _verify(path, artifact):
            if path == core:
                raise RuntimeInstallError("roue du cœur invalide")
            download_bytes += artifact["size_bytes"]
            continue
        if artifact["kind"] == "wheel" and _wheel_identity(path) != (
            artifact["name"],
            artifact["version"],
        ):
            raise RuntimeInstallError("identité de roue différente du verrou")
        size, documents = archive_facts(path, artifact["kind"], supplemental_documents(artifact))
        unpacked += size
        notices.append(
            {"artifact": artifact["filename"], "sha256": artifact["sha256"], "documents": documents}
        )
    ready = len(notices) == len(recipe["artifacts"]) + 1
    if unpacked > MAX_UNPACKED_BYTES:
        raise RuntimeInstallError("ensemble runtime trop volumineux après extraction")
    if len(json.dumps(notices).encode()) > MAX_NOTICE_BYTES:
        raise RuntimeInstallError("ensemble des notices trop volumineux")
    return {
        "schema_version": 1,
        "runtime_id": recipe["id"],
        "recipe_sha256": _json_digest(recipe),
        "download_bytes": download_bytes,
        "unpacked_bytes": unpacked if ready else None,
        "required_free_bytes": unpacked + SPACE_RESERVE if ready else None,
        "prepared": ready,
        "license_set_sha256": _json_digest(notices) if ready else None,
        "notices": notices,
    }


def prepare(
    root: Path, recipe: dict[str, Any], payload: Path, progress: Progress
) -> dict[str, Any]:
    compatible_host(recipe)
    root = _root(root, create=True)
    with operation_lock(root):
        for artifact in recipe["artifacts"]:
            fetch_artifact(root, artifact, progress)
        return prepared_plan(root, recipe, payload)


def run_process(arguments: list[str], *, cwd: Path, timeout: int = 120) -> str:
    # PyInstaller's loader environment must not leak into the standalone Python.
    environment = {
        key: os.environ[key]
        for key in ("HOME", "PATH", "TMPDIR", "LANG", "LC_ALL")
        if key in os.environ
    }
    environment.update(
        {
            "PYTHONNOUSERSITE": "1",
            "PYTHONUTF8": "1",
            "PIP_CONFIG_FILE": os.devnull,
            "PIP_NO_INDEX": "1",
            "PIP_DISABLE_PIP_VERSION_CHECK": "1",
            "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            "HF_HUB_DISABLE_TELEMETRY": "1",
        }
    )
    log_id = uuid.uuid4().hex[:12]
    with (
        (cwd / f"{log_id}.stdout.log").open("w+b") as log,
        (cwd / f"{log_id}.stderr.log").open("w+b") as errors,
    ):
        process = subprocess.Popen(
            arguments, cwd=cwd, env=environment, stdout=log, stderr=errors, start_new_session=True
        )
        started = time.monotonic()
        try:
            while process.poll() is None:
                if time.monotonic() - started > timeout:
                    raise RuntimeInstallError(
                        "vérification runtime trop longue ; installation non activée"
                    )
                if (
                    os.fstat(log.fileno()).st_size > 4 * 1024**2
                    or os.fstat(errors.fileno()).st_size > 4 * 1024**2
                ):
                    raise RuntimeInstallError(
                        "diagnostic runtime trop volumineux ; installation non activée"
                    )
                time.sleep(0.05)
        except BaseException:
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                with suppress(ProcessLookupError):
                    os.killpg(process.pid, signal.SIGKILL)
                process.wait()
            raise
        log.seek(0)
        output = log.read(1024**2).decode("utf-8", errors="replace")
        errors.seek(0)
        diagnostics = errors.read(1024**2).decode("utf-8", errors="replace")
    if process.returncode:
        raise RuntimeInstallError(
            f"vérification runtime échouée (code {process.returncode}) : {diagnostics[-4000:]}"
        )
    return output


def _extract_python(archive_path: Path, instance: Path) -> None:
    total = 0
    with tarfile.open(archive_path) as archive:
        for member in archive:
            total += max(member.size, 0)
            parts = PurePosixPath(member.name).parts
            if total > MAX_UNPACKED_BYTES or not parts or parts[0] != "python":
                raise RuntimeInstallError("contenu de l’archive Python hors contrat")
            archive.extract(member, path=instance, filter="data")


def _runtime_files(instance: Path) -> list[Path]:
    files = []
    for directory, subdirectories, filenames in os.walk(instance / "python", followlinks=False):
        subdirectories[:] = [name for name in subdirectories if name != "__pycache__"]
        if any((Path(directory) / name).is_symlink() for name in subdirectories):
            raise RuntimeInstallError("lien de répertoire runtime refusé")
        for name in [*subdirectories, *filenames]:
            path = Path(directory) / name
            if path.is_symlink() and not path.resolve().is_relative_to(instance):
                raise RuntimeInstallError("lien hors de l’instance du runtime")
        for name in filenames:
            path = Path(directory) / name
            if path.suffix not in {".pyc", ".pyo"} and path.name != ".DS_Store":
                if not path.is_file():
                    raise RuntimeInstallError("fichier runtime spécial refusé")
                files.append(path)
                if len(files) > 50_000:
                    raise RuntimeInstallError("trop de fichiers runtime")
    return sorted(files)


def _write_integrity(instance: Path) -> str:
    inventory = {
        path.relative_to(instance).as_posix(): digest(path) for path in _runtime_files(instance)
    }
    if len(json.dumps(inventory).encode()) > MAX_INTEGRITY_BYTES:
        raise RuntimeInstallError("inventaire d’intégrité runtime trop volumineux")
    path = instance / "integrity.json"
    write_json_atomic(path, inventory)
    return digest(path)


def _verify_integrity(instance: Path, expected: str) -> None:
    path = instance / "integrity.json"
    inventory = read_object(path, MAX_INTEGRITY_BYTES)
    if digest(path) != expected:
        raise RuntimeInstallError("inventaire d’intégrité du runtime modifié")
    actual = {p.relative_to(instance).as_posix(): p for p in _runtime_files(instance)}
    if set(actual) != set(inventory) or any(
        not isinstance(value, str) or not _HASH.fullmatch(value) or digest(actual[name]) != value
        for name, value in inventory.items()
    ):
        raise RuntimeInstallError("fichiers installés du runtime modifiés ou incomplets")


def install(
    root: Path,
    recipe: dict[str, Any],
    payload: Path,
    *,
    accepted_license_set: str | None,
    progress: Progress,
    runner: Callable[..., str] = run_process,
) -> dict[str, Any]:
    compatible_host(recipe)
    root = _root(root, create=True)
    with operation_lock(root):
        plan = prepared_plan(root, recipe, payload)
        if not plan["prepared"]:
            raise RuntimeInstallError("préparer et vérifier les archives avant l’installation")
        if accepted_license_set != plan["license_set_sha256"]:
            raise RuntimeInstallError(
                "acceptation explicite de l’ensemble de licences présenté requise"
            )
        _check_space(root, plan["unpacked_bytes"])
        instance_id = "seedvr2-" + uuid.uuid4().hex
        instance = root / "instances" / instance_id
        instance.mkdir(mode=0o700)
        journal = {
            "schema_version": 1,
            "runtime_id": recipe["id"],
            "instance_id": instance_id,
            "state": "installing",
        }
        write_json_atomic(root / "last-operation.json", journal)
        try:
            write_json_atomic(instance / "installation.json", journal)
            python_artifact = next(a for a in recipe["artifacts"] if a["kind"] == "python")
            progress("extract", 0, 1, "Extraction du Python autonome")
            _extract_python(root / "cache" / python_artifact["filename"], instance)
            python = instance / "python/bin/python3.12"
            if not python.is_file() or not python.resolve().is_relative_to(instance):
                raise RuntimeInstallError("interpréteur autonome absent ou hors du runtime géré")
            progress("install", 0, 1, "Installation hors ligne des dépendances figées")
            wheel_args = []
            for artifact in recipe["artifacts"]:
                if artifact["kind"] == "wheel":
                    wheel_args.append(
                        f"{(root / 'cache' / artifact['filename']).as_uri()} --hash=sha256:{artifact['sha256']}"
                    )
            core, core_artifact = payload_wheel(payload)
            wheel_args.append(f"{core.as_uri()} --hash=sha256:{core_artifact['sha256']}")
            requirements = instance / "requirements.txt"
            requirements.write_text("\n".join(wheel_args) + "\n")
            runner(
                [
                    str(python),
                    "-I",
                    "-m",
                    "pip",
                    "install",
                    "--no-index",
                    "--no-deps",
                    "--no-cache-dir",
                    "--only-binary=:all:",
                    "--require-hashes",
                    "-r",
                    str(requirements),
                ],
                cwd=instance,
                timeout=600,
            )
            runner([str(python), "-I", "-m", "pip", "check"], cwd=instance)
            progress(
                "verify", 0, 1, "Vérification des versions et de Metal, sans charger les poids"
            )
            report = json.loads(
                runner(
                    [str(python), "-I", "-m", "raster_upscale.runtimes.seedvr2_probe"], cwd=instance
                )
            )
            if (
                report.get("ready_without_model_load") is not True
                or report.get("packages", {}).get("mflux") != "0.18.0"
            ):
                raise RuntimeInstallError("sonde runtime incompatible ; installation non activée")
            inventory_script = "import importlib.metadata as m,json,re; print(json.dumps({re.sub(r'[-_.]+','-',d.metadata['Name']).lower():d.version for d in m.distributions()}))"
            inventory = json.loads(
                runner([str(python), "-I", "-c", inventory_script], cwd=instance)
            )
            for artifact in recipe["artifacts"]:
                if (
                    artifact["kind"] == "wheel"
                    and inventory.get(artifact["name"]) != artifact["version"]
                ):
                    raise RuntimeInstallError(
                        f"version installée différente du verrou : {artifact['name']}"
                    )
            if inventory.get("raster-upscale") != core_artifact["version"]:
                raise RuntimeInstallError(
                    "version installée du cœur différente de la roue embarquée"
                )
            integrity_sha256 = _write_integrity(instance)
            receipt = {
                "schema_version": 1,
                "runtime_id": recipe["id"],
                "instance_id": instance_id,
                "state": "verified",
                "recipe_sha256": plan["recipe_sha256"],
                "license_set_sha256": accepted_license_set,
                "core_wheel_sha256": core_artifact["sha256"],
                "integrity_sha256": integrity_sha256,
                "python_relative": "python/bin/python3.12",
                "python_sha256": digest(python),
                "packages": inventory,
                "probe": report,
                "installed_at": datetime.now(UTC).isoformat(),
            }
            write_json_atomic(instance / "installation.json", receipt)
            active = {
                key: receipt[key]
                for key in (
                    "schema_version",
                    "runtime_id",
                    "instance_id",
                    "state",
                    "recipe_sha256",
                    "license_set_sha256",
                    "python_relative",
                    "python_sha256",
                    "integrity_sha256",
                )
            }
            active["receipt_sha256"] = digest(instance / "installation.json")
            journal["state"] = "verified"
            write_json_atomic(root / "last-operation.json", journal)
            progress("verify", 1, 1, "Runtime vérifié ; les poids restent à vérifier séparément")
            # Publication is the commit point. No fallible callback or cleanup
            # follows it; cancellation before it keeps the previous pointer.
            write_json_atomic(root / "active.json", active)
            return active
        except BaseException:
            # This UUID directory belongs exclusively to this attempt. Old
            # instances and the previous active pointer are untouched.
            try:
                selected = json.loads((root / "active.json").read_text()).get("instance_id")
            except (OSError, ValueError):
                selected = None
            if selected != instance_id:
                shutil.rmtree(instance)
            journal["state"] = "interrupted"
            write_json_atomic(root / "last-operation.json", journal)
            raise


def status(root: Path) -> dict[str, Any]:
    root = _root(root, create=False)
    pointer = root / "active.json"
    if pointer.is_symlink():
        raise RuntimeInstallError("pointeur runtime géré invalide")
    journal_path = root / "last-operation.json"
    last_operation = (
        read_object(journal_path, 16 * 1024)
        if journal_path.exists() or journal_path.is_symlink()
        else None
    )
    if not pointer.exists():
        interrupted = last_operation is not None and last_operation.get("state") in {
            "installing",
            "interrupted",
            "verified",
        }
        busy = False
        lock_path = root / "operation.lock"
        if lock_path.is_file() and not lock_path.is_symlink():
            import fcntl

            descriptor = os.open(lock_path, os.O_RDONLY | os.O_NOFOLLOW)
            try:
                try:
                    fcntl.flock(descriptor, fcntl.LOCK_SH | fcntl.LOCK_NB)
                except BlockingIOError:
                    busy = True
            finally:
                os.close(descriptor)
        return {
            "schema_version": 1,
            "state": "installing"
            if busy and interrupted
            else "interrupted"
            if interrupted
            else "missing",
            "runtime_ready": False,
            "last_operation": last_operation,
        }
    if pointer.is_symlink() or pointer.stat().st_size > 16 * 1024:
        raise RuntimeInstallError("pointeur runtime géré invalide")
    active = read_object(pointer, 16 * 1024)
    instance_id = active.get("instance_id", "")
    if (
        active.get("state") != "verified"
        or active.get("runtime_id") != RUNTIME_ID
        or not isinstance(instance_id, str)
        or not _INSTANCE.fullmatch(instance_id)
    ):
        raise RuntimeInstallError("installation gérée non vérifiée")
    instance = root / "instances" / instance_id
    if instance.is_symlink() or not instance.resolve().is_relative_to(root):
        raise RuntimeInstallError("instance gérée hors de sa racine")
    relative = active.get("python_relative")
    if relative != "python/bin/python3.12":
        raise RuntimeInstallError("chemin Python géré hors contrat")
    python = instance / relative
    receipt = instance / "installation.json"
    if (
        receipt.is_symlink()
        or not receipt.is_file()
        or receipt.stat().st_size > 2 * 1024**2
        or digest(receipt) != active.get("receipt_sha256")
        or not python.is_file()
        or not python.resolve().is_relative_to(instance)
        or digest(python) != active.get("python_sha256")
    ):
        raise RuntimeInstallError("installation runtime modifiée ou incomplète")
    installed = read_object(receipt)
    if any(
        installed.get(key) != active.get(key)
        for key in (
            "schema_version",
            "runtime_id",
            "instance_id",
            "state",
            "recipe_sha256",
            "license_set_sha256",
            "python_relative",
            "python_sha256",
            "integrity_sha256",
        )
    ):
        raise RuntimeInstallError("reçu et pointeur du runtime différents")
    _verify_integrity(instance, str(active.get("integrity_sha256", "")))
    return {
        "schema_version": 1,
        "state": "verified",
        "runtime_ready": True,
        "source": "managed",
        "python": str(python),
        "instance_id": instance_id,
        "last_operation": last_operation,
    }


def remove(root: Path, recipe: dict[str, Any], *, remove_downloads: bool = False) -> dict[str, Any]:
    root = _root(root, create=False)
    if not root.exists():
        return {"schema_version": 1, "state": "missing", "runtime_ready": False}
    with operation_lock(root):
        instances = root / "instances"
        if instances.is_dir():
            for instance in instances.iterdir():
                receipt = instance / "installation.json"
                if (
                    instance.is_symlink()
                    or not instance.is_dir()
                    or not _INSTANCE.fullmatch(instance.name)
                    or receipt.is_symlink()
                    or not receipt.is_file()
                ):
                    continue
                try:
                    data = read_object(receipt)
                except RuntimeInstallError:
                    continue
                if (
                    data.get("runtime_id") == recipe["id"]
                    and data.get("instance_id") == instance.name
                ):
                    shutil.rmtree(instance)
        (root / "active.json").unlink(missing_ok=True)
        if remove_downloads:
            for artifact in recipe["artifacts"]:
                destination = root / "cache" / artifact["filename"]
                for path in (
                    destination,
                    destination.with_name(destination.name + ".part"),
                    destination.with_name(destination.name + ".part.json"),
                ):
                    path.unlink(missing_ok=True)
        write_json_atomic(
            root / "last-operation.json",
            {"schema_version": 1, "runtime_id": recipe["id"], "state": "removed"},
        )
        return {"schema_version": 1, "state": "removed", "runtime_ready": False}
