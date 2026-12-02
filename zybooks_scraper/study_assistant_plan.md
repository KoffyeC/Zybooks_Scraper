# Build Plan: zyBooks Study Assistant CLI

## Context
This is an existing Python project. These parts already work: Canvas API calls (courses → modules → week → zyBooks section list, with range expansion like `4.1-4.5`) and Playwright login and navigation to the zyBook content explorer, where lessons are matched by `page.locator('h4')`. Extend this code rather than rewrite it. Ask before replacing working logic.

## Goal
Build a terminal REPL app, similar in feel to the Claude CLI, that goes from Canvas assignment, to zyBooks content, to AI summaries. It should track which sections are done and let the user set summary length.

## Project Structure
```
study_assistant/
├── main.py            # entry point, REPL loop
├── cli.py             # command parsing/dispatch (cmd.Cmd)
├── config.py          # load .env: CANVAS_BASE_URL, CANVAS_TOKEN, ZYBOOKS creds, ANTHROPIC_API_KEY, MODEL
├── canvas_client.py   # existing Canvas logic, refactored into functions
├── zybooks.py         # existing Playwright logic + new lesson extraction
├── summarizer.py      # AI calls (summary + Q&A)
├── prompts.py         # SUMMARY_PROMPT template (user-provided), QA_PROMPT
├── storage.py         # JSON persistence: progress, cached content, settings
└── data/              # progress.json, lessons/<course>/<section>.json, auth_state.json
```

## Data Model (`storage.py`)
```python
{
  "settings": {"word_count": 200, "course": "Coding III", "week": 5},
  "lessons": {
    "Coding III": {
      "3.14": {"title": "...", "week": 5, "extracted": True,
               "summarized": True, "completed": False,
               "summary": "...", "summary_words": 200}
    }
  }
}
```
Raw lesson content goes in `data/lessons/<course>/<section>.json`, so a lesson is never re-scraped unless the user runs `refresh`.

## CLI Commands
| Command | Behavior |
|---|---|
| `help` | List commands |
| `course [name]` | Show or select a course (lists active Canvas courses if no argument) |
| `week <n>` | Set the current week |
| `find` | Canvas → section list for the current course/week, then match in zyBooks and show the results |
| `extract [section\|all]` | Open the lesson(s) and scrape and cache the content |
| `summarize [section\|all]` | Summarize at the current word count (extracts first if needed) |
| `show <section>` | Print the stored summary |
| `status` | Table of sections for the week: extracted / summarized / completed |
| `done <section>` / `undo <section>` | Mark a section complete or incomplete |
| `words [100\|200\|300\|400\|n]` | Show or set summary length (presets, or a custom integer from 50 to 1000) |
| `ask <question>` | Q&A grounded only in the cached content for the current week (or `ask 3.14 <q>` for one section) |
| `refresh [section]` | Force a re-scrape |
| `clear` | Clear the screen |
| `quit` / `exit` | Save and exit |

Use `cmd.Cmd` from the standard library (it handles the prompt loop, `help`, and tab completion). `rich` is optional, for tables and colored status output. The prompt should show context, e.g. `[Coding III | Wk 5 | 200w] >`.

## Lesson Extraction (`zybooks.py`)
For each matched `h4`: click it to open the lesson, wait for the content to load, then collect text from the main content container. That includes headings, paragraphs, lists, code blocks, figure captions, and participation and challenge activity prompts with their question text. Skip navigation elements and buttons. Return `{"section", "title", "content"}`.

Reuse the login by saving `storage_state` to `data/auth_state.json`. Make headless mode configurable. Add waits and timeouts, and catch errors per lesson so a single failure doesn't abort the batch.

## AI (`summarizer.py`)
- Use the Anthropic Python SDK, with the model taken from `.env`.
- Make one API call per lesson.
- `SUMMARY_PROMPT` in `prompts.py` contains `{word_count}`, `{section}`, `{title}`, `{content}`:
  ```
  <<< PASTE USER'S SUMMARIZATION PROMPT HERE >>>
  Target length: approximately {word_count} words.
  ```
- The AI only summarizes and answers questions. It never picks the course, week, or sections.
- If the content is very long, truncate or chunk it before sending.

## Build Order
1. Refactor the existing Canvas and Playwright code into `canvas_client.py` and `zybooks.py` as plain functions. Verify that `find` works.
2. Add `storage.py` and the `status`, `done`, `undo`, `words` commands, plus the REPL shell.
3. Implement lesson extraction and caching (`extract`).
4. Implement `summarize` and `show`.
5. Implement `ask`.
6. Polish: error messages, tab completion, `requirements.txt`, README with setup steps (`playwright install chromium`, `.env` template).

## Acceptance Criteria
- `python main.py` launches the REPL, and every command listed above works.
- Settings and progress persist between runs.
- Changing `words` affects only future summaries. Each stored summary records its own word count.
- `status` clearly separates completed sections from remaining ones.
- No credentials are hardcoded, and `.env` and `data/` are in `.gitignore`.