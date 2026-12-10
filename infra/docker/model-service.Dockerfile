FROM python:3.12-slim

WORKDIR /app
RUN pip install --no-cache-dir uv

COPY services/model-service/pyproject.toml /app/pyproject.toml
COPY services/model-service/model_service /app/model_service

# Install CPU-compatible PyTorch inside standard Docker containers (override index for CUDA GPUs)
RUN pip install --no-cache-dir \
    fastapi uvicorn[standard] pydantic numpy scipy nibabel pillow timm \
    --extra-index-url https://download.pytorch.org/whl/cpu torch torchvision

ENV MODEL_WEIGHTS_PATH=/models/isles2022_resunet3d.pt
ENV MODEL_MC_PASSES=4
EXPOSE 8100

CMD ["uvicorn", "model_service.server:app", "--host", "0.0.0.0", "--port", "8100"]
