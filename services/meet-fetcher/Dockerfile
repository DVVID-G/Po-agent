# Meet Fetcher - Cloud Run (POAGENT-003)
# Python 3.11 slim image
FROM python:3.11-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Application code
COPY app/ ./app/

# Cloud Run sets PORT (default 8080)
ENV PORT=8080
EXPOSE 8080

# Run with uvicorn; Cloud Run scales by instance count
CMD exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT}
