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
        elif operation == "trustmap":
            import hashlib
            import nibabel as nib
            import numpy as np
            from .imaging import gzip_image
            from scipy.ndimage import distance_transform_edt
            from .scientific import (
                compute_calibration_curve,
                compute_multi_model_uncertainty,
                optimize_temperature_scaling,
                synthesize_test_time_probabilities,
            )

            params = json.loads((folder / "params.json").read_text(encoding="utf-8"))
            method = params.get("method", "ensemble_variance")
            num_inputs = int(params.get("num_prob_inputs", 1))
            var_thresh = float(params.get("variance_threshold", 0.05))
            ent_thresh = float(params.get("entropy_threshold", 0.5))
            num_bins = int(params.get("num_bins", 10))

            raw_probs = [first.get_fdata()]
            for idx in range(1, num_inputs):
                extra_file = folder / f"prob_{idx}.nii.gz"
                if extra_file.is_file():
                    extra_img, _ = validate_nifti(extra_file.read_bytes())
                    raw_probs.append(extra_img.get_fdata())

            converted_probs = []
            for p in raw_probs:
                if np.isin(p, [0, 1]).all():
                    pos_d = distance_transform_edt(p > 0)
                    neg_d = distance_transform_edt(p == 0)
                    signed_d = pos_d - neg_d
                    converted_probs.append((1.0 / (1.0 + np.exp(-signed_d / 1.5))).astype(np.float32))
                else:
                    converted_probs.append(p.astype(np.float32))

            if method == "mc_dropout" or len(converted_probs) == 1:
                all_passes = []
                for base_p in converted_probs:
                    all_passes.extend(synthesize_test_time_probabilities(base_p, num_passes=4))
                probs = all_passes
            else:
                probs = converted_probs

            mean_prob, uncertainty_map, breakdown = compute_multi_model_uncertainty(
                probs, first.affine, var_thresh, ent_thresh
            )

            opt_t = 1.0
            ref_file = folder / "ref.nii.gz"
            if ref_file.is_file():
                ref_img, _ = validate_nifti(ref_file.read_bytes())
                ref_data = ref_img.get_fdata()
                if method == "temperature_scaling" or params.get("optimize_temperature", True):
                    opt_t, calibrated_prob, cal_summary = optimize_temperature_scaling(mean_prob, ref_data)
                    mean_prob = calibrated_prob
                    cal_metrics = cal_summary["metrics_after"]
                    cal_metrics["temperature"] = opt_t
                    cal_metrics["ece_before"] = cal_summary["ece_before"]
                    cal_metrics["brier_before"] = cal_summary["brier_before"]
                else:
                    cal_metrics = compute_calibration_curve(mean_prob, ref_data, num_bins)
                    cal_metrics["temperature"] = 1.0
            else:
                cal_metrics = {
                    "ece": None,
                    "mce": None,
                    "brier_score": None,
                    "reliability_diagram": [],
                    "temperature": 1.0,
                    "is_calibrated": False,
                }

            # Save probability map
            clean_p = nib.Nifti1Image(mean_prob.astype(np.float32), first.affine)
            clean_p.set_sform(first.affine, 1)
            clean_p.set_qform(first.affine, 1, strip_shears=True)
            clean_p.header.set_xyzt_units("mm")
            p_bytes = gzip_image(clean_p)
            (folder / "probability.nii.gz").write_bytes(p_bytes)
            _, p_geom = validate_nifti(p_bytes)

            # Save uncertainty map
            clean_u = nib.Nifti1Image(uncertainty_map.astype(np.float32), first.affine)
            clean_u.set_sform(first.affine, 1)
            clean_u.set_qform(first.affine, 1, strip_shears=True)
            clean_u.header.set_xyzt_units("mm")
            u_bytes = gzip_image(clean_u)
            (folder / "uncertainty.nii.gz").write_bytes(u_bytes)
            _, u_geom = validate_nifti(u_bytes)

            result = {
                "method": method,
                "temperature": opt_t,
                "calibration_metrics": cal_metrics,
                "compartment_breakdown": breakdown,
                "probability_sha256": hashlib.sha256(p_bytes).hexdigest(),
                "probability_size_bytes": len(p_bytes),
                "probability_geometry": p_geom,
                "uncertainty_sha256": hashlib.sha256(u_bytes).hexdigest(),
                "uncertainty_size_bytes": len(u_bytes),
                "uncertainty_geometry": u_geom,
            }
        elif operation == "temporal_evolution":
            import hashlib
            import nibabel as nib
            import numpy as np
            from .imaging import gzip_image
            from .scientific import compute_temporal_evolution

            second, other = validate_nifti((folder / "second.nii.gz").read_bytes())
            params = (
                json.loads((folder / "params.json").read_text(encoding="utf-8"))
                if (folder / "params.json").is_file()
                else {}
            )
            time_days = params.get("time_interval_days")
            allow_world_resampling = bool(params.get("allow_world_resampling", False))

            evo_map, metrics = compute_temporal_evolution(
                first.get_fdata(),
                second.get_fdata(),
                first.affine,
                second.affine,
                time_interval_days=time_days,
                allow_world_resampling=allow_world_resampling,
            )

            clean_map = nib.Nifti1Image(evo_map.astype(np.uint8), first.affine)
            clean_map.set_sform(first.affine, 1)
            clean_map.set_qform(first.affine, 1, strip_shears=True)
            clean_map.header.set_xyzt_units("mm")
            map_bytes = gzip_image(clean_map)
            (folder / "evolution_map.nii.gz").write_bytes(map_bytes)
            _, map_geom = validate_nifti(map_bytes)

            result = {
                "metrics": metrics,
                "evolution_map_sha256": hashlib.sha256(map_bytes).hexdigest(),
                "evolution_map_size_bytes": len(map_bytes),
                "evolution_map_geometry": map_geom,
            }
        else:
            raise ValueError("Unsupported scientific operation")
        (folder / "result.json").write_text(json.dumps(result, allow_nan=False), encoding="utf-8")
        print(json.dumps({"ok": True}))
        return 0
    except ValueError as exc:
        print(json.dumps({"error": str(exc)[:240]}))
        return 1
    except Exception:
        import traceback

        sys.stderr.write(traceback.format_exc())
        print(json.dumps({"error": "Scientific computation failed validation or exceeded resource limits"}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
