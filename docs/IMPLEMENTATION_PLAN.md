# Implementation plan

The 2026-10-17 [readiness audit](READINESS_AUDIT.md) expands the remaining work into 24 tracked acceptance items with evidence, dependencies and acceptance criteria. Prepare and test the integration path using explicitly synthetic fixtures while training continues; team-specific preprocessing and final model acceptance still require the team's contract and artifacts.

## 0 — inspect and establish

Read master Arabic prompt, full SQL proposal, START_HERE and visual reference before coding. Create monorepo, pinned dependencies, docs, settings, reviewed Alembic core and project authorization. Supply Docker PostgreSQL/Redis/MinIO/API/worker/web plus an explicitly separate local compatibility mode. Preserve all references.

## 1 — interactive foundation

Connect landing/login/dashboard/studies/upload/workspace to API. Implement responsive visual identity, Arabic/English, themes, loading/error/unauthorized states. Load analytic NIfTI phantom in NiiVue, navigation axes, masks/opacity/color, original comparison, geometry fingerprint and truthful model boundaries. Upload/init/complete, storage validation, mock asynchronous jobs, polling, event timeline, evidence JSON and browser printing. Verify build/types/lint/Pytest/browser flows; record environment limits.

## 2 — next implementation gate

First run Compose integration tests against PostgreSQL/MinIO/Redis/Celery. Add a quarantined upload validator and job recovery/outbox/idempotency before real model work. Obtain team model artifacts and validate the adapter contract. Persist prediction mask/probability assets, check world/voxel alignment, version masks, implement dataset sources/subjects/locked snapshots and subject splits. Integration/security tests precede exposing real data.

## 3 — research workflows

Human × AI editing with immutable versions, draft/review/decisions, role policies/self-review restrictions and audit. Persist parameterized Model Challenge variants and predictions, compare only on verified voxel grids. Ground-truth evaluation with explicit empty-mask policies, reports and model comparisons. No clinical conclusions from robustness tests.

## 4 — advanced products

Improved 3D lesion geometry, validated atlases, documented/calibrated uncertainty → TrustMap, richer NeuroReplay, longitudinal comparison only after registration, bilingual PDF templates and hardening. Only actual recorded operations enter the timeline.

## Current research checkpoint ? 2026-10-17

The registry/HTTP contract/private outputs/durable jobs, isolated ingestion, multi-sequence upload, dataset snapshots, mask authoring/review, comparison/evaluation, bilingual PDF history and project/session controls are implemented and tested as recorded in PROGRESS.md. Real stack execution remains an acceptance gate. Next independent work is persisted challenge variants, snapshot experiment orchestration and explicit preprocessing-run records; final model acceptance still needs the team service and validation package.
