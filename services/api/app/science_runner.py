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


def compute_challenge(asset, recipe, parameters=None, seed=42):
    cfg = settings()
    private = cfg.storage_root.resolve().parent / "quarantine"
    private.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="challenge-", dir=private) as folder_name:
        folder = Path(folder_name).resolve()
        if not folder.is_relative_to(private.resolve()):
            raise RuntimeError("Invalid computation directory")
        content = storage.get(asset.storage_key)
        if hashlib.sha256(content).hexdigest() != asset.sha256:
            raise HTTPException(409, "Asset checksum mismatch; challenge was not accepted")
        (folder / "first.nii.gz").write_bytes(content)
        (folder / "params.json").write_text(
            json.dumps({"recipe": recipe, "parameters": parameters or {}, "seed": int(seed)}),
            encoding="utf-8",
        )
        try:
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "app.science_process",
                    "challenge",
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
            raise HTTPException(422, "Challenge computation exceeded the configured time limit") from exc
        if (
            result.returncode
            or not (folder / "result.json").is_file()
            or not (folder / "variant.nii.gz").is_file()
        ):
            raise HTTPException(422, "Challenge computation failed validation or resource limits")
        res = json.loads((folder / "result.json").read_text(encoding="utf-8"))
        variant_bytes = (folder / "variant.nii.gz").read_bytes()
        return res, variant_bytes


def compute_preprocessing(asset, config=None):
    cfg = settings()
    private = cfg.storage_root.resolve().parent / "quarantine"
    private.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="prep-", dir=private) as folder_name:
        folder = Path(folder_name).resolve()
        if not folder.is_relative_to(private.resolve()):
            raise RuntimeError("Invalid computation directory")
        content = storage.get(asset.storage_key)
        if hashlib.sha256(content).hexdigest() != asset.sha256:
            raise HTTPException(409, "Asset checksum mismatch; preprocessing was not accepted")
        (folder / "first.nii.gz").write_bytes(content)
        (folder / "params.json").write_text(json.dumps(config or {}), encoding="utf-8")
        try:
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "app.science_process",
                    "preprocess",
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
            raise HTTPException(422, "Preprocessing computation exceeded the configured time limit") from exc
        if (
            result.returncode
            or not (folder / "result.json").is_file()
            or not (folder / "output.nii.gz").is_file()
        ):
            raise HTTPException(422, "Preprocessing computation failed validation or resource limits")
        res = json.loads((folder / "result.json").read_text(encoding="utf-8"))
        output_bytes = (folder / "output.nii.gz").read_bytes()
        mask_bytes = (folder / "mask.nii.gz").read_bytes() if (folder / "mask.nii.gz").is_file() else None
        return res, output_bytes, mask_bytes


def compute_mask_inverse_mapping(mask_asset, inverse_metadata):
    cfg = settings()
    private = cfg.storage_root.resolve().parent / "quarantine"
    private.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="mapmask-", dir=private) as folder_name:
        folder = Path(folder_name).resolve()
        if not folder.is_relative_to(private.resolve()):
            raise RuntimeError("Invalid computation directory")
        content = storage.get(mask_asset.storage_key)
        if hashlib.sha256(content).hexdigest() != mask_asset.sha256:
            raise HTTPException(409, "Asset checksum mismatch; mask mapping was not accepted")
        (folder / "first.nii.gz").write_bytes(content)
        (folder / "params.json").write_text(json.dumps(inverse_metadata), encoding="utf-8")
        try:
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "app.science_process",
                    "map_mask",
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
            raise HTTPException(422, "Mask mapping exceeded the configured time limit") from exc
        if (
            result.returncode
            or not (folder / "result.json").is_file()
            or not (folder / "native_mask.nii.gz").is_file()
        ):
            raise HTTPException(422, "Mask mapping computation failed validation or resource limits")
        res = json.loads((folder / "result.json").read_text(encoding="utf-8"))
        native_bytes = (folder / "native_mask.nii.gz").read_bytes()
        return res, native_bytes


def compute_trustmap(prob_assets, ref_mask_asset=None, params=None):
    cfg = settings()
    private = cfg.storage_root.resolve().parent / "quarantine"
    private.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="trustmap-", dir=private) as folder_name:
        folder = Path(folder_name).resolve()
        if not folder.is_relative_to(private.resolve()):
            raise RuntimeError("Invalid computation directory")

        if not prob_assets:
            raise HTTPException(422, "At least one input asset is required for TrustMap computation")

        first_asset = prob_assets[0]
        first_content = storage.get(first_asset.storage_key)
        if hashlib.sha256(first_content).hexdigest() != first_asset.sha256:
            raise HTTPException(409, "Asset checksum mismatch; trustmap was not accepted")
        (folder / "first.nii.gz").write_bytes(first_content)

        for idx, asset in enumerate(prob_assets[1:], start=1):
            content = storage.get(asset.storage_key)
            if hashlib.sha256(content).hexdigest() != asset.sha256:
                raise HTTPException(409, "Asset checksum mismatch; trustmap was not accepted")
            (folder / f"prob_{idx}.nii.gz").write_bytes(content)

        if ref_mask_asset:
            ref_content = storage.get(ref_mask_asset.storage_key)
            if hashlib.sha256(ref_content).hexdigest() != ref_mask_asset.sha256:
                raise HTTPException(409, "Reference mask checksum mismatch")
            (folder / "ref.nii.gz").write_bytes(ref_content)

        run_params = dict(params or {})
        run_params["num_prob_inputs"] = len(prob_assets)
        (folder / "params.json").write_text(json.dumps(run_params), encoding="utf-8")

        try:
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "app.science_process",
                    "trustmap",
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
            raise HTTPException(422, "TrustMap computation exceeded the configured time limit") from exc
        if (
            result.returncode
            or not (folder / "result.json").is_file()
            or not (folder / "probability.nii.gz").is_file()
            or not (folder / "uncertainty.nii.gz").is_file()
        ):
            raise HTTPException(422, "TrustMap computation failed validation or resource limits")
        res = json.loads((folder / "result.json").read_text(encoding="utf-8"))
        p_bytes = (folder / "probability.nii.gz").read_bytes()
        u_bytes = (folder / "uncertainty.nii.gz").read_bytes()
        return res, p_bytes, u_bytes


def compute_temporal_evolution(t1_asset, t2_asset, time_interval_days=None, allow_world_resampling=False):
    cfg = settings()
    private = cfg.storage_root.resolve().parent / "quarantine"
    private.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="temporal-", dir=private) as folder_name:
        folder = Path(folder_name).resolve()
        if not folder.is_relative_to(private.resolve()):
            raise RuntimeError("Invalid computation directory")

        first_content = storage.get(t1_asset.storage_key)
        if hashlib.sha256(first_content).hexdigest() != t1_asset.sha256:
            raise HTTPException(409, "Baseline mask asset checksum mismatch")
        (folder / "first.nii.gz").write_bytes(first_content)

        second_content = storage.get(t2_asset.storage_key)
        if hashlib.sha256(second_content).hexdigest() != t2_asset.sha256:
            raise HTTPException(409, "Follow-up mask asset checksum mismatch")
        (folder / "second.nii.gz").write_bytes(second_content)

        params = {
            "time_interval_days": time_interval_days,
            "allow_world_resampling": bool(allow_world_resampling),
        }
        (folder / "params.json").write_text(json.dumps(params), encoding="utf-8")

        try:
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "app.science_process",
                    "temporal_evolution",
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
            raise HTTPException(
                422, "Temporal evolution analysis exceeded the configured time limit"
            ) from exc
        if (
            result.returncode
            or not (folder / "result.json").is_file()
            or not (folder / "evolution_map.nii.gz").is_file()
        ):
            detail = "Temporal evolution analysis failed validation or resource limits"
            try:
                err_payload = json.loads(result.stdout.decode("utf-8", errors="ignore").strip() or "{}")
                if isinstance(err_payload, dict) and err_payload.get("error"):
                    detail = str(err_payload["error"])[:240]
            except ValueError:
                pass
            raise HTTPException(422, detail)

        payload = json.loads((folder / "result.json").read_text(encoding="utf-8"))
        map_bytes = (folder / "evolution_map.nii.gz").read_bytes()
        return payload, map_bytes
