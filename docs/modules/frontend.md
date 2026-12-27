# Frontend

The page a student uses, written in Streamlit in `frontend/`. It is a uv project of its own with its own lockfile, image and tests, and it talks to the [API](api.md) over HTTP only.

![The first page, a web of courses and topics around the logo](../images/first_page.webp)

## The views

| View | File | What it does |
|---|---|---|
| **Omni-Schola** | `app_pages/home.py` | The first page: a web of the 15 courses and 45 topics. A click opens a description, and its button leads to the question view |
| **Ask questions to your data** | `app_pages/ask.py` | A question in the chat box, an answer with its sources, and the questions of the visit as a history. The search can be limited to one or more courses |
| **Quiz** | `app_pages/quiz.py` | Five multiple-choice questions, one at a time, with an explanation and the source after each answer, and a result at the end |
| **Exam** | `app_pages/exam.py` | One open question at a time. The written answer is graded, and the turns so far steer the next question |

## Files

Paths are relative to `frontend/`.

| File | Contents |
|---|---|
| `src/kms_frontend/app.py` | The frame: creates the client, lists the views and draws the menu in the header |
| `src/kms_frontend/app_pages/` | One file per view |
| `src/kms_frontend/api_client.py` | `build_client()`, one function per endpoint, and `ApiError`. Every call goes through `_request()` |
| `src/kms_frontend/cache.py` | `get_client()`, one client per server process, and `load_courses()`, the course list kept for one hour |
| `src/kms_frontend/components.py` | Parts that several views draw: `course_picker()`, `format_location()`, `plain_text()` and `source_card()` |
| `src/kms_frontend/config.py` | `Settings`: `KMS_API_URL`, `KMS_API_KEY` and `KMS_API_TIMEOUT` |
| `src/kms_frontend/topic_web/` | The web on the first page, described below |
| `src/kms_frontend/static/` | The typeface Chakra Petch in two weights, with its license, the SIL Open Font License |
| `.streamlit/config.toml` | The theme of every view: colors, typeface and heading sizes |
| `Dockerfile` | The image, built from `frontend/` |

## One question, in order

```
the student writes a question
  -> ask.py: saved in the history and drawn at once
  -> ask() in api_client.py: POST /ask with X-API-Key and the chosen courses
  -> an answer: drawn with one card per source, and saved in the history
     an ApiError: its message is saved and drawn in place of the answer
```

Streamlit runs the whole file again on every click. What has to survive a run is kept in `st.session_state`: the history, the quiz and the exam. It lives during the visit and ends with it.

## The web on the first page

![The topic dbt, with the two courses that mention it](../images/first_page_topic.webp)

| File in `topic_web/` | Contents |
|---|---|
| `web.json` | The courses, the topics with their group and description, and the links |
| `graph.html`, `graph.css`, `graph.js` | The canvas, the description box and the drawing |
| `logo.webp` | The logo in the middle |
| `__init__.py` | `load_web()` reads the data, and `show_topic_web()` hands the files to Streamlit and returns the choice made with the button |

**What a link means.** A course is linked to a topic when at least three of its files mention the topic at least three times each. The description shows the count, such as "22 of 63 files in the course mention it". Files with the same content in one course count once, web addresses are left out, and the text that the OCR step read from images is included. Two courses are linked, with a dashed line, when they share at least six lectures or files. The numbers were counted on 2026-12-27.

**What the button does:**

| Click on | The question view opens with |
|---|---|
| A topic | "Explain the basics of ..." asked in every course |
| A link to a topic | The same question, asked in that course |
| A course, or a link between two courses | The courses chosen and an empty chat box |

`graph.js` runs in the browser. It sends the choice to Python with `setTriggerValue`, `home.py` saves it in `st.session_state.web_choice`, and `ask.py` takes it out with `pop()`, so the question is asked once.

**Changing the look.** Three values at the top of `graph.js` set the strength of the colors and the size of the nodes: `NEON`, `COURSE_SIZE` and `TOPIC_SIZE`. Names and descriptions are edited in `web.json`.

**Who wrote it.** The first page and the theme are Johnny Hyytiäinen's idea, and he decided how they look and what they show. The code was written by Claude, an AI model from Anthropic: the files in `topic_web/`, `home.py`, `.streamlit/config.toml`, and the lines in `app.py`, `ask.py` and `components.py` that connect them to the rest.

## Reads and writes

| | |
|---|---|
| **Reads** | `frontend/.env` or the environment, once per server process, and `web.json` |
| **Calls** | `/courses`, `/ask`, `/quiz`, `/exam/question` and `/exam/grade` |
| **Writes** | Nothing. The history, the quiz and the exam live in the memory of the server during the visit |

## How it runs

```bash
cd frontend
uv run streamlit run src/kms_frontend/app.py
```

Streamlit reads `.streamlit/config.toml` from the folder it is started in, which is `frontend/` on a computer and `/app` in the image. Setup is described in [commands.md](../commands.md#6-question-page).

## Decisions worth knowing

- **The page imports nothing from `kms`.** It can be started, stopped and deployed on its own, and the API has no knowledge of it.
- **The key stays on the server.** The page calls the API from Python, so the key never reaches the browser.
- **All HTTP goes through `_request()`.** Timeouts, status codes and logging are handled in one place, and a view only meets an answer or an `ApiError`.
- **Two time limits.** Connecting has a fixed limit of 5 seconds and the answer has `KMS_API_TIMEOUT`, 60 seconds by default. An API that is down shows quickly, and a slow quiz still gets its time.
- **The client is created before the view.** A setting that is wrong shows on every view at the first visit.
- **An error is part of the history.** The student sees the same thing after the next question as before it.
- **The text of the model is escaped in the quiz and the exam.** `plain_text()` keeps names such as `__init__` as they are written, on buttons and in headings.
- **The web is a component of its own.** Streamlit has a built-in way to draw HTML, CSS and JavaScript, so the page needs no graph library.
- **The links come from the material.** They are counted from the text of the files, so a line in the web can be traced to the files behind it.

## Known limitations

- **The web is made for a computer screen.** It has not been tried on a phone.
- **A link counts mentions.** How deep a course goes into a topic is not measured.
- **The web is a fixed picture of the material.** New material needs a new count and a change in `web.json`.
- **The drawing has no automated tests.** The tests cover `web.json` and the way from the button to the question. The drawing was checked in Chrome.
- **Some names appear twice.** Python, Data modeling and Data warehouse are both a course and a topic. A course has a ring, and a topic is a filled dot.
- **A new visit starts empty.** The history, the quiz and the exam are not saved between visits.
