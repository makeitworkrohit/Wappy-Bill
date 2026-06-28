# ── Wappy Bill — Cloud Run Dockerfile ─────────────────────
FROM python:3.12-slim

# Prevent Python from buffering stdout/stderr (important for Cloud Run logs)
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# Install dependencies first (layer caching — only re-runs if requirements change)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Create the generated_bills directory
RUN mkdir -p generated_bills

# Cloud Run injects PORT env var (default 8080)
ENV PORT=8080
EXPOSE 8080

# Start uvicorn, binding to 0.0.0.0 on the PORT Cloud Run provides
CMD uvicorn app.main:app --host 0.0.0.0 --port $PORT
