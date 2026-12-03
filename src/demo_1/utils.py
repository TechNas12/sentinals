import re
from pathlib import Path, PurePosixPath


_GITHUB_URL_RE = re.compile(
    r"^(https?://github\.com/[\w.\-]+/[\w.\-]+(\.git)?/?|git@github\.com:[\w.\-]+/[\w.\-]+(\.git)?)$"
)


def is_github_url(text: str) -> bool:
    return bool(_GITHUB_URL_RE.match(text.strip()))


def extract_repo_name(url: str) -> str:
    clean = url.strip().rstrip("/")
    if clean.endswith(".git"):
        clean = clean[:-4]
    return PurePosixPath(clean.replace(":", "/")).name


def get_project_root() -> Path:
    return Path(__file__).resolve().parent.parent.parent


def get_artifacts_dir() -> Path:
    artifacts = get_project_root() / "artifacts"
    artifacts.mkdir(exist_ok=True)
    return artifacts
