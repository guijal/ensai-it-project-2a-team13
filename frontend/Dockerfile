FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN pip install --no-cache-dir uv

WORKDIR /app

COPY frontend/pyproject.toml frontend/uv.lock ./frontend/

RUN uv sync --project frontend --no-install-project

COPY frontend/ ./frontend/

RUN mkdir -p /app/frontend/logs

EXPOSE 8501

WORKDIR /app/frontend
CMD ["uv", "run", "--project", ".", "streamlit", "run", "src/app.py", "--server.port=8501", "--server.address=0.0.0.0"]
