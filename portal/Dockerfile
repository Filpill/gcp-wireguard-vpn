FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.12 /uv /bin/uv

ENV PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev
# Only the app itself: dev.py (local preview with fake sign-in) must never ship.
COPY main.py .
COPY templates/ templates/
COPY static/ static/

RUN useradd -r -u 10001 app
USER app
CMD exec gunicorn --bind :$PORT --workers 1 --threads 4 --timeout 30 main:app
