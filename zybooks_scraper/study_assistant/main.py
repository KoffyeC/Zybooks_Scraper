# Entry point: python main.py
import sys
from pathlib import Path

# Let the modules in this folder import each other no matter where you run from
sys.path.insert(0, str(Path(__file__).resolve().parent))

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
