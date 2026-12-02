# Command parsing and dispatch for the REPL (cmd.Cmd handles the loop, `help`, and tab completion).
import cmd
import os
import re
import sys

from rich.console import Console
from rich.markdown import Markdown
from rich.markup import escape
from rich.table import Table

import canvas_client
import config
import storage
import textfix

console = Console()

COMMAND_ORDER = ["help", "course", "week", "find", "extract", "summarize", "show", "status",
                 "done", "undo", "words", "ask", "refresh", "setup", "save", "clear", "quit"]

WORD_PRESETS = [100, 200, 300, 400]
WORD_MIN, WORD_MAX = 50, 1000


def normalize_section(text):
    """'3.14' -> '3.14', '03.4' -> '3.4'. Returns None if it isn't a section number."""
    match = re.fullmatch(r"\s*(\d+)\.(\d+)\s*", text or "")
    if not match:
        return None
    return f"{int(match.group(1))}.{int(match.group(2))}"


def error(message):
    console.print(f"[red]Error:[/red] {escape(str(message))}")


def mark(flag):
    return "[green]✓[/green]" if flag else "[dim]·[/dim]"


class StudyShell(cmd.Cmd):
    intro = "zyBooks Study Assistant. Type 'help' to list commands, 'quit' to exit."

    def __init__(self, store=None):
        super().__init__()
        self.store = store or storage.Store()
        self.update_prompt()

    # ---------- helpers ----------
    def update_prompt(self):
        course = self.store.course or "no course"
        week = f"Wk {self.store.week}" if self.store.week is not None else "Wk -"
        unsaved = "*" if self.store.dirty else "" # * = unsaved changes
        self.prompt = f"[{course} | {week} | {self.store.word_count}w]{unsaved} > "

    def preloop(self):
        console.print() # Space after the intro line

    def precmd(self, line):
        if line.strip() and line.strip() != "EOF":
            console.print() # Blank line between the typed command and its output
        return line

    def postcmd(self, stop, line):
        self.update_prompt()
        if line.strip() and not stop:
            console.print() # Blank line between the output and the next prompt
        return stop

    def emptyline(self):
        pass # Don't repeat the last command when the user just presses Enter

    def onecmd(self, line):
        # One bad command (or an unexpected error) shouldn't crash the whole app
        try:
            return super().onecmd(line)
        except KeyboardInterrupt:
            console.print("\n[dim]Cancelled.[/dim]")
        except Exception as e:
            error(f"{type(e).__name__}: {e}")

    def do_help(self, arg):
        """help [command]  List commands, or show help for one."""
        if arg.strip():
            return super().do_help(arg)
        table = Table(show_header=False, box=None, padding=(0, 2))
        for name in COMMAND_ORDER:
            usage, _, description = (getattr(self, f"do_{name}").__doc__ or "").partition("  ")
            table.add_row(f"[bold]{escape(usage)}[/bold]", escape(description))
        console.print(table)
        console.print("[dim]Tab completes commands and section numbers. `help <command>` for one command.[/dim]")

    def get_names(self):
        return [n for n in super().get_names() if n != "do_EOF"] # Hide EOF (Ctrl-D) from help/completion

    def default(self, line):
        error(f"Unknown command: {line.split()[0]}. Type 'help' to list commands.")

    def require_course(self):
        if not self.store.course:
            error("No course selected. Use `course <name>` first, e.g. `course coding 3`.")
            return False
        return True

    def require_course_and_week(self):
        if not self.require_course():
            return False
        if self.store.week is None:
            error("No week set. Use `week <n>` first, e.g. `week 5`.")
            return False
        return True

    def week_sections(self):
        """The current week's section list from the last `find`, or None (with a message)."""
        info = self.store.week_info(self.store.course, self.store.week)
        if not info:
            error(f"No sections saved for {self.store.course} week {self.store.week} yet. Run `find` first.")
            return None
        return info["sections"]

    def complete_sections(self, text, *ignored):
        info = self.store.week_info(self.store.course, self.store.week) or {}
        options = list(info.get("sections", [])) + ["all"]
        return [s for s in options if s.startswith(text)]

    # ---------- commands ----------
    def do_course(self, arg):
        """course [name]  Show or select a course. With no name, lists your active Canvas courses."""
        arg = arg.strip()
        if not arg:
            console.print(f"Current course: [bold]{self.store.course or 'none'}[/bold]")
            courses = canvas_client.list_active_courses()
            if courses is None:
                return
            console.print("Active Canvas courses:")
            for c in courses:
                known = next((k for k in canvas_client.KNOWN_COURSES
                              if any(canvas_client.course_matches(k, c.get(f)) for f in ("name", "course_code", "original_name"))), None)
                tag = f"  [green](supported: course {known.lower()})[/green]" if known else ""
                name, code = str(c.get("name")), str(c.get("course_code"))
                label = name if code in name else f"{name} ({code})" # Skip the code when it just repeats the name
                console.print(f"  - {escape(label)}{tag}")
            return
        which = canvas_client.resolve_course_name(arg)
        if which is None:
            error(f"There is no course associated with '{arg}'. Supported: {', '.join(canvas_client.KNOWN_COURSES)}.")
            return
        self.store.set_setting("course", which)
        console.print(f"Course set to [bold]{which}[/bold].")

    def complete_course(self, text, *ignored):
        return [c for c in ("coding", "software") if c.startswith(text.lower())]

    def do_week(self, arg):
        """week <n>  Set the current Canvas week."""
        arg = arg.strip()
        if not arg:
            console.print(f"Current week: {self.store.week if self.store.week is not None else 'none'}")
            return
        if not arg.isdigit():
            error("Please type the week as a number, like `week 5`.")
            return
        self.store.set_setting("week", int(arg))
        console.print(f"Week set to {int(arg)}.")

    def do_find(self, arg):
        """find  Get this week's zyBooks sections from Canvas, then match them in zyBooks."""
        if not self.require_course_and_week():
            return
        course, week = self.store.course, self.store.week

        result = canvas_client.get_sections_for_week(course, week)
        if not result:
            return
        reading, sections = result

        import zybooks
        try:
            console.print("Opening zyBooks...")
            with zybooks.ZyBooksSession(course) as zb:
                matches, missing = zb.match_lessons(sections)
        except Exception as e:
            error(f"zyBooks step failed: {e}")
            # Still save the Canvas list so status/done work
            self.store.set_week_sections(course, week, reading, sections, [], [])
            return

        console.print()
        for m in matches:
            print(m["title"])
        if missing:
            print("These sections were not found on the zyBooks page:", ", ".join(missing))

        self.store.set_week_sections(course, week, reading, sections, matches, missing)

    def resolve_targets(self, arg, default_all=True):
        """Turn 'all', '', or '3.14' into a list of sections (or None with a message)."""
        arg = arg.strip()
        if arg in ("", "all"):
            if arg == "" and not default_all:
                error("Give a section number or `all`.")
                return None
            return self.week_sections()
        section = normalize_section(arg)
        if section is None:
            error(f"'{arg}' isn't a section number. Use something like 3.14, or `all`.")
            return None
        return [section]

    def ensure_extracted(self, sections, force=False):
        """Make sure each section's content is cached. Returns {section: record} for the ones that are."""
        course = self.store.course
        records, todo = {}, []
        for section in sections:
            cached = None if force else self.store.load_content(course, section)
            if cached:
                records[section] = cached
            else:
                todo.append(section)
        if not todo:
            return records

        import zybooks
        console.print(f"Opening zyBooks to extract {', '.join(todo)}...")
        try:
            with zybooks.ZyBooksSession(course) as zb:
                for section, record, problem in zb.extract_lessons(todo):
                    if problem:
                        error(f"{section}: {problem}")
                        continue
                    record["course"] = course
                    self.store.save_content(course, section, record)
                    self.store.update_lesson(course, section, title=record["title"], extracted=True)
                    records[section] = record
                    console.print(f"  [green]✓[/green] {escape(record['title'])} ({len(record['content']):,} chars)")
        except Exception as e:
            error(f"zyBooks step failed: {str(e).splitlines()[0]}")
        return records

    def do_extract(self, arg):
        """extract [section|all]  Open the lesson(s) in zyBooks and cache their content (cached lessons are skipped)."""
        if not self.require_course_and_week():
            return
        sections = self.resolve_targets(arg)
        if not sections:
            return
        cached = [s for s in sections if self.store.load_content(self.store.course, s)]
        if cached:
            console.print(f"[dim]Already cached (use `refresh` to re-scrape): {', '.join(cached)}[/dim]")
        self.ensure_extracted(sections)

    def do_refresh(self, arg):
        """refresh [section|all]  Re-scrape lesson content even if it's cached (default: all of this week)."""
        if not self.require_course_and_week():
            return
        sections = self.resolve_targets(arg)
        if sections:
            self.ensure_extracted(sections, force=True)

    complete_extract = complete_refresh = complete_sections

    def do_summarize(self, arg):
        """summarize [section|all]  Summarize at the current word count (extracts first if needed)."""
        if not self.require_course_and_week():
            return
        sections = self.resolve_targets(arg)
        if not sections:
            return
        course, words = self.store.course, self.store.word_count

        # Skip lessons that already have a summary at this length
        todo = []
        for section in sections:
            lesson = self.store.lesson(course, section)
            if lesson and lesson.get("summarized") and lesson.get("summary_words") == words:
                console.print(f"[dim]{section} already summarized at {words} words (`show {section}` to read it).[/dim]")
            else:
                todo.append(section)
        if not todo:
            return

        records = self.ensure_extracted(todo)

        import summarizer
        for section in todo:
            record = records.get(section)
            if record is None:
                continue # ensure_extracted already printed why
            with console.status(f"Summarizing {section} ({words} words)..."):
                try:
                    summary, truncated = summarizer.summarize(record, words)
                except summarizer.SummarizerError as e:
                    error(f"{section}: {e}")
                    if "key" in str(e).lower() or "AI_PROVIDER" in str(e):
                        return # Same problem for every section, so stop
                    continue
            self.store.update_lesson(course, section, summary=summary, summarized=True, summary_words=words)
            note = " [yellow](reading was very long and got truncated)[/yellow]" if truncated else ""
            console.print(f"  [green]✓[/green] {section} summarized ({textfix.count_words(summary)} words){note}")
        if len(todo) == 1 and self.store.lesson(course, todo[0]).get("summarized"):
            console.print()
            self.do_show(todo[0])

    def do_show(self, arg):
        """show <section>  Print the stored summary."""
        if not self.require_course():
            return
        section = normalize_section(arg)
        if section is None:
            error("Give a section number, e.g. `show 3.14`.")
            return
        lesson = self.store.lesson(self.store.course, section)
        if not lesson or not lesson.get("summary"):
            error(f"No summary for {section} yet. Run `summarize {section}`.")
            return
        console.print(f"[dim]{escape(lesson.get('title') or section)} · {lesson['summary_words']}-word summary"
                      f"{' · completed' if lesson.get('completed') else ''}[/dim]")
        console.print()
        console.print(Markdown(textfix.clean_math(lesson["summary"]))) # Also cleans summaries saved before this fix

    complete_summarize = complete_show = complete_sections

    def do_ask(self, arg):
        """ask [section] <question>  Ask anything; answers use this week's readings (or one section) as context."""
        if not self.require_course():
            return
        arg = arg.strip()
        first, _, rest = arg.partition(" ")
        section = normalize_section(first)
        if section and rest.strip():
            sections, question, scope = [section], rest.strip(), f"section {section}"
        elif section:
            error(f"Add a question after the section, e.g. `ask {section} what is the main idea?`")
            return
        else:
            info = self.store.week_info(self.store.course, self.store.week)
            sections = info["sections"] if info else []
            question, scope = arg, f"{self.store.course} week {self.store.week}"
        question = textfix.clean_question(question) # The AI doesn't need the "?"
        if not question:
            error("Type a question, e.g. `ask what makes a sort algorithm fast?`")
            return

        course = self.store.course
        records = [r for r in (self.store.load_content(course, s) for s in sections) if r]
        not_cached = [s for s in sections if not self.store.load_content(course, s)]
        if not records:
            console.print("[dim]No lessons cached for this, so answering without textbook context "
                          "(run `extract` to add it).[/dim]")
            console.print()
        elif not_cached:
            console.print(f"[dim]Not extracted yet, so not used as context: {', '.join(not_cached)}[/dim]")
            console.print()

        import summarizer
        with console.status(f"Thinking ({len(records)} reading(s) as context)..."):
            try:
                reply, truncated = summarizer.answer(question, records, scope)
            except summarizer.SummarizerError as e:
                error(str(e))
                return
        if truncated:
            console.print(f"[yellow]Note:[/yellow] long readings were shortened to fit: {', '.join(truncated)}")
            console.print()
        console.print(Markdown(reply))

    def complete_ask(self, text, line, *ignored):
        if len(line.split()) <= 2 and not line.endswith("  "):
            info = self.store.week_info(self.store.course, self.store.week) or {}
            return [s for s in info.get("sections", []) if s.startswith(text)]
        return []

    def do_status(self, arg):
        """status  Show this week's sections: extracted / summarized / completed."""
        if not self.require_course_and_week():
            return
        sections = self.week_sections()
        if sections is None:
            return
        course = self.store.course
        rows = [(s, self.store.lesson(course, s) or storage.DEFAULT_LESSON) for s in sections]
        remaining = [r for r in rows if not r[1]["completed"]]
        completed = [r for r in rows if r[1]["completed"]]

        for label, group, style in (("Remaining", remaining, "yellow"), ("Completed", completed, "green")):
            table = Table(title=f"{label} ({len(group)})", title_style=f"bold {style}", title_justify="left")
            table.add_column("Section")
            table.add_column("Title")
            table.add_column("Extracted", justify="center")
            table.add_column("Summarized", justify="center")
            for section, lesson in group:
                summarized = f"{mark(True)} {lesson['summary_words']}w" if lesson["summarized"] else mark(False)
                table.add_row(section, escape(lesson.get("title") or ""), mark(lesson["extracted"]), summarized)
            if not group:
                table.add_row("[dim]—[/dim]", "", "", "")
            console.print(table)
            console.print()
        console.print(f"{len(completed)}/{len(rows)} completed.")

    def _set_completed(self, arg, value):
        if not self.require_course():
            return
        section = normalize_section(arg)
        if section is None:
            error("Give a section number, e.g. `done 3.14`.")
            return
        lesson = self.store.lesson(self.store.course, section)
        if lesson is None:
            error(f"Section {section} isn't in your saved sections for {self.store.course}. Run `find` first.")
            return
        self.store.update_lesson(self.store.course, section, completed=value)
        console.print(f"{section} marked {'complete' if value else 'incomplete'}.")

    def do_done(self, arg):
        """done <section>  Mark a section complete."""
        self._set_completed(arg, True)

    def do_undo(self, arg):
        """undo <section>  Mark a section incomplete."""
        self._set_completed(arg, False)

    complete_done = complete_undo = complete_sections

    def do_words(self, arg):
        """words [100|200|300|400|n]  Show or set summary length (custom: 50-1000). Only affects future summaries."""
        arg = arg.strip()
        if not arg:
            console.print(f"Summary length: {self.store.word_count} words. Presets: {', '.join(map(str, WORD_PRESETS))}, or any number {WORD_MIN}-{WORD_MAX}.")
            return
        if not arg.isdigit() or not (WORD_MIN <= int(arg) <= WORD_MAX):
            error(f"Word count must be a whole number from {WORD_MIN} to {WORD_MAX}.")
            return
        self.store.set_setting("word_count", int(arg))
        console.print(f"Summary length set to {int(arg)} words (existing summaries keep their length).")

    def complete_words(self, text, *ignored):
        return [str(p) for p in WORD_PRESETS if str(p).startswith(text)]

    def do_clear(self, arg):
        """clear  Clear the screen."""
        os.system("cls" if os.name == "nt" else "clear")

    def do_setup(self, arg):
        """setup  Enter or change your Canvas, zyBooks, and AI logins/keys (typed in, never stored in the code)."""
        try:
            config.run_setup()
        except (KeyboardInterrupt, EOFError):
            console.print("\n[dim]Setup cancelled.[/dim]")

    def do_save(self, arg):
        """save  Save your settings and progress."""
        if not self.store.dirty:
            console.print("Nothing to save.")
            return
        self.store.save()
        console.print("Saved.")

    def confirm_quit(self):
        """Returns True if it's OK to quit. Asks first when there are unsaved changes."""
        if not self.store.dirty:
            console.print("Bye!")
            return True
        while True:
            try:
                answer = input("You have unsaved changes. Save before quitting? (y/n) ").strip().lower()
            except (KeyboardInterrupt, EOFError) as e:
                if isinstance(e, EOFError) and not sys.stdin.isatty():
                    # Input is closed for good (e.g. piped in), so nobody can answer. Keep the work.
                    self.store.save()
                    console.print("\nInput closed, so your changes were saved. Bye!")
                    return True
                console.print("\n[dim]Quit cancelled.[/dim]")
                return False
            if answer in ("y", "yes"):
                self.store.save()
                console.print("Saved. Bye!")
                return True
            if answer in ("n", "no"):
                console.print("Changes discarded. Bye!")
                return True
            console.print("Please type y or n.")

    def do_quit(self, arg):
        """quit  Exit (asks to save if you have unsaved changes)."""
        return self.confirm_quit()

    do_exit = do_quit

    def do_EOF(self, arg):
        console.print()
        return self.do_quit(arg)
