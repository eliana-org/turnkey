FROM python:3.13-slim

WORKDIR /app

# Install system deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    && rm -rf /var/lib/apt/lists/*

# Copy and install Python package
COPY pyproject.toml .
COPY turnkey/ turnkey/
RUN pip install --no-cache-dir -e .

# Copy project files
COPY agents/ agents/
COPY scripts/ scripts/
COPY turnkey.example.yaml .
COPY README.md .

# Create runtime directories
RUN mkdir -p data logs workspaces credentials

# Default command
CMD ["turnkey", "start"]
