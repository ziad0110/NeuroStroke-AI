"""Versioned wire contract. Coordinates are source NIfTI voxel indices (i,j,k)."""

import base64
import hashlib
from typing import Annotated, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

CONTRACT_VERSION = "1.0"
SequenceName = Literal["DWI", "ADC", "FLAIR"]
Checksum = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class ModelProfile(StrictModel):
    contract_version: Literal["1.0"] = CONTRACT_VERSION
    required_sequences: list[SequenceName] = Field(min_length=1, max_length=3)
    input_array_order: Literal["ijk"] = "ijk"
    spatial_units: Literal["mm"] = "mm"
    output_grid: Literal["source"] = "source"
    labels: dict[str, int] = Field(default_factory=lambda: {"background": 0, "lesion": 1})
    preprocessing_owner: Literal["service", "none"] = "service"
    preprocessing_recipe: str = Field(min_length=1, max_length=4000)
    postprocessing_recipe: str = Field(min_length=1, max_length=4000)
    probability_semantics: str | None = Field(default=None, max_length=1000)
    uncertainty_method: str | None = Field(default=None, max_length=1000)
    calibration_limitations: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def validate_profile(self):
        if len(set(self.required_sequences)) != len(self.required_sequences):
            raise ValueError("Sequence order must be explicit and contain no duplicates")
        if self.labels != {"background": 0, "lesion": 1}:
            raise ValueError("This contract supports only binary background=0 / lesion=1")
        if any(
            "REPLACE_WITH_TEAM" in recipe
            for recipe in (self.preprocessing_recipe, self.postprocessing_recipe)
        ):
            raise ValueError("Declare the actual team preprocessing and postprocessing recipes")
        if self.probability_semantics and not self.calibration_limitations:
            raise ValueError("Probability semantics must include explicit calibration limitations")
        return self


class ServiceGeometry(BaseModel):
    model_config = ConfigDict(extra="allow", allow_inf_nan=False)
    shape: list[int] = Field(min_length=3, max_length=3)
    spacing: list[float] = Field(min_length=3, max_length=3)
    affine: list[list[float]] = Field(min_length=4, max_length=4)
    orientation: str = Field(min_length=3, max_length=3)
    units: Literal["mm"]

    @model_validator(mode="after")
    def valid_geometry(self):
        if min(self.shape) < 2 or min(self.spacing) <= 0 or any(len(row) != 4 for row in self.affine):
            raise ValueError("Expected a bounded 3D geometry with positive spacing and a 4x4 affine")
        matrix = np.asarray(self.affine)
        if (
            not np.isfinite(matrix).all()
            or abs(np.linalg.det(matrix[:3, :3])) < 1e-6
            or not np.allclose(matrix[3], [0, 0, 0, 1], rtol=0, atol=1e-6)
        ):
            raise ValueError("Affine must be finite, nonsingular and homogeneous")
        if not np.allclose(np.linalg.norm(matrix[:3, :3], axis=0), self.spacing, rtol=0, atol=1e-4):
            raise ValueError("Declared spacing must match the affine voxel axes")
        groups = {"L": 0, "R": 0, "P": 1, "A": 1, "I": 2, "S": 2}
        if {groups.get(letter, -1) for letter in self.orientation} != {0, 1, 2}:
            raise ValueError("Orientation must declare three distinct anatomical axis groups")
        return self


class ServiceSequence(StrictModel):
    nii_gz_base64: str = Field(min_length=1, json_schema_extra={"contentEncoding": "base64"})
    geometry: ServiceGeometry


class ServiceInput(StrictModel):
    contract_version: Literal["1.0"]
    study_id: str
    job_id: str
    model_version_id: str
    weights_sha256: Checksum
    profile: ModelProfile
    input_sha256: dict[SequenceName, Checksum]
    sequences: dict[SequenceName, ServiceSequence]

    @model_validator(mode="after")
    def matching_inputs(self):
        if (
            set(self.profile.required_sequences) != self.sequences.keys()
            or self.sequences.keys() != self.input_sha256.keys()
        ):
            raise ValueError("Sequence bytes and checksums must exactly match the ordered model profile")
        grids = [sequence.geometry.model_dump() for sequence in self.sequences.values()]
        if any(not same_grid(grids[0], grid) for grid in grids[1:]):
            raise ValueError("Required inputs must share the original voxel grid")
        return self


class ServiceOutput(StrictModel):
    contract_version: Literal["1.0"]
    study_id: str
    job_id: str
    model_version_id: str
    weights_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    input_sha256: dict[SequenceName, Checksum]
    mask_nii_gz_base64: str = Field(min_length=1, json_schema_extra={"contentEncoding": "base64"})
    probability_nii_gz_base64: str | None = Field(
        default=None, json_schema_extra={"contentEncoding": "base64"}
    )
    transforms: list[dict] = Field(max_length=50)
    preprocessing_version: str = Field(min_length=1, max_length=128)
    postprocessing_version: str = Field(min_length=1, max_length=128)
    warnings: list[str] = Field(default_factory=list, max_length=50)


class AdapterError(Exception):
    def __init__(self, code: str, message: str):
        self.code, self.message = code, message
        super().__init__(message)


def same_grid(first, other):
    return first["shape"] == other["shape"] and np.allclose(
        first["affine"], other["affine"], atol=1e-4, rtol=0
    )


def decode_output(value: str, max_bytes: int):
    if len(value) > 4 * ((max_bytes + 2) // 3):
        raise AdapterError("OUTPUT_TOO_LARGE", "Model output exceeds the configured limit")
    try:
        decoded = base64.b64decode(value, validate=True)
    except ValueError as exc:
        raise AdapterError("INVALID_OUTPUT", "Model output is not valid base64") from exc
    if len(decoded) > max_bytes:
        raise AdapterError("OUTPUT_TOO_LARGE", "Model output exceeds the configured limit")
    return decoded


def validate_output(content: bytes, reference: dict, *, probability=False):
    from .imaging import validate_nifti

    try:
        image, geometry = validate_nifti(content)
    except Exception as exc:
        raise AdapterError("INVALID_OUTPUT", "Output must be a finite 3D NIfTI in millimetres") from exc
    if not same_grid(reference, geometry):
        raise AdapterError("OUTPUT_GRID_MISMATCH", "Output must map back to the original source voxel grid")
    data = image.get_fdata(dtype=np.float32)
    if probability:
        if np.any((data < 0) | (data > 1)):
            raise AdapterError("INVALID_PROBABILITY", "Probabilities must be finite values in [0,1]")
    elif not np.isin(data, [0, 1]).all():
        raise AdapterError("INVALID_MASK_LABELS", "Mask labels must be binary values 0 and 1")
    geometry["sha256_received"] = hashlib.sha256(content).hexdigest()
    return image, geometry
