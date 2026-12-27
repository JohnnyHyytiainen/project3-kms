<p align="center">
  <img src="frontend/src/kms_frontend/topic_web/logo.webp" alt="The Omni-Schola logo: a wax seal with a cogwheel and a skull, half bone and half machine" width="240">
</p>

# Omni-Schola

[![CI/CD](https://img.shields.io/github/actions/workflow/status/JohnnyHyytiainen/project3-kms/cd.yml?branch=main&label=CI%2FCD)](https://github.com/JohnnyHyytiainen/project3-kms/actions/workflows/cd.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

Omni-Schola makes the course material of a data engineering programme searchable. A student asks a question in Swedish or English and gets an answer from the programme's own slides, documents and lecture transcripts, with the file and the page, heading or timestamp of every source. The same material can be practised as a quiz or an exam.

It is a RAG system (retrieval-augmented generation) built as a thesis project at Stockholms Tekniska Institut, class DE25. The repository, the code and the cloud resources keep the working name `project3-kms` or `kms`, short for knowledge management system.

## What it does

![The first page, a web of the courses and their topics](docs/images/first_page.webp)

| View | What the student gets |
|---|---|
| **First page** | A web of the 15 courses and 45 topics. A click shows which courses mention a topic, and a button asks about it |
| **Ask** | An answer with numbered sources, from every course or from chosen ones. When the material does not cover the question, the answer says so |
| **Quiz** | Up to five multiple-choice questions on a course or a topic, one at a time, with an explanation and the source after each answer |
| **Exam** | One open question at a time, answered in the student's own words. The answer is graded against its source as correct, partly correct or incorrect, and earlier answers steer the next question |

A question from the evaluation set, with a shortened answer:

> **What does CI/CD mean and what does it do?**
>
> CI/CD means **continuous integration and continuous deployment** [2][4]. In the sources, CI is the part where code is merged, built, and tested; when the code passes, it moves to deployment, which is the CD part [1][2]. [...]
>
> **Sources:** [1] `blackboard_github_actions_ci_cd.pdf` · [2] [4] `14_part_01_github-actions-basics-ci-cd-overview-UdZ6vaz0c2o.md`

## How it works

```mermaid
flowchart TB
    subgraph index ["Building the index"]
        direction LR
        SRC["<b>Course material</b><br/>pdf, markdown, transcripts"] --> ING["<b>Ingestion</b><br/>hash and course"]
        ING --> EXT["<b>Extraction</b><br/>cleaning, OCR, chunking"]
        EXT --> PG[("<b>PostgreSQL</b><br/>text, course, location")]
        PG --> EMB["<b>Embedding</b><br/>bge-m3"]
        EMB --> CH[("<b>ChromaDB</b><br/>vectors")]
    end
    subgraph ask ["Answering a question"]
        direction LR
        PAGE["<b>Page</b><br/>Streamlit"] --> API["<b>API</b><br/>FastAPI"]
        API --> SEARCH["<b>Search</b><br/>32 candidates"]
        SEARCH --> RERANK["<b>Reranking</b><br/>the 5 best"]
        RERANK --> LLM["<b>Answer model</b><br/>DeepSeek"]
        LLM -- "answer with sources" --> PAGE
    end
    index -- "text from PostgreSQL, vectors from ChromaDB" --> ask
```

The upper flow runs when the material is read in, the lower one every time someone asks a question. The index holds, counted on 2026-12-27:

| | |
|---|---|
| Courses | 15 |
| Files on disk | 845: 167 pdf, 354 markdown and 324 transcripts |
| Unique documents | 750, of which 716 are searchable |
| Chunks | 9206, each with one vector in ChromaDB |

The other 34 documents are markdown files with too little text to give a useful chunk. Each keeps the reason on its own row in the database.

## Results

Retrieval and answers are measured on questions written for this corpus. The development set guided the choices during the build. The test set was drawn at random and kept for the final measurement, made on 2026-12-25:

| | Development set | Test set |
|---|---|---|
| Questions with an answer in the material | 75 | 45 |
| The right document reached the answer model | 70 of 75 | 40 of 45 |
| MRR after reranking, 1 when the right document is always first | 0.84 | 0.78 |
| Perfect / acceptable / missing / incorrect | 60 / 8 / 7 / 0 | 31 / 12 / 2 / 0 |
| Score, from -1 to 1 | 0.85 | 0.82 |
| Every claim supported by the sources | 75 of 75 | 42 of 45 |
| Questions with no answer in the material, declined | 10 of 10 | 5 of 5 |

The labels come from CRAG (Meta, 2024): perfect gives 1 point, acceptable 0.5, missing 0 and incorrect -1. *Missing* means that the system says its sources do not cover the question.

**What the numbers can carry:**

- **The grader is a language model, Claude Opus 5.6.** I graded 75 answers from an earlier version by hand and got 0.75, and Claude Opus 5.5 gave the same answers 0.77. The final measurement has no such comparison.
- **The score varies between runs.** The first measurement that day gave 0.79 on the development set and 0.87 on the test set. Questions with identical sources in both runs still moved the score by 0.03, up in one set and down in the other.
- **The test set was read twice,** before and after a change to the OCR step that came from a question in the development set. Five of its questions had also been part of a retrieval measurement in November.

**What the measurements changed:**

- **Reranking stayed.** On 19 December it raised the development set from 0.75 to 0.83, with 14 answers better and 4 worse, and it adds about a tenth of a second per question.
- **A self-correction loop was dropped.** It needed the reranker's score to tell weak sources from good ones, and the score did not separate them.
- **The answer instructions were rewritten to version 6.** Earlier versions made up code from misheard lecture transcripts. Every source now carries its type, and the instructions build on it.
- **OCR covers more pages.** One question led to a comparison table stored as an image on a slide. The wider rule made 183 more pages searchable, 333 in total.

Every measurement since November is listed side by side in [eval/README.md](eval/README.md), and the method is described in [docs/modules/evaluation.md](docs/modules/evaluation.md).

## Quickstart

You need [uv](https://docs.astral.sh/uv/), Docker and an API key from Grunden.ai. The commands are written for bash, Git Bash on Windows.

> The course material belongs to its authors and is not part of this repository. Step 4 shows how to add your own.

**1. Clone, install and run the tests.** The tests need no keys, database or network.

```bash
git clone https://github.com/JohnnyHyytiainen/project3-kms.git
cd project3-kms
uv sync
uv run pytest -q
```

**2. Configure.** Copy the template and generate a key for the API:

```bash
cp .env.example .env
uv run python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Then fill in `.env`:

| Variable | Value |
|---|---|
| `DB_USER`, `DB_NAME` | `kms_user` and `kms_db`, the names `docker-compose.yml` creates |
| `DB_PASSWORD` | Any password of letters and digits |
| `GRUNDEN_API_KEY`, `ANSWER_API_KEY` | Your key from Grunden.ai, the same in both |
| `ANSWER_BASE_URL` | `https://api.grunden.ai/v1` |
| `ANSWER_MODEL` | `deepseek-v4.1-flash-1214` |
| `KMS_API_KEY` | The key you just generated |

`DB_HOST`, `DB_PORT`, `CHROMA_HOST` and `CHROMA_PORT` are already right, and `LOGFIRE_TOKEN` is optional. The answer model can come from any provider with an OpenAI-compatible API.

**3. Start the databases and create the schema.** `--wait` returns when both containers are healthy.

```bash
docker compose up -d --wait
uv run alembic upgrade head
```

**4. Add material.** Put pdf and markdown files in a folder per course:

```
repos_for_data/
└─ my_course/
   ├─ 01_introduction/slides.pdf
   └─ README.md
```

Then give the folder a course tag in `REPO_TO_COURSE_TAG` in `src/kms/ingestion/course_mapping.py`. Ingestion stops on a folder it does not know.

```python
"my_course": "my_course",
```

Transcripts have a folder of their own, described in [docs/modules/ingestion.md](docs/modules/ingestion.md).

**5. Build the index.** The OCR step sends pdf pages with their content in an image to the answer model.

```bash
uv run python -m kms.extraction.ocr
uv run python -m kms.ingestion.ingest
uv run python -m kms.extraction.extract
uv run python -m kms.embedding.embed
uv run python -m kms.embedding.reconcile
```

The last command ends with `Reconciliation is OK` when PostgreSQL and ChromaDB hold the same chunks. When the material changes, `uv run python tools/rebuild.py` rebuilds everything.

**6. Start the API.** Interactive docs are on `http://localhost:8000/docs`.

```bash
uv run uvicorn kms.api.main:app
```

**7. Start the page** in a second terminal, from the root of the repository:

```bash
cp frontend/.env.example frontend/.env
```

Set `KMS_API_KEY` in `frontend/.env` to the same value as in `.env`, then:

```bash
cd frontend
uv sync
uv run streamlit run src/kms_frontend/app.py
```

The page opens on `http://localhost:8501`. Every other command, with `curl` examples for the API, is in [docs/commands.md](docs/commands.md).

## Deployment

The system runs in Azure and is described with Terraform in [`infra/`](infra/). The page, the API and ChromaDB run as Container Apps, and PostgreSQL as a managed database. The page and the API are reached over HTTPS, and ChromaDB only from inside the environment.

A merge to `main` runs the linter, the format check and all tests. [`cd.yml`](.github/workflows/cd.yml) then builds both images, tags them with the commit and updates the API and the page. GitHub logs in to Azure with OIDC, so no password is stored. Azure checks `/health` every ten seconds, and Logfire receives a trace of every other request.

The stack is torn down between uses to save credits, and the repository variable `DEPLOY_ENABLED` turns the deploy job on and off. A new build gets a new address, printed by `terraform output frontend_url` in `infra/`.

## Tech stack

| Layer | Technology |
|---|---|
| Pipeline | Python 3.12, SQLAlchemy, Alembic, PyMuPDF |
| Storage | PostgreSQL 18, ChromaDB |
| Models, through Grunden.ai | `bge-m3` for embeddings, `bge-reranker-v2-m3` for reranking, `deepseek-v4.1-flash-1214` for answers, quizzes, exams and OCR |
| API | FastAPI, PydanticAI, Pydantic Logfire |
| Page | Streamlit, as a project of its own in `frontend/` |
| Operations | uv, Docker, Terraform, Azure, GitHub Actions |
| Quality | pytest, Ruff |

Why each one was chosen is in [docs/tech_stack.md](docs/tech_stack.md).

## Design decisions

- **PostgreSQL is the source of truth.** ChromaDB holds a copy that can be dropped and rebuilt at any time, and a reconciliation compares the two in both directions.
- **Content and files are separate tables.** The same slides can sit in several courses. The text is stored and embedded once and still belongs to all of them.
- **Every answer carries its sources.** The API returns the chunks the answer model was given, each with file, course and location.
- **Measure before and after.** The evaluation was in place before retrieval was changed, so every change is compared with the state before it.
- **The page talks to the API over HTTP only.** It has its own dependencies, image and tests, and the API works on its own.

## Known limitations

- **A quiz takes time.** Ten questions took 25 to 54 seconds, mostly because the model often needs a second attempt to answer in the right format.
- **Misheard words follow along.** The transcripts are speech converted to text, with errors such as "accept" for `except`.
- **No test runs the whole system.** The 359 tests, 246 for the pipeline and the API and 113 for the page, are unit tests. The databases are checked by the reconciliation.
- **One key protects the API.** There are no user accounts.

## Documentation

| | |
|---|---|
| [docs/commands.md](docs/commands.md) | Every command, grouped by what it does |
| [docs/tech_stack.md](docs/tech_stack.md) | What each technology does and why it is here |
| [docs/modules/](docs/modules/) | One page per module: [ingestion](docs/modules/ingestion.md), [extraction](docs/modules/extraction.md), [embedding](docs/modules/embedding.md), [retrieval](docs/modules/retrieval.md), [generation](docs/modules/generation.md), [evaluation](docs/modules/evaluation.md), [api](docs/modules/api.md), [frontend](docs/modules/frontend.md), [db](docs/modules/db.md) and [tests](docs/modules/tests.md) |
| [docs/prompts/](docs/prompts/) | Every version of the instructions to the language model |
| [eval/README.md](eval/README.md) | The result of every measurement, and which can be compared |

```
src/kms/       the pipeline, the search, the answers and the API
frontend/      the page, its own uv project
tests/         unit tests, one folder per module
eval/          question sets and saved measurements
infra/         the Azure stack in Terraform
alembic/       database migrations
tools/         full rebuild, and the script that drew the test set
docs/          documentation
```

## Attribution

The course material comes from the Data Engineer programme at STI and is used with written permission from the teachers behind it:

- **Kokchun Giang** - [github.com/kokchun](https://github.com/kokchun)
- **Debbie Lau** - [github.com/Db-Lau](https://github.com/Db-Lau)
- **Kristoffer Johansson** - [github.com/Krillinator](https://github.com/Krillinator) · [inspiira.se](https://inspiira.se/)

The courses are developed and delivered through [AIgineerAB](https://github.com/AIgineerAB), Kokchun's and Debbie's company, and by Kristoffer Johansson.

## License and author

The code is released under the [MIT License](LICENSE).

Johnny Hyytiäinen - [github.com/JohnnyHyytiainen](https://github.com/JohnnyHyytiainen)
