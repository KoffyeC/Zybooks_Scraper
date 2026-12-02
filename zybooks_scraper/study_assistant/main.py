# Entry point: python main.py
import sys
from pathlib import Path

# Let the modules in this folder import each other no matter where you run from
sys.path.insert(0, str(Path(__file__).resolve().parent))

import config  # noqa: E402
from cli import StudyShell, console  # noqa: E402


def main():
    shell = StudyShell()

    # `study status` or `study done 3.14`: run one command, save any change it made, and exit
    if len(sys.argv) > 1:
        console.print()
        shell.onecmd(" ".join(sys.argv[1:]))
        console.print()
        if shell.store.dirty:
            shell.store.save()
        return

    # First run on this computer (or something is missing): ask for logins and keys in the terminal
    if config.missing_settings():
        console.print("[bold]First-time setup[/bold] (you can change these later with the `setup` command)")
        try:
            config.run_setup(only_missing=True)
        except (KeyboardInterrupt, EOFError):
            console.print("\n[dim]Setup skipped. Type `setup` when you're ready.[/dim]")
        console.print()

    intro = shell.intro
    while True:
        try:
            shell.cmdloop(intro)
            break # quit/exit/Ctrl-D already confirmed
        except KeyboardInterrupt:
            # Ctrl+C at the prompt means "quit", so it gets the same unsaved-changes question
            console.print()
            if shell.confirm_quit():
                break
            console.print()
            intro = "" # Back to the prompt without repeating the intro


if __name__ == "__main__":
    main()
