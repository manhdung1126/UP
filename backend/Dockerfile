FROM python:3.13-slim
WORKDIR /workspace
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend backend
COPY api api
COPY frontend frontend
COPY docs/data docs/data
RUN useradd --create-home up
USER up
ENV PYTHONPATH=/workspace/backend
CMD ["sh", "-c", "alembic -c backend/alembic.ini upgrade head && python -m app.seed && uvicorn app.asgi:app --host 0.0.0.0 --port 8000"]
