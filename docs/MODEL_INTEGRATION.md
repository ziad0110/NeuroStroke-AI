# Model service contract ? 1.0

The HTTP adapter, registry, private output storage and result selector are implemented. The team still needs to supply its service, verified artifact/checksum, source revision, runtime environment and actual preprocessing/postprocessing recipes. No trained model is bundled.

## Executable contract and examples

`contracts/model-service-v1/` contains generated JSON Schemas for `ModelProfile`, `ServiceInput` and `ServiceOutput`, plus complete tiny synthetic request/response examples. Regenerate from `services/api` with `uv run python -m app.export_contracts`. The examples are format fixtures: their threshold operation is not a trained model or a clinical recipe.

Configure `MODEL_SERVICE_URL` and optionally `MODEL_SERVICE_TOKEN` on the API and worker. The worker sends JSON to `POST <configured URL>/v1/predict`. A configured token becomes an Authorization Bearer header. End users cannot choose a service URL. Redirects are rejected. The service owns its deployment and loading of weights; uploading an artifact to the registry stores opaque bytes and never executes them.

Register a model through `/models` as an ML engineer or project admin. A version is immutable in name/version/profile/checksum/source revision/environment. Its artifact can be uploaded once while draft, with SHA-256 verification and a concurrent-write guard. Large artifacts can remain in the managed model service; the current web upload ceiling is 32 MB. Activation requires a configured service and a complete profile. Activation is configuration validation, not a successful remote inference or proof that remote weights were loaded.

## Inputs and coordinates

The worker retrieves private bytes from registered sequence assets and verifies their SHA-256. The profile declares the exact ordered subset of DWI/ADC/FLAIR. Inputs are finite single-file NIfTI-1 3D volumes with explicit millimetre units and a coded qform or sform. Array order is nibabel `[i,j,k]`; a tensor convention such as `[batch,channel,z,y,x]` requires an explicit transformation in the service.

The affine maps source voxel indices to RAS+ world millimetres. Input sequences must share shape and affine (`atol=1e-4`, `rtol=0`). Spacing alone is insufficient. There is no implicit registration, normalization, resizing, crop or atlas alignment. The actual team recipe must declare the operations, order, interpolation, target orientation/spacing, crop/pad, threshold and inverse mapping. Placeholder recipes are rejected.

The request contains contract version, study/job/model-version IDs, expected weight SHA-256, profile, input SHA-256 by sequence, and base64 NIfTI bytes with geometry by sequence. Profile/sequence/checksum keys must match exactly.

## Returned outputs

The response echoes all IDs, weight checksum and input checksums; mismatches fail closed. It includes a required binary mask and optional probability NIfTI, transformations, preprocessing/postprocessing versions and warnings.

The mask must contain only 0 and 1, be finite, and map back to the source shape/affine. An empty mask is accepted as data, not interpreted as a clinical negative. Optional probabilities must be finite in `[0,1]`; the profile must document their semantics and calibration limitations. A separate uncertainty-method declaration is metadata, not evidence that probabilities are calibrated. The viewer labels stored probabilities and never derives a clinical confidence percentage from a binary mask.

The worker verifies the output before publication, stores immutable private assets and geometric measurements, and inserts the Prediction together with the fenced completed status in one database transaction. Result provenance includes model/profile/weights/source/input checksums/service-reported transforms and versions. Shape/affine checks establish grid compatibility; they do not independently prove the correctness of a service's inverse transform. Validate that with the team's reference cases before accepting the model.

## Job and demo semantics

Jobs persist queued intent, support per-user/project idempotency keys, atomically claim attempts and fence publication. Expired leases are requeued within the attempt limit. A periodic dispatcher republishes pending intent; duplicate deliveries cannot publish a second prediction. Celery beat must run alongside the worker. Local compatibility mode has the same database-backed recovery loop, with a two-thread executor.

Mock remains a dry run with no mask or probability. The separate synthetic fixture adapter accepts only the generated phantom with its recorded origin and returns a known reference copy. It tests storage/selection/export and makes no AI accuracy claim. Uploaded studies cannot run through that fixture adapter.

The UI restores job history, selects stored versions and exports their provenance. Service failures and timeouts remain failed jobs, never empty segmentation findings. Final service-specific OOM/error handling and operational limits need validation with the actual deployment.

## Review and evaluation

Manual imports/drawing produce immutable annotation versions. Submission locks editing; independent reviewer/admin approval requires a reason and forbids self-review. Evaluations require an approved reference, an immutable dataset snapshot containing the study in val/test as appropriate, matching prediction input checksums and equal grids. A reference derived from the same prediction is rejected. Held-out evaluation additionally requires a manual reference and an explicit training-exclusion attestation; the software records that attestation without pretending to verify the team's training history.

Dice/IoU/precision/recall, volume differences, physical HD95 and six-neighbour component overlap have versioned definitions. Both-empty overlap and zero-denominator ratios remain undefined. HD95 uses the maximum of directed 95th percentiles between boundary voxel centres in world millimetres. Oversized surfaces remain unavailable instead of being silently approximated. Fixture evaluations are visibly synthetic pipeline checks.

## Required team handoff

Provide model card and intended research scope; service startup/API authentication; trusted weights plus SHA-256; source commit and package versions; CPU/GPU/memory/time limits; exact ordered inputs and intensity meanings; complete preprocessing/postprocessing and inverse transforms; output labels/probability semantics/calibration limits; permitted small reference cases and expected outputs; training/validation/test subject exclusions and data licences. These are independent of whether training has finished.

The local build is tested with SQLite/private files/threads and synthetic fixtures. PostgreSQL/MinIO/Redis/Celery CI is defined but cannot be declared passed until executed on a Docker-capable host.
