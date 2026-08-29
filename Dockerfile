FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock /app/
RUN uv sync --locked --no-dev

COPY . /app
EXPOSE 8080
WORKDIR /app/ui
COPY ui/bartendro.db.default /app/ui/bartendro.db
CMD ["uv", "run", "--no-sync", "python", "bartendro_server.py", "--debug", "--software-only", "--host", "0.0.0.0"]
