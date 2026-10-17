"""Generate public schemas and tiny synthetic, executable request/response examples."""

import base64
import hashlib
import json
from pathlib import Path

import nibabel as nib
import numpy as np

from .contracts import ModelProfile, ServiceInput, ServiceOutput
from .imaging import gzip_image, validate_nifti


def export(destination):
    destination.mkdir(parents=True, exist_ok=True)
    for model in (ModelProfile, ServiceInput, ServiceOutput):
        (destination / f"{model.__name__}.schema.json").write_text(
            json.dumps(model.model_json_schema(), indent=2) + "\n", encoding="utf-8"
        )
    data = np.arange(60, dtype=np.float32).reshape(3, 4, 5)
    image = nib.Nifti1Image(data, np.diag([2.0, 2.0, 3.0, 1.0]))
    image.header.set_xyzt_units("mm")
    image.set_sform(image.affine, code=1)
    content = gzip_image(image)
    _, geometry = validate_nifti(content)
    profile = ModelProfile(
        required_sequences=["DWI"],
        preprocessing_owner="none",
        preprocessing_recipe="synthetic-example-identity-v1; not a trained model",
        postprocessing_recipe="synthetic-example-fixed-threshold-v1; not a clinical recipe",
    )
    request = ServiceInput(
        contract_version="1.0",
        study_id="synthetic-example-study",
        job_id="synthetic-example-job",
        model_version_id="synthetic-example-model",
        weights_sha256=hashlib.sha256(b"non-executable-synthetic-artifact").hexdigest(),
        profile=profile,
        input_sha256={"DWI": hashlib.sha256(content).hexdigest()},
        sequences={"DWI": {"nii_gz_base64": base64.b64encode(content).decode(), "geometry": geometry}},
    )
    mask = nib.Nifti1Image((data > 40).astype(np.float32), image.affine)
    mask.header.set_xyzt_units("mm")
    mask.set_sform(mask.affine, code=1)
    response = ServiceOutput(
        **request.model_dump(exclude={"profile", "sequences"}),
        mask_nii_gz_base64=base64.b64encode(gzip_image(mask)).decode(),
        transforms=[],
        preprocessing_version="synthetic-example-identity-v1",
        postprocessing_version="synthetic-example-fixed-threshold-v1",
        warnings=["Synthetic wire-format example only. No AI model ran."],
    )
    for name, value in (("request.synthetic", request), ("response.synthetic", response)):
        (destination / f"{name}.json").write_text(value.model_dump_json(indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    export(Path(__file__).resolve().parents[3] / "contracts" / "model-service-v1")
