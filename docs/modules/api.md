# API

The FastAPI app in `src/kms/api/`, and the settings in `src/kms/config.py` that every module reads. The API has seven endpoints, creates its clients once when the server starts, and protects every endpoint except `/health` with an API key.

## Files

| File | Contents |
|---|---|
| `src/kms/api/main.py` | `lifespan()`, the Logfire setup, `app`, `GET /health`, and one `include_router()` per router |
| `src/kms/api/dependencies.py` | What the endpoints receive through `Depends`: the session, the clients and `get_course_tags()`. The checks `require_api_key()` and `require_known_courses()` |
| `src/kms/api/schemas.py` | The request and response models, and `Language` |
| `src/kms/api/routers/courses.py` | `GET /courses` |
| `src/kms/api/routers/search.py` | `GET /search` |
| `src/kms/api/routers/ask.py` | `POST /ask` |
| `src/kms/api/routers/quiz.py` | `POST /quiz` |
| `src/kms/api/routers/exam.py` | `POST /exam/question` and `POST /exam/grade` |
| `src/kms/config.py` | `Settings`, read from `.env` with pydantic-settings, and the one instance `settings` that every module imports. `database_url` builds the Postgres address in one place |

The imports go in one direction:

```
main.py  ->  routers/  ->  dependencies.py and schemas.py
```

A new endpoint goes in the router for its area. A new area gets its own file in `routers/`, with a `router` that carries `require_api_key`, and one `include_router()` in `main.py`.

## Endpoints

| Endpoint | Key | Input | Output |
|---|---|---|---|
| `GET /health` | no | Nothing | `{"status": "ok"}` when the process answers. It says nothing about Postgres, ChromaDB or Grunden.ai |
| `GET /courses` | yes | Nothing | `courses`: every course tag in Postgres, sorted |
| `GET /search` | yes | `q`, the question, `k`, 1 to 20, default 5, and `courses`, optional, repeated once per course | `question` and `hits`: the `k` nearest chunks in ChromaDB's order |
| `POST /ask` | yes | JSON body with `question`, `k`, 1 to 20, default 5, and `courses`, an optional list | `question`, `answer` and `sources`: the `k` hits that reached the answer model, after reranking |
| `POST /quiz` | yes | JSON body with `course` and `topic`, both optional, `count`, 1 to 10, default 5, and `language`, `Swedish` (default) or `English` | `course`, `topic` and `questions`: multiple-choice questions, each with four shuffled `options`, `correct_answer`, `explanation` and its `source` |
| `POST /exam/question` | yes | JSON body with `course` and `topic`, both optional, `language`, and `history`, the earlier turns of the exam, at most 30 | `question` and its `source`, both `null` when there is no question |
| `POST /exam/grade` | yes | JSON body with `question`, `answer`, 1 to 2000 characters, `document_id` and `chunk_index` of the question's source, and `language` | `feedback` and `verdict`: `correct`, `partly correct` or `incorrect` |

Without `courses`, `/search` and `/ask` search every course, and `/quiz` and `/exam/question` do the same without `course`. A course that is not in Postgres gives 422, and the message names it.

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
  -> require_known_courses(): a chosen course is in Postgres, otherwise 422
  -> find_course_sources()
     with a topic: search() and rerank(), the 10 best chunks
     without a topic: random_hits(), 20 random chunks
  -> generate_quiz(): one call to the answer model, two when the first answer is refused
  -> QuizResponse: the questions, with their options in random order
```

The list of questions can be shorter than `count`, and it is empty when the course does not cover the topic. An answer refused twice gives 500.

## One turn in an exam, in order

```
POST /exam/question with X-API-Key
  -> require_api_key() and require_known_courses(), the same as /quiz
  -> find_course_sources(), the same as /quiz
  -> generate_exam_question(): one call to the answer model, with the earlier turns in the prompt
  -> ExamQuestionResponse: the question and its source

the student writes an answer

POST /exam/grade with X-API-Key
  -> require_api_key()
  -> get_source(): the text of the question's source from Postgres, otherwise 404
  -> generate_exam_grade(): one call to the answer model
  -> ExamGrade: the feedback and the verdict
```

The page keeps the turns and sends them back as `history`, so the API stores nothing about an exam.

## Startup

`lifespan()` runs before the server takes any request:

1. Creates the database engine and instruments it for Logfire.
2. Creates the embedding client and the rerank client, one each for the whole process.
3. Opens the ChromaDB collection `kms_chunks`. A missing collection stops the server.
4. Makes one embedding call to confirm the key, the model and the dimension.

When the server stops, the engine and the rerank client are closed.

## The API key

The key is read from the `X-API-Key` header and compared with `KMS_API_KEY` in constant time with `secrets.compare_digest`. A missing or wrong key gives 401. `KMS_API_KEY` must be at least 32 characters, or the server does not start. `/health` and `/docs` need no key.

Each router carries the check, so it covers every endpoint in its file and runs before the endpoint.

## Observability

Logfire is configured at the top of `main.py` with the service name `kms-api`, and sends only when `LOGFIRE_TOKEN` is set. It traces every request except `/health`, the answer agent, every outgoing HTTP call and every database query. The pipeline scripts never import `main.py`, and `tests/unit/conftest.py` keeps the tests from sending.

## How it runs

```bash
uv run uvicorn kms.api.main:app --reload
```

In the container, `uvicorn` serves the app on port 8000. See [commands.md](../commands.md#9-container-images).

## Decisions worth knowing

- **One router per area.** Each file in `routers/` holds the endpoints for one area and the imports they need. An endpoint takes the request, calls the functions that do the work and shapes the response.
- **The shared dependencies have their own module.** `main.py` imports the routers, and the routers import `dependencies.py`, so no module waits for another that is half loaded.
- **`find_course_sources()` sits in `kms.retrieval`.** It chooses the sources for a quiz or an exam and knows nothing about HTTP. See [retrieval](retrieval.md).
- **The clients are created once, at startup.** Each client keeps a pool of connections, and creating one per request would throw the pool away every time.
- **The collection is opened with `get_collection`.** A search must never create an empty index, so a missing collection stops the server at startup.
- **Endpoints receive their session and clients through `Depends`.** Tests swap them with `app.dependency_overrides` and run every endpoint with no Postgres, ChromaDB or network.
- **`/search` returns ChromaDB's order, `/ask` reranks.** `/search` shows what the vector search finds on its own.
- **A chosen course is checked against Postgres.** `get_course_tags()` is a dependency like the session, so tests swap it with `app.dependency_overrides`. An unknown course stops the request before any call to ChromaDB or Grunden.ai.
- **`/quiz` returns the correct answers together with the questions.** The page corrects an answer by comparing two texts, with no call per question. The page runs on the server, so an answer reaches the browser when the view draws it.
- **The options are shuffled in the API.** The view reruns on every click, and the order stays the same because it is part of the saved quiz.
- **The exam lives on the page.** Each call to `/exam/question` carries the earlier turns, and the API needs no session or table for them. The limits of 30 turns and 2000 characters per answer keep the size of the prompts down.
- **`/exam/grade` reads the source from Postgres.** The page sends the two numbers that identify the chunk, so the answer is judged against the stored text. A rebuild between the question and the answer can remove the chunk, which gives 404.
- **One API key for the whole API.** The KMS is one service with one kind of user, so a key in a header covers it. Per-user keys are a known limitation, see [db](db.md#known-limitations).
