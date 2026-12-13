# Dockerfile för API't
#
# Byggs ifrån repots root som kontext
# docker build -t kms-api:dev .
# .dockerignore i root tillåter bara filerna under PROJEKTFILERNA

# Official uv-image med Python 3.12, exakt samma som .python-version och sidans image
FROM ghcr.io/astral-sh/uv:python3.12-trixie-slim

WORKDIR /app

# ===== PROJEKTFILERNA =====
# Explicita COPY-rader, andra skyddet mot .env, efter .dockerignore just in case
# README.md: pyproject.toml pekar på den + bygget av paketet kms KRÄVER den
COPY pyproject.toml uv.lock .python-version README.md ./
COPY src ./src

# ===== INSTALLATION AV NÖDVÄNDIGA DEPS =====
# --frozen = vägrar om uv.lock inte matchar pyproject.toml
# --no-dev = hoppar över dev-gruppen (pytest, ruff, httpx2)
RUN uv sync --frozen --no-dev

# Venv bin först i PATH, så uvicorn och python hittas utan uv run
ENV PATH="/app/.venv/bin:$PATH"

# Inga secrets i imagen. Settings läser dem ur miljön:
# från docker run lokalt, från Azure i drift
EXPOSE 8000

# --host 0.0.0.0 = lyssnar på alla nätverksinterface i containern
CMD ["uvicorn", "kms.api.main:app", "--host", "0.0.0.0", "--port", "8000"]