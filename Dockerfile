# CivicFix — Smart Civic Issue Management System
# Production-inspired container using Python 3.12 slim and Gunicorn on 0.0.0.0:5000.
# NOTE: Do not bake runtime SQLite DB or user uploads into the image; mount /app/instance as a volume.

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HOST=0.0.0.0 \
    PORT=5000 \
    CIVICFIX_INSTANCE_PATH=/app/instance \
    DEMO_MODE=true

WORKDIR /app

# Install Python dependencies first for better layer caching
COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

# Copy application source code, templates, static assets, and seed script
COPY app ./app
COPY run.py seed.py ./

# Create persistent mount point for SQLite database and uploaded images
RUN mkdir -p /app/instance/uploads

VOLUME ["/app/instance"]

EXPOSE 5000

# Ensure schema/demo data exist on fresh volume, then launch Gunicorn WSGI server
CMD ["sh", "-c", "python seed.py && exec gunicorn --bind 0.0.0.0:${PORT:-5000} --workers 2 --threads 4 --timeout 60 'app:create_app()'"]
