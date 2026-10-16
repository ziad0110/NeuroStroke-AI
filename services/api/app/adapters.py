from abc import ABC, abstractmethod
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class InferenceInput:
    sequences: dict
    geometry: dict
    model_version: str
    is_synthetic: bool


class InferenceAdapter(ABC):
    @abstractmethod
    def predict(self, request: InferenceInput) -> dict:
        """Return asset-backed result plus provenance, never invented metrics."""


class MockInferenceAdapter(InferenceAdapter):
    def predict(self, request):
        return {
            "mask_asset_id": None,
            "probability_asset_id": None,
            "provenance": {
                "adapter": "mock-v1",
                "is_demo": True,
                "method": "Pipeline dry run. No model executed; no segmentation generated.",
                "input_sequences": list(request.sequences),
            },
        }


class RealModelAdapter(InferenceAdapter):
    def validate(self, request, required):
        if set(required) - request.sequences.keys():
            raise ValueError("Missing required MRI sequences")
        reference = next(iter(request.geometry.values()))
        for geometry in request.geometry.values():
            if geometry["shape"] != reference["shape"] or not np.allclose(
                geometry["affine"], reference["affine"], atol=1e-4
            ):
                raise ValueError("Sequences are not on the same voxel grid; registration is required")

    def predict(self, request):
        raise NotImplementedError("Real model weights/service have not been supplied")
