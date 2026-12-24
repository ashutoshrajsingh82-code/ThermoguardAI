FROM python:3.13-slim
WORKDIR /app/backend
COPY backend/requirements.txt ./requirements.txt
RUN python -m pip install --no-cache-dir --disable-pip-version-check -r requirements.txt
COPY backend/ ./
COPY datasets/registry /app/datasets/registry
COPY data/processed /app/data/processed
COPY datasets/audits /app/datasets/audits
COPY datasets/mappings /app/datasets/mappings
COPY datasets/docs /app/datasets/docs
COPY datasets/synthetic /app/datasets/synthetic
ENV PYTHONPATH=/app/backend
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
