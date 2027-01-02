FROM python:3.13-slim
RUN pip install --no-cache-dir aiohttp==3.11.18
COPY hub.py /hub.py
USER 1000
CMD ["python", "/hub.py"]
