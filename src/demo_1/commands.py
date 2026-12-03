import subprocess
import re
import shutil
from pathlib import Path

from rich.console import Console
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn, TimeElapsedColumn
from rich.panel import Panel

from demo_1.utils import is_github_url, extract_repo_name, get_artifacts_dir


console = Console()


def cmd_help() -> None:
    table = Table(show_header=True, header_style="bold cyan", box=None, padding=(0, 2))
    table.add_column("Command", style="bold green")
    table.add_column("Description")
    table.add_row("clone <url>", "Clone a GitHub repository into artifacts/")
    table.add_row("<url>", "Paste a GitHub URL directly to clone it")
    table.add_row("list", "List all cloned repositories in artifacts/")
    table.add_row("help", "Show this help message")
    table.add_row("exit / quit", "Exit the application")
    console.print(Panel(table, title="[bold]Available Commands[/bold]", border_style="cyan"))


def cmd_list() -> None:
    artifacts = get_artifacts_dir()
    repos = [d for d in artifacts.iterdir() if d.is_dir()]
    if not repos:
        console.print("[yellow]No repositories cloned yet. Use 'clone <url>' to get started.[/yellow]")
        return

    table = Table(show_header=True, header_style="bold cyan", box=None, padding=(0, 2))
    table.add_column("#", style="dim", width=4)
    table.add_column("Repository", style="bold green")
    table.add_column("Path")

    for i, repo in enumerate(sorted(repos), 1):
        table.add_row(str(i), repo.name, str(repo))

    console.print(Panel(table, title=f"[bold]Cloned Repositories ({len(repos)})[/bold]", border_style="cyan"))


def cmd_clone(url: str) -> None:
    url = url.strip()
    if not url:
        console.print("[red]Usage: clone <github-url>[/red]")
        return

    if not is_github_url(url):
        console.print(f"[red]Invalid GitHub URL:[/red] {url}")
        console.print("[dim]Expected format: https://github.com/user/repo[/dim]")
        return

    repo_name = extract_repo_name(url)
    artifacts = get_artifacts_dir()
    dest = artifacts / repo_name

    if dest.exists():
        console.print(f"[yellow]Already cloned:[/yellow] artifacts/{repo_name}/")
        console.print("[dim]Remove the directory to re-clone.[/dim]")
        return

    progress = Progress(
        SpinnerColumn(),
        TextColumn("[bold cyan]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        TimeElapsedColumn(),
        console=console,
        transient=False,
    )

    task_id = None
    proc = None

    try:
        with progress:
            task_id = progress.add_task(f"Cloning {repo_name}...", total=100)

            proc = subprocess.Popen(
                ["git", "clone", "--progress", url, str(dest)],
                stderr=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                text=True,
                bufsize=1,
            )

            for line in proc.stderr:
                match = re.search(r"Receiving objects:\s+(\d+)%", line)
                if match:
                    progress.update(task_id, completed=int(match.group(1)))

            proc.wait()

        if proc.returncode == 0:
            console.print(f"[bold green]✓[/bold green] Cloned into [cyan]artifacts/{repo_name}/[/cyan]")
        else:
            if dest.exists() and not any(dest.iterdir()):
                dest.rmdir()
            elif dest.exists():
                shutil.rmtree(dest, ignore_errors=True)
            console.print(f"[bold red]✗ Clone failed.[/bold red] Check the URL and your network connection.")

    except KeyboardInterrupt:
        console.print("\n[yellow]Clone cancelled.[/yellow]")
        if proc:
            proc.terminate()
        if dest.exists():
            shutil.rmtree(dest, ignore_errors=True)


def cmd_exit() -> None:
    console.print("\n[bold cyan]Goodbye![/bold cyan]")
    raise SystemExit(0)
