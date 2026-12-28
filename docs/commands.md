# Commands

Every command that runs the system, grouped by what it does. Commands run from the repository root in a bash shell (Git Bash on Windows) unless a section says otherwise. The project uses [uv](https://docs.astral.sh/uv/) for Python and Docker for the local services.

1. [First-time setup](#1-first-time-setup)
2. [Local services](#2-local-services)
3. [Database schema](#3-database-schema)
4. [Pipeline](#4-pipeline)
5. [API](#5-api)
6. [Question page](#6-question-page)
7. [Evaluation](#7-evaluation)
8. [Tests and code quality](#8-tests-and-code-quality)
9. [Container images](#9-container-images)
10. [Deployment](#10-deployment)

---

## 1. First-time setup

```bash
git clone https://github.com/JohnnyHyytiainen/project3-kms.git
cd project3-kms
uv sync
cp .env.example .env
```

Fill in `.env`:

| Variable | Value |
|---|---|
| `DB_USER`, `DB_NAME` | `kms_user` and `kms_db`. `docker-compose.yml` creates the database with exactly these names |
| `DB_PASSWORD` | Letters and digits. The password is part of the database address, and `@` and `%` break it. The Postgres container reads it from the same `.env` |
| `GRUNDEN_API_KEY` | Key for embedding and reranking at Grunden.ai |
| `ANSWER_BASE_URL`, `ANSWER_API_KEY`, `ANSWER_MODEL` | The answer model. Any provider with an OpenAI-compatible API. OCR uses the same model |
| `KMS_API_KEY` | The API's own key, at least 32 characters. Generate it with the command below |
| `LOGFIRE_TOKEN` | Optional. With a token the API sends traces to Logfire |

```bash
uv run python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Every command reads the settings at start, Alembic included, and stops if a value is missing or `KMS_API_KEY` is shorter than 32 characters, which the placeholder is. The course material is read from `repos_for_data/`, which is gitignored and not part of the repository.

## 2. Local services

Postgres listens on port `5436` and ChromaDB on port `8006`. Both keep their data in Docker volumes.

```bash
docker compose up -d            # start both containers
docker compose ps               # status and health check of both
docker compose logs -f chroma   # follow the log of one service
docker compose stop             # stop the containers, the data stays
docker compose start            # start them again
```

A restart needs no rebuild of the index. `docker compose down -v` removes the volumes as well, which empties Postgres and ChromaDB, and the index then has to be built again from scratch.

Query the database from the shell:

```bash
docker exec kms_postgres psql -U kms_user -d kms_db -c "\dt"
docker exec kms_postgres psql -U kms_user -d kms_db -c "SELECT status, count(*) FROM documents GROUP BY status;"
```

`documents.status` stores the enum name in capitals, so a filter reads `WHERE status = 'EMBEDDED'`.

## 3. Database schema

```bash
uv run alembic upgrade head      # apply every migration
uv run alembic current           # the revision the database is on
uv run alembic history           # the chain of migrations
uv run alembic check             # models.py and the database match
```

A schema change starts in `src/kms/db/models.py`:

```bash
uv run alembic revision --autogenerate -m "describe the change"
uv run ruff format alembic/versions/
uv run alembic upgrade head
uv run alembic downgrade -1
uv run alembic upgrade head
uv run alembic check
```

The generated file is read before `upgrade`, since autogenerate writes what it detects and can pick up more than intended. Going down and up again proves the downgrade. `ruff format` is required because CI checks the format of every file in the repository.

## 4. Pipeline

The steps run in this order. Each step sets the document status the next step looks for.

```bash
uv run python -m kms.extraction.ocr        # only on a fresh clone or after a new pdf
uv run python -m kms.ingestion.ingest
uv run python -m kms.extraction.extract
uv run python -m kms.embedding.embed
uv run python -m kms.embedding.reconcile
```

| Step | What it does |
|---|---|
| OCR | Transcribes pdf pages with their content in an image with the answer model, and appends them to `data/ocr/ocr_pages.jsonl` (gitignored). Pages already in the file are skipped, so a second run prints `0 to transcribe` |
| Ingestion | Registers every file in `repos_for_data/` in `documents`, `source_files` and `courses`, with status `PENDING` |
| Extraction | Reads each `PENDING` document, cleans the text, fills empty and almost empty pdf pages from the OCR file and writes chunks to Postgres. Status `EXTRACTED`, or `FAILED` with a reason |
| Embedding | Embeds the chunks of each `EXTRACTED` document and writes the vectors to ChromaDB. Status `EMBEDDED` |
| Reconcile | Checks Postgres against ChromaDB in both directions and prints `Reconciliation is OK` when every chunk has its vector and every vector its chunk |

**Full rebuild.** Changed course material reaches the index only through a full rebuild:

```bash
uv run python tools/rebuild.py
```

The script checks that ChromaDB and Grunden.ai answer, asks for `yes`, empties the derived tables and the vector collection, runs ingestion, extraction, embedding and reconciliation, and prints the time per step. The extraction step reads the OCR file and never calls the model.

## 5. API

```bash
uv run uvicorn kms.api.main:app --reload
```

The API runs on `http://localhost:8000`, with interactive docs on `/docs` (press **Authorize** and enter `KMS_API_KEY`). The server stops at startup if the ChromaDB collection is missing or Grunden.ai answers with the wrong model or dimension.

```bash
curl http://localhost:8000/health

curl http://localhost:8000/courses -H "X-API-Key: <KMS_API_KEY>"

curl -G http://localhost:8000/search \
  -H "X-API-Key: <KMS_API_KEY>" \
  --data-urlencode "q=How does chmod work with octal notation?" \
  -d k=5 \
  -d courses=linux_fundamentals

curl -X POST http://localhost:8000/ask \
  -H "X-API-Key: <KMS_API_KEY>" \
  -H "Content-Type: application/json" \
  -d '{"question": "How does chmod work with octal notation?", "k": 5}'

curl -X POST http://localhost:8000/quiz \
  -H "X-API-Key: <KMS_API_KEY>" \
  -H "Content-Type: application/json" \
  -d '{"course": "python", "topic": "for loops", "count": 5, "language": "English"}'

curl -X POST http://localhost:8000/exam/question \
  -H "X-API-Key: <KMS_API_KEY>" \
  -H "Content-Type: application/json" \
  -d '{"course": "python", "topic": "for loops", "language": "English"}'

curl -X POST http://localhost:8000/exam/grade \
  -H "X-API-Key: <KMS_API_KEY>" \
  -H "Content-Type: application/json" \
  -d '{"question": "<question>", "answer": "<your answer>", "document_id": <id>, "chunk_index": <index>, "language": "English"}'
```

| Endpoint | Key | Returns |
|---|---|---|
| `GET /health` | no | `{"status": "ok"}` when the process answers |
| `GET /courses` | yes | Every course tag in Postgres, sorted |
| `GET /search?q=...&k=5&courses=...` | yes | The `k` nearest chunks with text, document, courses and location in the file |
| `POST /ask` | yes | An answer with the `k` sources that reached the answer model |
| `POST /quiz` | yes | Multiple-choice questions, each with its options, correct answer, explanation and source |
| `POST /exam/question` | yes | One open question and its source |
| `POST /exam/grade` | yes | The feedback and the verdict for a written answer |

`k` is 1 to 20 and defaults to 5. `courses` is optional: `/search` takes it once per course, `/ask` as a list in the body, and without it every course is searched. `/quiz` and `/exam/question` take one `course` and a `topic`, both optional: without `course` they use every course, and without `topic` random parts of the material. `document_id` and `chunk_index` in `/exam/grade` come from the `source` of the question. An unknown course gives 422. A missing or wrong key gives 401. With `LOGFIRE_TOKEN` set, every request shows up as a trace in Logfire's Live view.

## 6. Question page

In a second terminal, with the API running:

```bash
cp frontend/.env.example frontend/.env
cd frontend
uv sync
uv run streamlit run src/kms_frontend/app.py
```

Set `KMS_API_KEY` in `frontend/.env` to the same value as in `.env`. The page opens on `http://localhost:8501`. Start it from `frontend/`, where Streamlit finds the theme in `.streamlit/config.toml`. It is its own uv project and reads only `frontend/.env`, once per server process, so a changed value needs a restart of the page.

## 7. Evaluation

The eval sets live in `eval/`: `dev.jsonl` for development, `control.jsonl` for a set that always hits rank 1, and `test.jsonl` for the final measurement only. Both scripts call Grunden.ai.

```bash
# Retrieval: hit rate@k and MRR, Chroma's order and the reranked order side by side
uv run python -m kms.evaluation.harness                  # dev.jsonl
uv run python -m kms.evaluation.harness control.jsonl
uv run python -m kms.evaluation.harness test.jsonl       # final measurement only

# Answers: the same path as /ask, one answer per question for grading
uv run python -m kms.evaluation.answers_evaluation       # dev.jsonl
```

To keep a run, pipe it to a file. `PYTHONUTF8=1` keeps Swedish characters intact through the pipe on Windows:

```bash
PYTHONUTF8=1 uv run python -m kms.evaluation.harness | tee <file>.txt
```

A measurement that is kept gets a folder in `eval/baselines/` and a row in [eval/README.md](../eval/README.md). `tools/draw_eval_split.py` drew the test set once with a fixed seed and refuses a second run.

## 8. Tests and code quality

```bash
uv run pytest -q                          # unit tests for the kms package
uv run --directory frontend pytest -q     # unit tests for the question page
uv run ruff check .                       # lint
uv run ruff format --check .              # format check
uv run ruff format .                      # format in place
```

The tests are unit tests and need no database, ChromaDB or network. CI runs the same commands on every push and pull request to `main`.

## 9. Container images

```bash
docker build -t kms-api:dev .                 # the API, from the repository root
docker build -t kms-frontend:dev frontend     # the question page
MSYS_NO_PATHCONV=1 docker run --rm kms-api:dev ls -a /app
```

The last command lists what the API image contains. `MSYS_NO_PATHCONV=1` stops Git Bash from turning `/app` into a Windows path.

## 10. Deployment

What the stack consists of is described in [infra](modules/infra.md). It is built from one computer and needs Terraform, the Azure CLI, Docker running, and `infra/terraform.tfvars` filled in from `infra/terraform.tfvars.example`. Start a day before the stack is needed, because Azure can refuse the size of the Postgres server for hours.

### Build the stack

Writing to Azure needs a fresh login with MFA. A budget has to start in the current month, so `start_date` in `infra/budget.tf` is checked first.

```bash
az logout
az login
cd infra
terraform init
```

The budget, the resource group and the Postgres server come first, on their own:

```bash
terraform apply -target=azurerm_consumption_budget_subscription.main -target=azurerm_postgresql_flexible_server_database.kms
```

`RegionalAllocationFailed` and `CapacityNotAvailable` mean that the region is full. Run the same command later, or change both `location` and `postgres_location` in `terraform.tfvars`. After a refusal that took many minutes, wait until this list is empty:

```bash
az resource list --resource-group rg-kms -o table
```

When the server exists, the rest is built in the same region:

```bash
terraform apply
terraform output frontend_url
cd ..
```

An error at `az acr login` means that the new registry does not answer yet. Run `terraform apply` again.

### Copy the local index

Both copies are taken without a rebuild in between. `scratch/` is gitignored, and `scratch/chroma_data` must not exist before the copy.

```bash
mkdir -p scratch
docker exec kms_postgres pg_dump -U kms_user -d kms_db -Fc > scratch/kms_db.dump
docker compose stop chroma
MSYS_NO_PATHCONV=1 docker cp kms_chroma:/data scratch/chroma_data
docker compose start chroma
```

### Move ChromaDB

ChromaDB keeps the folders of earlier rebuilds. The table `segments` names the one in use. `SUFFIX` is the same as in `terraform.tfvars`.

```bash
SUFFIX=jh
SEGMENT=$(uv run python -c "import sqlite3; print(sqlite3.connect('scratch/chroma_data/chroma.sqlite3').execute(\"SELECT id FROM segments WHERE scope = 'VECTOR'\").fetchone()[0])" | tr -d '\r')
REV=$(az containerapp revision list --name ca-kms-chroma --resource-group rg-kms --query "[0].name" -o tsv | tr -d '\r')
echo "$SEGMENT $REV"
```

Both names have to be printed before the next step. ChromaDB is stopped while its files are replaced:

```bash
az containerapp revision deactivate --name ca-kms-chroma --resource-group rg-kms --revision "$REV"
az storage file upload --account-name "stkms$SUFFIX" --share-name chroma-data --source scratch/chroma_data/chroma.sqlite3
az storage file upload-batch --account-name "stkms$SUFFIX" --destination chroma-data --destination-path "$SEGMENT" --source "scratch/chroma_data/$SEGMENT"
az storage file list --account-name "stkms$SUFFIX" --share-name chroma-data --path "$SEGMENT" -o table
az containerapp revision activate --name ca-kms-chroma --resource-group rg-kms --revision "$REV"
```

The list shows five files with the same sizes as in the copy. The API is up when it finds the collection, which can take a few minutes.

### Move Postgres

A temporary firewall rule lets in this computer:

```bash
SERVER=psql-kms-jh-swedencentral      # psql-kms-<suffix>-<region>
IP=$(curl -s https://api.ipify.org)
az postgres flexible-server firewall-rule create --resource-group rg-kms --server-name "$SERVER" --name allow-index-move --start-ip-address "$IP"
```

Run the next line alone and paste `DB_PASSWORD` from `infra/terraform.tfvars`:

```bash
read -rs PGPASSWORD
```

```bash
export PGPASSWORD
docker exec -i -e PGPASSWORD kms_postgres pg_restore -h "$SERVER.postgres.database.azure.com" -U kms_user -d kms_db --no-owner --no-acl --single-transaction < scratch/kms_db.dump
az postgres flexible-server firewall-rule delete --resource-group rg-kms --server-name "$SERVER" --name allow-index-move --yes
unset PGPASSWORD
```

### Prove it

The same reconciliation as after a rebuild, run inside the API container:

```bash
az containerapp exec --name ca-kms-api --resource-group rg-kms --command "python -m kms.embedding.reconcile"
```

### Turn on the deployment from `main`

```bash
az identity show --name id-kms-github --resource-group rg-kms --query clientId -o tsv
```

The value goes into the repository secret `AZURE_CLIENT_ID`, and the repository variable `DEPLOY_ENABLED` is set to `true`. The next push to `main` builds and deploys both images. The tag of each image is the commit it was built from:

```bash
az containerapp list --resource-group rg-kms --query "[].{name:name, image:properties.template.containers[0].image}" -o table
```

### Tear it down

`DEPLOY_ENABLED` is set to `false` first. The environment alone can take more than twenty minutes to remove.

```bash
cd infra
terraform destroy
terraform state list                  # empty
az group exists --name rg-kms         # false
```
