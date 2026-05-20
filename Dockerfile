FROM python:3.12-slim

ARG PORT=8050

WORKDIR /app

RUN pip install --no-cache-dir uv

COPY pyproject.toml uv.lock ./

RUN uv sync --frozen --no-dev --no-install-project

COPY . .

ENV PATH="/app/.venv/bin:$PATH"

EXPOSE ${PORT}

CMD ["python", "src/main.py"]
