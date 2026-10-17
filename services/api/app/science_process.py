"""Bounded scientific computations in a child with no application credentials."""

import json
from pathlib import Path
import sys

from .isolation import restrict_process


def main():
    operation, folder_name, memory, timeout = sys.argv[1:]
    try:
        restrict_process(int(memory), int(timeout))
        from .imaging import validate_nifti
        from .contracts import same_grid
        from .scientific import agreement, shape_profile

        folder = Path(folder_name)
        first, geometry = validate_nifti((folder / "first.nii.gz").read_bytes())
        if operation == "shape":
            result = shape_profile(first.get_fdata(), first.affine)
        elif operation == "agreement":
            second, other = validate_nifti((folder / "second.nii.gz").read_bytes())
            if not same_grid(geometry, other):
                raise ValueError("Masks must share the source voxel grid; resampling is not implicit")
            result = agreement(first.get_fdata(), second.get_fdata(), first.affine)
        elif operation == "challenge":
            import hashlib
            import nibabel as nib
            import numpy as np
            from .imaging import gzip_image
            from .scientific import simulate_challenge

            params = json.loads((folder / "params.json").read_text(encoding="utf-8"))
            recipe = params["recipe"]
            parameters = params.get("parameters", {})
            seed = int(params.get("seed", 42))

            variant_data, result = simulate_challenge(first.get_fdata(), first.affine, recipe, parameters, seed)
            clean = nib.Nifti1Image(variant_data.astype(np.float32), first.affine)
            clean.set_sform(first.affine, 1)
            clean.set_qform(first.affine, 1, strip_shears=True)
            clean.header.set_xyzt_units("mm")
            variant_bytes = gzip_image(clean)
            (folder / "variant.nii.gz").write_bytes(variant_bytes)

            result["variant_sha256"] = hashlib.sha256(variant_bytes).hexdigest()
            result["variant_size_bytes"] = len(variant_bytes)
            result["geometry"] = geometry
        else:
            raise ValueError("Unsupported scientific operation")
        (folder / "result.json").write_text(json.dumps(result, allow_nan=False), encoding="utf-8")
        print(json.dumps({"ok": True}))
        return 0
    except Exception:
        print(json.dumps({"error": "Scientific computation failed validation or exceeded resource limits"}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
