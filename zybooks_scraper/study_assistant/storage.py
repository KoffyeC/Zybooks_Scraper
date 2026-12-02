# JSON persistence: settings, per-section progress, and cached lesson content.
#
# data/progress.json holds:
#   {
#     "settings": {"word_count": 200, "course": "Coding III", "week": 5},
#     "weeks":    {"Coding III": {"5": {"reading": "...", "sections": [...], "missing": [...]}}},
#     "lessons":  {"Coding III": {"3.14": {"title": "...", "week": 5, "extracted": true,
#                                          "summarized": true, "completed": false,
#                                          "summary": "...", "summary_words": 200}}}
#   }
# Raw lesson content goes in data/lessons/<course>/<section>.json.
import json
import os
import re
import tempfile

import config

PROGRESS_PATH = config.DATA_DIR / "progress.json"
LESSONS_DIR = config.DATA_DIR / "lessons"

DEFAULT_SETTINGS = {"word_count": 200, "course": None, "week": None}
DEFAULT_LESSON = {"title": "", "week": None, "extracted": False, "summarized": False,
                  "completed": False, "summary": None, "summary_words": None}


def _write_json(path, data):
    # Write to a temp file first, then swap it in, so a crash can't leave half a file behind
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def _read_json(path, default):
    if not path.exists():
        return default
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError) as error:
        print(f"Warning: could not read {path} ({error}). Starting fresh for this file.")
        return default


class Store:
    def __init__(self, path=PROGRESS_PATH, lessons_dir=LESSONS_DIR):
        self.path = path
        self.lessons_dir = lessons_dir
        data = _read_json(path, {})
        self.settings = {**DEFAULT_SETTINGS, **data.get("settings", {})}
        self.weeks = data.get("weeks", {})
        self.lessons = data.get("lessons", {})
        # True when settings/progress changed since the last save()
        self.dirty = False

    def save(self):
        _write_json(self.path, {"settings": self.settings, "weeks": self.weeks, "lessons": self.lessons})
        self.dirty = False

    # --- settings ---
    @property
    def course(self):
        return self.settings.get("course")

    @property
    def week(self):
        return self.settings.get("week")

    @property
    def word_count(self):
        return self.settings.get("word_count", 200)

    def set_setting(self, key, value):
        if self.settings.get(key) != value:
            self.settings[key] = value
            self.dirty = True

    # --- week section lists (from `find`) ---
    def set_week_sections(self, course, week, reading, sections, matches, missing):
        titles = {m["section"]: m["title"] for m in matches}
        self.weeks.setdefault(course, {})[str(week)] = {
            "reading": reading, "sections": sections, "missing": missing,
        }
        for section in sections:
            lesson = self.lesson(course, section, create=True)
            lesson["week"] = int(week)
            if section in titles:
                lesson["title"] = titles[section]
        self.dirty = True

    def week_info(self, course, week):
        if course is None or week is None:
            return None
        return self.weeks.get(course, {}).get(str(week))

    # --- lessons ---
    def lesson(self, course, section, create=False):
        course_lessons = self.lessons.get(course, {})
        if section in course_lessons:
            return course_lessons[section]
        if not create:
            return None
        entry = dict(DEFAULT_LESSON)
        self.lessons.setdefault(course, {})[section] = entry
        self.dirty = True
        return entry

    def update_lesson(self, course, section, **fields):
        entry = self.lesson(course, section, create=True)
        if any(entry.get(k) != v for k, v in fields.items()):
            entry.update(fields)
            self.dirty = True
        return entry

    # --- cached raw content (a cache, so it's written to disk right away, not on save()) ---
    def content_path(self, course, section):
        safe_course = re.sub(r"[^\w.-]+", "_", course)
        return self.lessons_dir / safe_course / f"{section}.json"

    def load_content(self, course, section):
        path = self.content_path(course, section)
        return _read_json(path, None) if path.exists() else None

    def save_content(self, course, section, record):
        _write_json(self.content_path(course, section), record)
