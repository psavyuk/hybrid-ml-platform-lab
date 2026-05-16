# Build for CUDA 12.4 + PyTorch 2.4. The DLAMI has matching drivers.
# pytorch/pytorch:*-devel ships nvcc (needed by flash-attn source build) and
# is ~6 GB vs ~20 GB for nvcr.io/nvidia/pytorch — fits CI disk + RAM budgets.
FROM pytorch/pytorch:2.4.1-cuda12.4-cudnn9-devel

WORKDIR /workspace

# System deps for bitsandbytes + flash-attn build
RUN apt-get update && apt-get install -y --no-install-recommends \
    git build-essential ninja-build && \
    rm -rf /var/lib/apt/lists/*

# Cap flash-attn build parallelism so it fits in ~7 GB CI runner RAM.
ARG MAX_JOBS=2
ENV MAX_JOBS=${MAX_JOBS}

COPY requirements.txt .
# Install in two passes: flash-attn needs torch present first.
# The base image already has torch 2.4.1; the pin in requirements.txt is a no-op.
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir $(grep -v flash-attn requirements.txt) && \
    pip install --no-cache-dir --no-build-isolation flash-attn==2.7.2.post1

COPY train.py eval.py ./
COPY config/ ./config/

ENV PYTHONUNBUFFERED=1 \
    HF_HOME=/workspace/.hf \
    TRANSFORMERS_CACHE=/workspace/.hf/transformers

ENTRYPOINT ["python", "-u"]
CMD ["train.py", "--config", "/workspace/run.yaml"]
