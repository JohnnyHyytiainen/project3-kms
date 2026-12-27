# Dockerfile - frågesidan
# Kod: Engelska
# Kommentarer: Svenska
#
# Byggs från repots rot med frontend/ som kontext:
#   docker build -t kms-frontend:dev frontend
# Sidan är sitt eget uv-projekt med egen uv.lock, därför ska det räcka med frontend/ som kontext

# Officiell uv-image med Python 3.12, samma version som i rootens .python-version
FROM ghcr.io/astral-sh/uv:python3.12-trixie-slim

WORKDIR /app

# ===== PROJEKTFILERNA =====
# Explicita COPY-rader: bara det som räknas upp kommer in här.
# Andra skyddet mot .env, efter .dockerignore
COPY pyproject.toml uv.lock .python-version ./
COPY src ./src
# Temat, läses från mappen där streamlit startas
COPY .streamlit ./.streamlit

# ===== INSTALLATION AV NÖDVÄNDIGA DEPS =====
# --frozen = vägrar om uv.lock inte matchar pyproject.toml
# --no-dev = hoppar över dev-gruppen (pytest etc)
RUN uv sync --frozen --no-dev

# Venv's bin först i PATH, så streamlit hittas utan uv run
ENV PATH="/app/.venv/bin:$PATH"

# Ingen KMS_API_URL och ingen KMS_API_KEY i imagen(Säkerhet)
# Värdena kommer utifrån, varje gång: från docker run lokalt, från Azure i drift
EXPOSE 8501

# --server.address=0.0.0.0 = lyssnar på alla nätverksinterface i containern
# --server.headless=true = inget försök att öppna en webbläsare
CMD ["streamlit", "run", "src/kms_frontend/app.py", \
     "--server.port=8501", \
     "--server.address=0.0.0.0", \
     "--server.headless=true"]