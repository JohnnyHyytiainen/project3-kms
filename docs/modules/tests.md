# Tests

Unit tests for the `kms` package in `tests/unit/`, and for the question page in `frontend/tests/unit/`. They need no Postgres, ChromaDB or network, and CI runs them on every push and pull request to `main`.

## Layout

`tests/unit/` mirrors `src/kms/`, one folder per module:

```
tests/unit/
├─ conftest.py               settings, blocks and shared fixtures for every test
├─ search_fakes.py           fakes shared by retrieval/ and api/
├─ test_hashing.py
├─ api/                      test_api.py
├─ embedding/                test_embedding.py
├─ evaluation/               test_harness.py, test_answers_evaluation.py
├─ extraction/               chunker, cleaning, extract, ocr, transcript, pdf_extractor
├─ generation/               test_agent.py, test_agent_instructions.py
├─ ingestion/                test_ingestion.py
└─ retrieval/                test_rerank.py, test_retrieval_search.py
```

`frontend/tests/unit/` holds `test_api_client.py`, `test_config.py` and `test_app.py`.

## What `conftest.py` sets up

| | |
|---|---|
| Settings | Test values for every setting, set with `setdefault` before any module imports `kms.config` |
| Model calls | `pydantic_ai.models.ALLOW_MODEL_REQUESTS = False`. A test that forgets to replace the model fails |
| Logfire | `LOGFIRE_TOKEN` is set empty, always. Nothing from a test reaches Logfire |
| `session` fixture | A new SQLite database in memory per test, with the tables ingestion writes |

## How each layer is tested

| Layer | How |
|---|---|
| Pure functions: chunker, cleaning, hashing, section builders | Plain inputs and outputs, files in pytest's `tmp_path` |
| Ingestion | Real ORM objects in the SQLite `session` |
| Embedding and retrieval | Hand-written fakes for the OpenAI client and the ChromaDB collection |
| Reranking | `httpx2.MockTransport` given to the client as `transport=` |
| Answer agent | `answer_agent.override(model=TestModel())` or a `FunctionModel` |
| API | `TestClient` with `app.dependency_overrides` in a fixture that clears them after each test. Startup is tested with `with TestClient(app)` |
| Question page | `AppTest` from Streamlit, with `ask()` replaced |

## How it runs

```bash
uv run pytest -q
uv run --directory frontend pytest -q
```

## Decisions worth knowing

- **Tests mirror the code.** A test for `src/kms/x/y.py` lives in `tests/unit/x/`. Fakes that two folders need live in the nearest shared folder; fakes with one user stay in their file.
- **A test is proven by breaking the code.** A new test is run against code broken on purpose, the way a real bug would break it, and has to fail for the right reason.
- **A value passed on is tested with two values, neither of them the default.** A default can make a test pass by accident.
- **The level is set for this project.** One test per behaviour at the edges and in the contracts, with no aim of full coverage.

## Known limitations

- **No integration tests.** Nothing runs against a real Postgres, ChromaDB or Grunden.ai in CI. The pipeline is checked end to end by `tools/rebuild.py` and its reconciliation, and the API by the evaluation scripts.
