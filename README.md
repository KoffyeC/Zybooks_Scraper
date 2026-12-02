# zyBooks Study Assistant

A terminal app that finds this week's zyBooks readings from Canvas, pulls the lesson text, and writes AI summaries.
It remembers which sections you've finished.

**No passwords or API keys are stored in this code.** The first time you run the app, it asks for yours in the terminal.

## What you need

- **Python 3.11 or newer**: [python.org/downloads](https://www.python.org/downloads/)
- **A Canvas access token**: in Canvas, go to **Account → Settings → New Access Token**
- **Your zyBooks email and password**
- **An AI API key**, either one:
  - Gemini (free tier): [aistudio.google.com](https://aistudio.google.com) → **Get API key**
  - Anthropic Claude: [platform.claude.com](https://platform.claude.com) → **API keys**

## Install (one time)

Open a terminal and run these lines one at a time.

**Mac / Linux**
```
git clone https://github.com/KoffyeC/Zybooks_Scraper.git
cd Zybooks_Scraper/zybooks_scraper/study_assistant
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
```

**Windows (PowerShell)**
```
git clone https://github.com/KoffyeC/Zybooks_Scraper.git
cd Zybooks_Scraper\zybooks_scraper\study_assistant
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
playwright install chromium
```

## Run

```
python main.py
```

The first time, the app asks for your Canvas address, Canvas token, zyBooks login, and AI key.
Passwords and keys stay hidden while you type.
It then asks if you want to save them **on your computer only**, so you don't have to type them again.
They are never uploaded to GitHub. To change them later, type `setup` in the app.

Next time, open a terminal in the same folder and run:
- Mac / Linux: `source .venv/bin/activate`, then `python main.py`
- Windows: `.venv\Scripts\Activate.ps1`, then `python main.py`

## Example session

```
> course coding         pick the course
> week 5                pick the week
> find                  get this week's sections from Canvas and zyBooks
> summarize all         write summaries
> show 3.14             read one summary
> ask 3.14 why is quicksort's worst case O(N^2)?
> done 3.14             mark it finished
> status                see what's left
> quit
```

## Commands

| Command | What it does |
|---|---|
| `help` | List commands |
| `setup` | Enter or change your logins and keys |
| `course [name]` | Pick a course (`coding` or `software`). With no name, lists your Canvas courses |
| `week <n>` | Pick the week |
| `find` | Get the week's zyBooks sections from Canvas |
| `extract [section\|all]` | Save lesson text from zyBooks |
| `summarize [section\|all]` | Write AI summaries |
| `show <section>` | Show a summary |
| `ask [section] <question>` | Ask a question about the readings |
| `status` | Show finished and remaining sections |
| `done <section>` / `undo <section>` | Mark a section finished or not |
| `words [n]` | Set summary length (50–1000 words). Summaries are never longer than this |
| `refresh [section\|all]` | Re-download lesson text |
| `save` | Save progress (a `*` in the prompt means unsaved changes) |
| `quit` | Exit (asks to save if needed) |

## Good to know

- You can type commands straight from the terminal too, like `python main.py status`.
  For questions, leave out the `?` or put the whole command in quotes:
  `python main.py "ask what is a linked list?"`. (On Mac/Linux, a bare `?` confuses the terminal itself, before the app even starts.
  Inside the app, `?` is fine.)

- The app only knows two courses (Coding III and Software Engineering), and you need to be enrolled in them on zyBooks.
  The course links are in `zybooks.py`.
- Your progress, cached lessons, and saved zyBooks login go in a `data/` folder on your computer. It is never uploaded.
- Prefer environment variables? Set `CANVAS_BASE_URL`, `CANVAS_TOKEN`, `ZYBOOKS_EMAIL`, `ZYBOOKS_PASSWORD`, `AI_PROVIDER`, and `GEMINI_API_KEY` or `ANTHROPIC_API_KEY`, and the app won't ask.
  `.env.example` lists every option.

## Troubleshooting

| Problem | Fix |
|---|---|
| Canvas 404 | Your Canvas address is wrong. Use the one in your browser. Type `setup` to fix it |
| Canvas 401 | Your token expired. Make a new one and type `setup` |
| zyBooks login fails | Delete `data/auth_state.json`, check your login with `setup`, and try again |
| A lesson times out | Run `extract <section>` again |
| Gemini "high demand" (503) | Wait a minute and try again |
| `playwright: command not found` | Your virtual environment isn't active. Run the `activate` line from Install |
