# AI adapter contract — v0.1

`services/api/app/adapters.py` defines `InferenceAdapter`, `InferenceInput`, `MockInferenceAdapter`, `RealModelAdapter`. No weights or external service were supplied. No model training is included.

## Input

Worker obtains private asset IDs from registered study sequences, not client URLs. Model version must declare required subset of DWI/ADC/FLAIR, training/preprocessing profile, intensity semantics and expected output grid. NIfTI-1 single 3D image, spatial units explicitly mm; voxel indices follow nibabel array order `[i,j,k]`. Do not equate tensor order `[batch,channel,z,y,x]` with array order without an explicit transform. The 4×4 affine maps voxel indices to source RAS+ world millimetres. Use sform when coded, otherwise qform; reject missing/invalid geometry. Spacing alone is insufficient to establish registration.

`RealModelAdapter.validate(request, required)` checks required sequences, equal shape and affine (`atol=1e-4`). Different grids must be registered/resampled with provenance in a later processing service, not silently passed to the model. No atlas coordinates are available. A model profile must define preprocessing, target spacing/orientation, interpolation (continuous image vs discrete label), transforms, normalization, crop/pad and inverse mapping. No generic preprocessing is applied in v0.1.

## Output to implement with the AI team

1. A binary mask asset with output-to-input transform verified on the original grid. Declare label definitions, dtype, threshold and postprocessing version. Return the original-grid mask, not an unrecorded resized tensor.
2. Optional probability/uncertainty asset only with documented semantics, model method and calibration limitations. Binary masks never enable TrustMap.
3. Provenance: model/version, weight SHA, source commit/environment, required/actual sequences, input SHA, transforms and preprocessing/postprocessing parameters, execution timing, warnings and `is_demo=false`.
4. Explicit failures for missing sequences, unsupported format, invalid affine/units, unequal grids, invalid output shape, unavailable service/weights, timeout, GPU OOM. Never translate failure into an empty/negative clinical finding.

Integration currently fails closed with `NotImplementedError` for real inference; API rejects a non-mock adapter with 503. Connect real dispatch only after adding private object retrieval, output validation/storage, adapter selection and tests. Predictions store project/job provenance; extend output metadata with reviewed migrations. Mock response always has null mask/probability/volume/count, with the explanation that no model ran.

## Queue semantics

POST `/api/v1/inference-jobs` → 202 `{job_id,status:queued,is_demo:true}`. GET job reports persisted status and prediction ID. Current worker transitions queued→validating→running→completed or failed. Preprocessing/postprocessing states are reserved in the DB but never fabricated in a demo run. POST again after failure is the explicit retry flow. Single live-job guard is application-level; transaction-safe concurrent dispatch and recovery remain phase 2. Local threads have no restart recovery; Celery worker crashes also require reconciliation.

## Evaluation prerequisites

An approved reference mask, project/study correspondence, equal world grid and versioned metric definitions are mandatory. Establish empty-empty and empty-nonempty policies before computing Dice/IoU; HD95 requires nonempty surfaces and physical coordinates. None are computed from model output in this release. Lesion DNA synthetic reference values are real geometry calculations, with source/pipeline/mask checksum, not measures of model performance.

## Safe upload constraints

No DICOM/archives/4D input. Header free text/extensions stripped, file name never used as a storage path. Maximum compressed/uncompressed bytes and voxel count are configured. The current 32 MB upload ceiling is intentionally conservative; real datasets may exceed it and need resource-isolated ingestion. De-identification confirmation is a user attestation, not an anonymization certificate.
