# Worker

Celery executes the shared, versioned task in `services/api/app/jobs.py` to avoid duplicating ORM and adapter code. Compose builds the API image for both services. Launch from `services/api`: `uv run celery -A app.jobs.celery_app worker --loglevel=info --concurrency=2` (Linux). Windows local mode uses a bounded thread executor and does not need Redis.

No training or real inference is implemented. Mock jobs validate available sequences and persist a result with **null mask and null metrics**. A worker crash can leave a job running: operational recovery/reconciliation and exactly-once dispatch remain work for phase 2. Do not blindly retry real inference side effects.
