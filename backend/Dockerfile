FROM python:3.13-slim
WORKDIR /workspace
COPY backend/requirements.lock backend/requirements.lock
RUN pip install --no-cache-dir pip==26.2 && pip install --no-cache-dir -r backend/requirements.lock
COPY docs/data docs/data
COPY docs/assets/exercises docs/assets/exercises
COPY docs/assets/videos docs/assets/videos
COPY backend backend
COPY api api
COPY frontend frontend
RUN useradd --create-home up
USER up
ENV PYTHONPATH=/workspace/backend
CMD ["sh", "-c", "alembic -c backend/alembic.ini upgrade head && python -m app.seed && uvicorn app.asgi:app --host 0.0.0.0 --port 8000 --no-access-log"]
