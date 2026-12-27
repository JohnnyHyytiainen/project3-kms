# Tech stack

What each technology does in the KMS and why it is part of the system. The commands that run them are in [commands.md](commands.md).

## Foundation

| Technology | What it does in the KMS | Why it is here |
|---|---|---|
| **Python 3.12** | The language of the pipeline, the API and the question page | The data engineering ecosystem the system builds on is Python: SQLAlchemy, PyMuPDF, FastAPI, PydanticAI, Streamlit |
| **uv** | Creates the virtual environment `.venv`, installs the dependencies from the lockfile and runs every command with `uv run`. The repository holds two uv projects, each with its own `.venv` and `uv.lock`: the root and `frontend/` | One tool in place of pip, venv and pip-tools: Python versions, virtual environments and locking. `uv.lock` gives the same versions on every machine, in CI and in the images |

## Storage

| Technology | What it does in the KMS | Why it is here |
|---|---|---|
| **PostgreSQL 18** | The source of truth: one row per unique content in `documents`, one row per file on disk in `source_files`, the courses in `courses`, and every chunk's text and location in `chunks` | The index can always be rebuilt from Postgres. Status per document, unique constraints and foreign keys keep the pipeline's state correct between runs |
| **SQLAlchemy 2.0** | The ORM (object-relational mapper): the tables are Python classes in `src/kms/db/models.py`, and every query the pipeline and the API make goes through it | One place defines the schema, and Alembic reads it to generate migrations. The same models run on Postgres and on SQLite in memory in the unit tests. More in [db](modules/db.md#decisions-worth-knowing) |
| **psycopg 3** | The driver SQLAlchemy uses to talk to Postgres (`postgresql+psycopg://`) | The maintained driver, with first-class support in SQLAlchemy 2.0. psycopg2 only gets maintenance releases |
| **Alembic** | Migrations in `alembic/versions/`, generated from the models and applied in a chain | Every schema change is code with a way back. A migration that has run is never rewritten; a correction is a new migration |
| **ChromaDB 1.5.9** | The vector store: one vector per chunk, with the chunk's text, courses and source type. Runs as its own container and is reached with `HttpClient` | A derivative of Postgres that can be dropped and rebuilt at any time. The corpus is small enough for ChromaDB; Qdrant is the next step if measured latency or filtering ever needs it. The client package `chromadb-client` is pinned to the server's version |

## Extraction

| Technology | What it does in the KMS | Why it is here |
|---|---|---|
| **PyMuPDF** | Reads the text of every pdf page, measures how much of the page its largest image covers, and renders a page to PNG when its content is in an image, so it can be transcribed | Fast, reads page by page, and gives the page number every chunk carries as its source location |

## AI layer

| Technology | What it does in the KMS | Why it is here |
|---|---|---|
| **Grunden.ai** | The provider behind every model call: embeddings, reranking, answers and OCR | One OpenAI-compatible API for all models, with multilingual models that handle the Swedish and English course material. Changing provider is a change of address, key and model name |
| **bge-m3** | Embeds every chunk and every question as a vector of 1024 dimensions | Multilingual, so a Swedish question finds an English slide. The model and dimension belong to the index and are set in code |
| **bge-reranker-v2-m3** | Scores each pair of question and candidate chunk, and picks the chunks that reach the answer model | `/ask` fetches as many candidates from ChromaDB as Grunden.ai takes in one call (32), and the reranker chooses the best `k`. Measured on the dev set, on retrieval and answers, before it was kept |
| **deepseek-v4.1-flash-1214** | Writes the answers, the quizzes and the exam questions from the sources, grades the exam answers, and transcribes pdf pages with their content in an image | Replaced the earlier GLM model when Grunden.ai retired it. Set in `.env` with `ANSWER_MODEL`, so a change of model needs no change of code. Every answer measurement in [eval/README.md](../eval/README.md) from 2026-12-17 on is made with it |
| **openai** | The client for embeddings and OCR against Grunden.ai | Grunden.ai speaks the OpenAI format, and the package has timeouts and retries built in |
| **httpx2** | The API's client for the reranking calls | The rerank endpoint is outside the OpenAI format, so it is called over plain HTTP. `httpx2` is Pydantic's successor to `httpx` with the same API, and `openai` and PydanticAI already depend on it |
| **PydanticAI** | The four agents in `kms.generation`: the answer, the quiz, the exam question and the grade | Every agent has a swappable model, and the quiz and the exam get their answers in a fixed shape. Tests replace the model with a test model and block every real call |

## Serving

| Technology | What it does in the KMS | Why it is here |
|---|---|---|
| **FastAPI** | The API: `/health`, `/courses`, `/search`, `/ask`, `/quiz`, `/exam/question` and `/exam/grade`, with the API key in the `X-API-Key` header for every endpoint except `/health` | Request and response models in Pydantic, generated docs on `/docs`, and dependencies that tests can replace |
| **uvicorn** | Runs the API, locally and in the container | The standard server for FastAPI |
| **pydantic-settings** | Reads `.env` into typed settings, in the API and in the question page | A missing or wrong value stops the program at start, with the name of the setting |
| **Streamlit** | The question page in `frontend/` | A page in Python. It is its own service with its own dependencies and talks to the API over HTTP only. The web on the first page is a component in HTML, CSS and JavaScript, drawn by Streamlit's own component support |
| **httpx** | The question page's client for the API. The page is its own uv project; the API uses `httpx2` for reranking, see the AI layer | Two timeouts: a fixed one for connecting and one for waiting on the answer |

## Observability

| Technology | What it does in the KMS | Why it is here |
|---|---|---|
| **Logfire** | Traces every API request except `/health`: the endpoint, the database queries, the calls to Grunden.ai and the agents | Shows where the time goes in one request. Turned on where the app is assembled, so the pipeline scripts and the tests send nothing |

## Quality

| Technology | What it does in the KMS | Why it is here |
|---|---|---|
| **pytest** | Unit tests in `tests/unit/`, mirroring `src/kms/`, and in `frontend/tests/unit/` | Fast tests with no database, ChromaDB or network |
| **Ruff** | Lint and format check for the whole repository | One tool for both, and the same rules locally and in CI |
| **GitHub Actions** | CI on every push and pull request to `main`: lint, format check, the root tests and the page's tests. After a green push to `main`, CD builds both images and updates the API and the page in Azure when the repository variable `DEPLOY_ENABLED` is `true` | Every change reaches `main` through the same checks, and what runs in Azure is built from `main` |

## Containers and deployment

| Technology | What it does in the KMS | Why it is here |
|---|---|---|
| **Docker Compose** | Runs Postgres and ChromaDB locally, with data in volumes | The same database engines as in production, started with one command |
| **Docker** | Images for the API and the question page, built from `Dockerfile` and `frontend/Dockerfile` | The same image runs locally and in Azure |
| **Terraform** | The Azure infrastructure as code in `infra/` | The whole stack can be torn down and built again from the repository |
| **Azure** | Container Apps for the API, the page and ChromaDB, Database for PostgreSQL, Azure Files for ChromaDB's data, a container registry and a budget alert | The whole stack runs as managed services, with no server to maintain. Built and torn down from `infra/` with Terraform |
