import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from fastapi import HTTPException

from .config import settings


def isolated_environment(cfg):
    env = {
        key: value
        for key, value in os.environ.items()
        if key.upper() in {"SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP", "LANG", "LC_ALL"}
    }
    env.update(
        PYTHONPATH=str(Path(__file__).resolve().parent.parent),
        SECRET_KEY="validator-isolated-unused-signing-key",
        MAX_UPLOAD_MB=str(cfg.max_upload_mb),
        MAX_UNCOMPRESSED_MB=str(cfg.max_uncompressed_mb),
        MAX_VOXELS=str(cfg.max_voxels),
        OPENBLAS_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
    )
    return env


def isolated_validation(content):
    cfg = settings()
    quarantine = cfg.storage_root.resolve().parent / "quarantine"
    quarantine.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="validate-", dir=quarantine) as folder_name:
        folder = Path(folder_name).resolve()
        if not folder.is_relative_to(quarantine.resolve()):
            raise RuntimeError("Invalid quarantine directory")
        source = folder / "input.nii"
        source.write_bytes(content)
        env = isolated_environment(cfg)
        try:
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "app.validator_process",
                    str(source),
                    str(folder),
                    str(cfg.validation_memory_mb),
                    str(cfg.validation_timeout_seconds),
                ],
                env=env,
                cwd=folder,
                timeout=cfg.validation_timeout_seconds,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
        except subprocess.TimeoutExpired as exc:
            raise HTTPException(422, "Validation timed out; the input was not accepted") from exc
        try:
            status = json.loads(result.stdout)
        except ValueError as exc:
            raise HTTPException(
                422, "Validation process stopped; resource limits may have been exceeded"
            ) from exc
        if result.returncode:
            raise HTTPException(
                503 if status.get("unavailable") else 422, status.get("error", "Validation failed")
            )
        sanitized = (folder / "validated.nii.gz").read_bytes()
        geometry = json.loads((folder / "geometry.json").read_text(encoding="utf-8"))
        geometry["sha256_uploaded"] = hashlib.sha256(content).hexdigest()
        geometry["validator"] = "isolated-nifti-v1"
        return sanitized, geometry
