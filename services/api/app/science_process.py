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

            variant_data, result = simulate_challenge(
                first.get_fdata(), first.affine, recipe, parameters, seed
            )
            clean = nib.Nifti1Image(variant_data.astype(np.float32), first.affine)
            clean.set_sform(first.affine, 1)
            clean.set_qform(first.affine, 1, strip_shears=True)
            clean.header.set_xyzt_units("mm")
            variant_bytes = gzip_image(clean)
            (folder / "variant.nii.gz").write_bytes(variant_bytes)

            result["variant_sha256"] = hashlib.sha256(variant_bytes).hexdigest()
            result["variant_size_bytes"] = len(variant_bytes)
            result["geometry"] = geometry
        elif operation == "preprocess":
            import hashlib
            import nibabel as nib
            from .imaging import gzip_image
            from .scientific import preprocess_volume

            config = {}
            if (folder / "params.json").is_file():
                config = json.loads((folder / "params.json").read_text(encoding="utf-8"))

            (
                norm_data,
                prep_aff,
                brain_mask_data,
                inverse_metadata,
                qc_metrics,
            ) = preprocess_volume(first.get_fdata(), first.affine, config)

            clean_out = nib.Nifti1Image(norm_data, prep_aff)
            clean_out.set_sform(prep_aff, 1)
            clean_out.set_qform(prep_aff, 1, strip_shears=True)
            clean_out.header.set_xyzt_units("mm")
            out_bytes = gzip_image(clean_out)
            (folder / "output.nii.gz").write_bytes(out_bytes)
            _, out_geom = validate_nifti(out_bytes)

            has_mask = brain_mask_data is not None
            mask_sha = None
            mask_len = 0
            mask_geom = None
            if has_mask:
                clean_mask = nib.Nifti1Image(brain_mask_data, prep_aff)
                clean_mask.set_sform(prep_aff, 1)
                clean_mask.set_qform(prep_aff, 1, strip_shears=True)
                clean_mask.header.set_xyzt_units("mm")
                mask_bytes = gzip_image(clean_mask)
                (folder / "mask.nii.gz").write_bytes(mask_bytes)
                _, mask_geom = validate_nifti(mask_bytes)
                mask_sha = hashlib.sha256(mask_bytes).hexdigest()
                mask_len = len(mask_bytes)

            result = {
                "inverse_metadata": inverse_metadata,
                "qc_metrics": qc_metrics,
                "output_sha256": hashlib.sha256(out_bytes).hexdigest(),
                "output_size_bytes": len(out_bytes),
                "output_geometry": out_geom,
                "has_mask": has_mask,
                "mask_sha256": mask_sha,
                "mask_size_bytes": mask_len,
                "mask_geometry": mask_geom,
            }
        elif operation == "map_mask":
            import hashlib
            import nibabel as nib
            import numpy as np
            from .imaging import gzip_image
            from .scientific import map_mask_to_native

            inverse_metadata = json.loads((folder / "params.json").read_text(encoding="utf-8"))
            native_mask_data = map_mask_to_native(first.get_fdata(), inverse_metadata)

            native_affine = np.array(inverse_metadata["native_affine"], dtype=np.float64)
            clean_native = nib.Nifti1Image(native_mask_data, native_affine)
            clean_native.set_sform(native_affine, 1)
            clean_native.set_qform(native_affine, 1, strip_shears=True)
            clean_native.header.set_xyzt_units("mm")
            native_bytes = gzip_image(clean_native)
            (folder / "native_mask.nii.gz").write_bytes(native_bytes)
            _, native_geom = validate_nifti(native_bytes)

            result = {
                "native_mask_sha256": hashlib.sha256(native_bytes).hexdigest(),
                "native_mask_size_bytes": len(native_bytes),
                "native_mask_geometry": native_geom,
                "native_voxel_count": int(np.sum(native_mask_data)),
            }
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
