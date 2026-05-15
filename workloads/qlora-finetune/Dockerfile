# Build for CUDA 12.4 + PyTorch 2.4. The DLAMI has matching drivers.
FROM nvcr.io/nvidia/pytorch:24.10-py3

WORKDIR /workspace

# System deps for bitsandbytes + flash-attn build
RUN apt-get update && apt-get install -y --no-install-recommends \
    git build-essential ninja-build && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
# Install in two passes: flash-attn needs torch present first.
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
