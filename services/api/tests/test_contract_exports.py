import base64
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.contracts import ServiceInput, ServiceOutput, validate_output
from app.export_contracts import export


def test_public_schemas_and_synthetic_examples_are_current_and_executable(tmp_path):
    export(tmp_path)
    committed = Path(__file__).resolve().parents[3] / "contracts" / "model-service-v1"
    for path in tmp_path.glob("*.json"):
        assert json.loads(path.read_text(encoding="utf-8")) == json.loads(
            (committed / path.name).read_text(encoding="utf-8")
        )
    request = ServiceInput.model_validate_json((tmp_path / "request.synthetic.json").read_bytes())
    response = ServiceOutput.model_validate_json((tmp_path / "response.synthetic.json").read_bytes())
    image, geometry = validate_output(
        base64.b64decode(response.mask_nii_gz_base64), request.sequences["DWI"].geometry.model_dump()
    )
    assert image.shape == (3, 4, 5) and geometry["units"] == "mm"
    payload = request.model_dump()
    payload["sequences"]["DWI"]["geometry"]["affine"][0] = [0.0, 0.0, 0.0, 0.0]
    with pytest.raises(ValidationError, match="nonsingular"):
        ServiceInput.model_validate(payload)
