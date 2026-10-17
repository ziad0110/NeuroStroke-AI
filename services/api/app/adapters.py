from abc import ABC, abstractmethod
import base64
from dataclasses import dataclass, field
import json
import socket
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .config import settings
from .contracts import AdapterError, ModelProfile, ServiceOutput, decode_output, same_grid


@dataclass(frozen=True)
class InferenceInput:
    sequences: dict
    geometry: dict
    model_version: str
    is_synthetic: bool
    study_id: str = ""
    job_id: str = ""
    profile: dict = field(default_factory=dict)
    input_sha256: dict = field(default_factory=dict)
    weights_sha256: str | None = None


class InferenceAdapter(ABC):
    @abstractmethod
    def predict(self, request: InferenceInput) -> dict:
        """Return output bytes and provenance; the worker validates and stores them."""


class MockInferenceAdapter(InferenceAdapter):
    def predict(self, request):
        return {
            "mask": None,
            "probability": None,
            "provenance": {
                "adapter": "mock-v1",
                "is_demo": True,
                "method": "Pipeline dry run. No model executed; no segmentation generated.",
                "input_sequences": list(request.sequences),
            },
        }


class FixtureInferenceAdapter(InferenceAdapter):
    def predict(self, request):
        if not request.is_synthetic:
            raise AdapterError("FIXTURE_ONLY", "The fixture adapter only accepts the generated phantom")
        from .imaging import gzip_image, synthetic_fixture

        image = synthetic_fixture()["MASK"]
        geometry = {"shape": list(image.shape), "affine": image.affine.tolist()}
        if not all(same_grid(geometry, grid) for grid in request.geometry.values()):
            raise AdapterError("FIXTURE_GRID", "The fixture geometry must match the generated phantom")
        return {
            "mask": gzip_image(image),
            "probability": None,
            "provenance": {
                "adapter": "fixture-v1",
                "is_demo": True,
                "method": "Known analytic phantom reference copied for integration testing. No AI ran.",
                "generator": "analytic-phantom-v1",
                "transforms": [],
                "preprocessing_version": "identity-v1",
                "postprocessing_version": "identity-v1",
            },
        }


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class RealModelAdapter(InferenceAdapter):
    def validate(self, request, required):
        if not request.geometry or set(required) - request.sequences.keys():
            raise ValueError("Missing required MRI sequences")
        reference = next(iter(request.geometry.values()))
        if not all(same_grid(reference, grid) for grid in request.geometry.values()):
            raise ValueError("Sequences are not on the same voxel grid; registration is required")

    def predict(self, request):
        cfg = settings()
        if not cfg.model_service_url:
            raise AdapterError("MODEL_UNAVAILABLE", "No model service is configured")
        profile = ModelProfile.model_validate(request.profile)
        self.validate(request, profile.required_sequences)
        payload = {
            "contract_version": "1.0",
            "study_id": request.study_id,
            "job_id": request.job_id,
            "model_version_id": request.model_version,
            "weights_sha256": request.weights_sha256,
            "profile": profile.model_dump(),
            "input_sha256": request.input_sha256,
            "sequences": {
                name: {
                    "nii_gz_base64": base64.b64encode(request.sequences[name]).decode("ascii"),
                    "geometry": request.geometry[name],
                }
                for name in profile.required_sequences
            },
        }
        from .contracts import ServiceInput

        payload = ServiceInput.model_validate(payload).model_dump()
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if cfg.model_service_token:
            headers["Authorization"] = "Bearer " + cfg.model_service_token
        # Deployment configuration only, never a user-supplied endpoint. No redirects.
        req = Request(
            cfg.model_service_url.rstrip("/") + "/v1/predict",
            data=json.dumps(payload, allow_nan=False).encode(),
            headers=headers,
            method="POST",
        )
        limit = cfg.max_uncompressed_mb * 1024**2 * 3
        try:
            with build_opener(NoRedirect()).open(req, timeout=cfg.model_timeout_seconds) as response:
                raw = response.read(limit + 1)
            if len(raw) > limit:
                raise AdapterError("OUTPUT_TOO_LARGE", "Service response exceeds the configured limit")
        except (socket.timeout, TimeoutError) as exc:
            raise AdapterError("MODEL_TIMEOUT", "The model service timed out") from exc
        except (HTTPError, URLError) as exc:
            raise AdapterError(
                "MODEL_SERVICE_FAILED", "The model service could not complete inference"
            ) from exc
        try:
            output = ServiceOutput.model_validate_json(raw)
        except ValueError as exc:
            raise AdapterError("INVALID_OUTPUT_CONTRACT", "Model service violated contract 1.0") from exc
        if (
            output.study_id,
            output.job_id,
            output.model_version_id,
            output.weights_sha256,
            output.input_sha256,
        ) != (
            request.study_id,
            request.job_id,
            request.model_version,
            request.weights_sha256,
            request.input_sha256,
        ):
            raise AdapterError("OUTPUT_PROVENANCE_MISMATCH", "Service output does not belong to this request")
        if output.probability_nii_gz_base64 and not profile.probability_semantics:
            raise AdapterError("UNDOCUMENTED_PROBABILITY", "Probability outputs require documented semantics")
        maximum = cfg.max_upload_mb * 1024**2
        return {
            "mask": decode_output(output.mask_nii_gz_base64, maximum),
            "probability": decode_output(output.probability_nii_gz_base64, maximum)
            if output.probability_nii_gz_base64
            else None,
            "provenance": {
                "adapter": "http-v1",
                "is_demo": False,
                **output.model_dump(exclude={"mask_nii_gz_base64", "probability_nii_gz_base64"}),
            },
        }


def adapter_for(name):
    factories = {"mock": MockInferenceAdapter, "fixture": FixtureInferenceAdapter, "http": RealModelAdapter}
    if name not in factories:
        raise AdapterError("UNSUPPORTED_ADAPTER", "Model adapter is not supported")
    return factories[name]()
