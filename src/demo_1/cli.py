import subprocess
from rich.console import Console
from rich.panel import Panel

from demo_1.commands import cmd_clone, cmd_list, cmd_help, cmd_exit
from demo_1.config import get_openai_api_key
from demo_1.utils import is_github_url, get_artifacts_dir

console = Console()

BANNER = """[bold cyan]
  ____            _   _             _
 / ___|  ___ _ __ | |_(_)_ __   __ _| |___
 \\___ \\ / _ \\ '_ \\| __| | '_ \\ / _` | / __|
  ___) |  __/ | | | |_| | | | | (_| | \\__ \\
 |____/ \\___|_| |_|\\__|_|_| |_|\\__,_|_|___/
[/bold cyan]"""


def _check_git() -> bool:
    try:
        subprocess.run(["git", "--version"], capture_output=True, check=True)
        return True
    except (FileNotFoundError, subprocess.CalledProcessError):
        return False


def _parse_input(text: str) -> tuple[str, str]:
    text = text.strip()
    lower = text.lower()

    if lower in ("exit", "quit", "q"):
        return "exit", ""
    if lower in ("help", "h", "?"):
        return "help", ""
    if lower in ("list", "ls"):
        return "list", ""

    if lower.startswith("clone "):
        return "clone", text[6:].strip()

    if is_github_url(text):
        return "clone", text

    return "unknown", text


def main() -> None:
    console.print(BANNER)
    console.print(Panel(
        "[bold]Sentinals[/bold] [dim]v0.1.0[/dim]\n"
        "Type [bold green]help[/bold green] for available commands or paste a GitHub URL to clone it.",
        border_style="cyan",
    ))

    if not _check_git():
        console.print("[bold red]Error:[/bold red] 'git' was not found on your PATH. Please install Git and try again.")
        raise SystemExit(1)

    get_artifacts_dir()

    if get_openai_api_key():
        console.print("[dim]OpenAI key: loaded[/dim]")
    else:
        console.print("[dim]OpenAI key: not set (add OPENAI_API_KEY to .env)[/dim]")

    while True:
        try:
            console.print("[bold cyan]sentinals>[/bold cyan] ", end="")
            line = input()
        except KeyboardInterrupt:
            console.print()
            continue
        except EOFError:
            cmd_exit()

        if not line.strip():
            continue

        cmd, arg = _parse_input(line)

        if cmd == "clone":
            cmd_clone(arg)
        elif cmd == "list":
            cmd_list()
        elif cmd == "help":
            cmd_help()
        elif cmd == "exit":
            cmd_exit()
        else:
            console.print(f"[red]Unknown command:[/red] {arg!r}  — type [bold]help[/bold] for available commands.")
