FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir faster-whisper==1.2.1 aiohttp==3.13.2 nvidia-cublas-cu12 "nvidia-cudnn-cu12==9.*"
# ctranslate2 finds the CUDA libraries from the pip wheels through LD_LIBRARY_PATH.
ENV LD_LIBRARY_PATH=/usr/local/lib/python3.12/site-packages/nvidia/cublas/lib:/usr/local/lib/python3.12/site-packages/nvidia/cudnn/lib \
    HF_HOME=/models PYTHONUNBUFFERED=1
COPY server.py /app/server.py
CMD ["python", "/app/server.py"]
