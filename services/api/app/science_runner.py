import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from fastapi import HTTPException

from .config import settings
from .ingestion import isolated_environment
from .storage import storage


def compute(operation, *assets):
    cfg = settings()
    private = cfg.storage_root.resolve().parent / "quarantine"
    private.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="science-", dir=private) as folder_name:
        folder = Path(folder_name).resolve()
        if not folder.is_relative_to(private.resolve()):
            raise RuntimeError("Invalid computation directory")
        for name, asset in zip(("first", "second"), assets, strict=False):
            content = storage.get(asset.storage_key)
            if hashlib.sha256(content).hexdigest() != asset.sha256:
                raise HTTPException(409, "Asset checksum mismatch; computation was not accepted")
            (folder / f"{name}.nii.gz").write_bytes(content)
        try:
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "app.science_process",
                    operation,
                    str(folder),
                    str(cfg.validation_memory_mb),
                    str(cfg.validation_timeout_seconds),
                ],
                cwd=folder,
                env=isolated_environment(cfg),
                timeout=cfg.validation_timeout_seconds,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
        except subprocess.TimeoutExpired as exc:
            raise HTTPException(422, "Scientific computation exceeded the configured time limit") from exc
        if result.returncode or not (folder / "result.json").is_file():
            raise HTTPException(422, "Scientific computation failed validation or resource limits")
        return json.loads((folder / "result.json").read_text(encoding="utf-8"))
