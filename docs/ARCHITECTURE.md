# Architecture — foundation / phase 1

Next.js App Router + strict TypeScript + Tailwind v4 / CSS tokens + Radix Dialog + Lucide. NiiVue is dynamically imported in a client component; no WebGL or DOM code runs on the server. Arabic/English dictionaries cover core workflows, locale persists per device. MRI canvases explicitly remain LTR with radiological convention and NIfTI spatial transforms independent of page direction.

Browser → same-origin Next `/api` proxy → FastAPI/Pydantic → SQLAlchemy 2 → PostgreSQL 17 (Compose). Private objects live in MinIO, not DB blobs. A five-minute, asset-specific signed link is minted only after authorization; downloads recheck active user and project membership. No storage key or permanent public link is exposed. Session JWT uses an HttpOnly, SameSite=Lax cookie, 60-minute expiry. Configure Secure cookies and origin allowlist for TLS deployment. Logout deletes the cookie; server-side session revocation is not yet implemented.

FastAPI queues jobs → Redis/Celery → shared adapter/task code → persisted predictions and timeline. Thread executor and SQLite/private files are **explicit local compatibility alternatives**, selected via environment and reported by health. The worker never starts training and the Mock adapter never fabricates a mask.

## Implemented data core (12 tables)

users, projects, project_memberships, studies, storage_assets, image_series, model_versions, inference_jobs, predictions, lesion_measurements, timeline_events, audit_logs. Project children have indexed project IDs. Composite foreign keys constrain study/asset/job/model/prediction/measurement project consistency. Default foreign-key deletion is restrictive. Study archive flag exists; no destructive endpoint is exposed. Raw image inputs and masks are immutable in this release. Membership is checked on reads, writes, manifests, jobs and downloads; administrative audit reads require admin.

Only applied schema is the reviewed, frozen Alembic revision. PostgreSQL uses timezone-aware timestamps; SQLite test timestamps serialize without an offset, so the response serializer normalizes to UTC before consumption. JSON columns intentionally use portable SQLAlchemy JSON in phase 1; JSONB and UUID-native migrations can follow measured query requirements. No table is created automatically on API startup.

## Scientific boundaries

Geometry validation supports single-file NIfTI-1, explicit millimetres, finite nonsingular qform/sform affine, bounded 3D voxel count and bounded decompression. Free text/extensions are discarded by creating a clean header. Input SHA, stored SHA, shape, spacing, affine and orientation are recorded. This is geometric validation, not clinical or full acquisition QC. Header sanitation is not proof of anonymization. DICOM and 4D NIfTI are rejected. Differing geometry warns and suppresses mask overlay; no registration or silent resampling is performed.

Mask volume uses `voxel_count * abs(det(affine[:3,:3])) / 1000`, so it also handles affine shear. Connected components use six neighbours. Centroid is in source world coordinates, **not MNI or a verified anatomical atlas**. The chart is distribution on voxel axis 2, labelled explicitly; it is not an anatomical axial distribution for arbitrary orientation. No surface area, sphericity, HD95 or model quality is asserted.

## Anatomical reference viewer

`AnatomyWorkspace` is a client-only, dynamically loaded NiiVue scene displaying a locally packaged PLY derived from Z-Anatomy / BodyParts3D. The workspace switches between the study viewer and this reference; it never combines their coordinate systems. The reference has no verified RAS/MNI/patient registration, no lesion overlay and no study measurements. Returning to MRI restores the study controls; the original volumes and mask remain immutable. The existing MRI 3D volume mode remains available under its own label.

`scripts/sync-anatomy-assets.mjs` verifies the pinned derivative checksum, byte size, licence and lack of study registration before dev/build. It creates `apps/web/public/anatomy/` with a content-named mesh, explicit provenance flags and linked attribution/licence. This public exception contains only the general educational asset, never research images. Local standalone and the Docker runtime both copy the public directory. All reference geometry is served from the application origin without an external model service.

The viewer loads the actual mesh before enabling camera/material controls. It displays loading, failure and retry states, removes NiiVue listeners and releases its WebGL context on disposal, and creates a fresh canvas for retry. The anatomy canvas stays LTR under Arabic RTL. No anatomical direction labels imply a spatial registration that has not been performed.

## Operational scope

Current in-process rate limiter: 30 mutations/minute/IP/path; no proxy IP is trusted. Use a Redis limiter/gateway for multiple API replicas and separate per-user quotas. Default development upload is 32 MB compressed / 96 MB decompressed / 16M voxels; expand only after worker/memory isolation. S3/DB commits are not atomic; orphan cleanup, quarantine/scanning and object lifecycle reconciliation remain phase 2. Validation currently runs in a FastAPI thread; untrusted uploads need a separate resource-limited process before accepting arbitrary real-world datasets. Single API replica for demo seed and job dispatch; production needs outbox, crash recovery, idempotency and seed locking. No production readiness is claimed.

## References used

- [Next.js App Router](https://nextjs.org/docs/app/getting-started/installation) and installed version's `node_modules/next/dist/docs` (local API reference).
- [NiiVue API](https://niivue.com/docs/api/niivue/classes/Niivue/) and installed TypeScript signatures.
- [FastAPI JWT/Argon2 guide](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/).
- [PostgreSQL version support](https://www.postgresql.org/support/versioning/), [MinIO release](https://github.com/minio/minio/releases/tag/RELEASE.2025-09-07T16-13-09Z).
