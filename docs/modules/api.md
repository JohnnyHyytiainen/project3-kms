# API

The FastAPI app in `src/kms/api/main.py`, and the settings in `src/kms/config.py` that every module reads. The API has five endpoints, creates its clients once when the server starts, and protects every endpoint except `/health` with an API key.

## Files

| File | Contents |
|---|---|
| `src/kms/api/main.py` | `lifespan()`, the Logfire setup, the dependencies handed out with `Depends`, `require_api_key()`, `get_course_tags()`, `require_known_courses()`, the request and response models, and the five endpoints |
| `src/kms/config.py` | `Settings`, read from `.env` with pydantic-settings, and the one instance `settings` that every module imports. `database_url` builds the Postgres address in one place |

## Endpoints

| Endpoint | Key | Input | Output |
|---|---|---|---|
| `GET /health` | no | Nothing | `{"status": "ok"}` when the process answers. It says nothing about Postgres, ChromaDB or Grunden.ai |
| `GET /courses` | yes | Nothing | `courses`: every course tag in Postgres, sorted |
| `GET /search` | yes | `q`, the question, `k`, 1 to 20, default 5, and `courses`, optional, repeated once per course | `question` and `hits`: the `k` nearest chunks in ChromaDB's order |
| `POST /ask` | yes | JSON body with `question`, `k`, 1 to 20, default 5, and `courses`, an optional list | `question`, `answer` and `sources`: the `k` hits that reached the answer model, after reranking |
| `POST /quiz` | yes | JSON body with `course`, `topic`, optional, `count`, 1 to 10, default 5, and `language`, `Swedish` (default) or `English` | `course`, `topic` and `questions`: multiple-choice questions, each with four shuffled `options`, `correct_answer`, `explanation` and its `source` |

Without `courses`, `/search` and `/ask` search every course. A course that is not in Postgres gives 422, and the message names it.

Interactive docs are on `/docs`. Examples with `curl` are in [commands.md](../commands.md#5-api).

## One request to `/ask`, in order

```
POST /ask with X-API-Key
  -> require_api_key(): compared with KMS_API_KEY, otherwise 401
  -> require_known_courses(): every chosen course is in Postgres, otherwise 422
  -> search(): 32 candidates from ChromaDB and Postgres, within the chosen courses
  -> rerank(): the first k after reranking
  -> generate_answer(): one call to the answer model
  -> AskResponse: question, answer, sources
```

## One request to `/quiz`, in order

```
POST /quiz with X-API-Key
  -> require_api_key(): compared with KMS_API_KEY, otherwise 401
  -> require_known_courses(): the course is in Postgres, otherwise 422
  -> with a topic: search() and rerank(), the 10 best chunks
     without a topic: random_hits(), 20 random chunks from the course
  -> generate_quiz(): one call to the answer model, two when the first answer is refused
  -> QuizResponse: the questions, with their options in random order
```

The list of questions can be shorter than `count`, and it is empty when the course does not cover the topic. An answer refused twice gives 500.

## Startup

`lifespan()` runs before the server takes any request:

1. Creates the database engine and instruments it for Logfire.
2. Creates the embedding client and the rerank client, one each for the whole process.
3. Opens the ChromaDB collection `kms_chunks`. A missing collection stops the server.
4. Makes one embedding call to confirm the key, the model and the dimension.

When the server stops, the engine and the rerank client are closed.

## The API key

The key is read from the `X-API-Key` header and compared with `KMS_API_KEY` in constant time with `secrets.compare_digest`. A missing or wrong key gives 401. `KMS_API_KEY` must be at least 32 characters, or the server does not start. `/health` and `/docs` need no key.

## Observability

Logfire is configured at the top of `main.py` with the service name `kms-api`, and sends only when `LOGFIRE_TOKEN` is set. It traces every request, the answer agent, every outgoing HTTP call and every database query. The pipeline scripts never import `main.py`, and `tests/unit/conftest.py` keeps the tests from sending.

## How it runs

```bash
uv run uvicorn kms.api.main:app --reload
```

In the container, `uvicorn` serves the app on port 8000. See [commands.md](../commands.md#9-container-images).

## Decisions worth knowing

- **The clients are created once, at startup.** Each client keeps a pool of connections, and creating one per request would throw the pool away every time.
- **The collection is opened with `get_collection`.** A search must never create an empty index, so a missing collection stops the server at startup.
- **Endpoints receive their session and clients through `Depends`.** Tests swap them with `app.dependency_overrides` and run every endpoint with no Postgres, ChromaDB or network.
- **`/search` returns ChromaDB's order, `/ask` reranks.** `/search` shows what the vector search finds on its own.
- **A chosen course is checked against Postgres.** `get_course_tags()` is a dependency like the session, so tests swap it with `app.dependency_overrides`. An unknown course stops the request before any call to ChromaDB or Grunden.ai.
- **`/quiz` returns the correct answers together with the questions.** The page corrects an answer by comparing two texts, with no call per question. The page runs on the server, so an answer reaches the browser when the view draws it.
- **The options are shuffled in the API.** The view reruns on every click, and the order stays the same because it is part of the saved quiz.
- **One API key for the whole API.** The KMS is one service with one kind of user, so a key in a header covers it. Per-user keys are a known limitation, see [db](db.md#known-limitations).
