FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg espeak-ng fonts-noto-core libraqm0 \
    && rm -rf /var/lib/apt/lists/*
RUN useradd -m studio
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=studio:studio . .
USER studio
ENV GK_DATA_DIR=/app/data GK_OUTPUT_DIR=/app/outputs
EXPOSE 8080
CMD ["uvicorn", "apps.api.main:app", "--host", "0.0.0.0", "--port", "8080"]
