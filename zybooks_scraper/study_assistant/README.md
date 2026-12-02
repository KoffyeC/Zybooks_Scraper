# zyBooks Study Assistant

A terminal app that goes from your Canvas week, to the matching zyBooks lessons, to AI summaries.
It remembers which sections you've finished and lets you choose how long summaries are.

## Setup

1. From this folder, with your virtual environment active:
   ```
   pip install -r requirements.txt
   playwright install chromium
   ```
2. Copy `.env.example` to `.env` and fill it in:

   | Setting | What it is |
   |---|---|
   | `CANVAS_BASE_URL` | Your Canvas address, e.g. `https://yourschool.instructure.com` |
   | `CANVAS_TOKEN` | Canvas → Account → Settings → **New Access Token** |
   | `ZYBOOKS_EMAIL`, `ZYBOOKS_PASSWORD` | Your zyBooks login |
   | `AI_PROVIDER` | `gemini` or `anthropic` |
   | `GEMINI_API_KEY` | From aistudio.google.com → Get API key (when `AI_PROVIDER=gemini`) |
   | `ANTHROPIC_API_KEY` | From platform.claude.com (when `AI_PROVIDER=anthropic`) |
   | `MODEL` | Optional. Blank = `gemini-3.8-flash` or `claude-opus-5-5` |
   | `HEADLESS` | `false` to watch the browser work |

   `.env` and `data/` are git-ignored. Never commit them.
3. Run it:
   ```
   python main.py
   ```
4. Optional: make a `study` command that works from any folder, with no venv activation needed.
   Create `~/.local/bin/study` (any folder on your PATH works) containing:
   ```
   #!/bin/zsh
   exec "/path/to/venv/bin/python" "/path/to/study_assistant/main.py" "$@"
   ```
   Then run `chmod +x ~/.local/bin/study`. Now `study` opens the app, and `study status`
   (or any other command) runs that one command and exits.

## Typical session

```
[no course | Wk - | 200w] > course coding
[Coding III | Wk - | 200w] > week 5
[Coding III | Wk 5 | 200w] > find            # Canvas → section list → matched in zyBooks
[Coding III | Wk 5 | 200w] > summarize all   # extracts any uncached lessons first
[Coding III | Wk 5 | 200w] > show 3.14
[Coding III | Wk 5 | 200w] > ask 3.14 why is quicksort's worst case O(N^2)?
[Coding III | Wk 5 | 200w] > done 3.14
[Coding III | Wk 5 | 200w] > status
```

## Commands

| Command | What it does |
|---|---|
| `help [command]` | List commands |
| `course [name]` | Show or select a course (`coding`, `software`). No name lists your active Canvas courses |
| `week <n>` | Set the current week |
| `find` | Get the week's zyBooks sections from Canvas and match them in zyBooks |
| `extract [section\|all]` | Scrape and cache lesson text. Cached lessons are skipped |
| `summarize [section\|all]` | Summarize at the current word count. Extracts first if needed |
| `show <section>` | Print a stored summary |
| `status` | Remaining vs completed sections, with extracted/summarized marks |
| `done <section>` / `undo <section>` | Mark complete / incomplete |
| `words [100\|200\|300\|400\|n]` | Show or set summary length (50–1000). Only affects new summaries |
| `ask [section] <question>` | Ask anything. The week's cached readings (or one section's) are used as context, and answers link back to them where relevant |
| `refresh [section\|all]` | Re-scrape even if cached |
| `save` | Save your settings and progress |
| `clear` | Clear the screen |
| `quit` / `exit` | Exit. If you have unsaved changes, it asks whether to save first (Ctrl+C does the same) |

## Saving

Changes to settings and progress (course, week, words, done/undo, summaries) are kept in memory until you `save`.
A `*` in the prompt, like `[Coding III | Wk 5 | 200w]* >`, means you have unsaved changes.
Quitting with unsaved changes asks `Save before quitting? (y/n)`. Lesson text copied from zyBooks is cached on disk right away either way.
One-off commands like `study done 3.14` save automatically.

## Where things are stored

- `data/progress.json`: settings, each week's section list, and per-section progress and summaries
- `data/lessons/<course>/<section>.json`: cached lesson text (re-scraped only by `refresh`)
- `data/auth_state.json`: saved zyBooks login, so later runs skip signing in. Delete it to force a fresh login

## Files

| File | Job |
|---|---|
| `main.py` | Entry point |
| `cli.py` | The REPL commands (`cmd.Cmd`) |
| `config.py` | Reads `.env` |
| `canvas_client.py` | Canvas API: course → modules → week → section list |
| `zybooks.py` | Playwright: login, content explorer matching, lesson extraction |
| `summarizer.py` | AI calls for summaries and Q&A (Gemini or Claude) |
| `prompts.py` | The summary prompt and Q&A prompt |
| `storage.py` | JSON persistence |

## Troubleshooting

- **Canvas 404**: `CANVAS_BASE_URL` is wrong. Use the address you see in your browser on Canvas.
- **Canvas 401**: the token expired. Make a new one.
- **Gemini 503 "high demand"**: the app already retries a few times. If it still fails, try again later or set `MODEL=gemini-3.1-flash-lite`.
- **A lesson times out**: each lesson is retried once. Run `extract <section>` again, or set `HEADLESS=false` to watch.
- **zyBooks login problems**: delete `data/auth_state.json` and run `find` again.
