FROM python:3.12-slim

WORKDIR /app

# No external dependencies — stdlib only
COPY aggregator.py .
COPY tests/ tests/

# Optional: install pytest for running tests inside container
RUN pip install --no-cache-dir pytest

# Default: show help. Override CMD to run on actual data.
CMD ["python", "aggregator.py", "--help"]
