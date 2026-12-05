"""Talks to the GitHub API as the Sentinals GitHub App.

Auth flow: sign a short-lived JWT with the app's private key, exchange it for
an installation access token (valid ~1 hour), and use that token for API calls.
"""

import os
import threading
import time
from datetime import datetime
from pathlib import Path

import httpx
import jwt

import demo_1.config  # noqa: F401  (importing it loads .env)
from demo_1.utils import get_project_root

GITHUB_API = "https://api.github.com"


class GitHubAppError(RuntimeError):
    pass


def _required(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise GitHubAppError(f"{name} is not set in .env")
    return value


class GitHubApp:
    def __init__(self) -> None:
        self.app_id = _required("GITHUB_APP_ID")
        self.installation_id = _required("GITHUB_INSTALLATION_ID")
        key_path = Path(_required("GITHUB_PRIVATE_KEY_PATH"))
        if not key_path.is_absolute():
            key_path = get_project_root() / key_path
        if not key_path.exists():
            raise GitHubAppError(f"Private key not found at {key_path}")
        self._private_key = key_path.read_text()
        self._token: str | None = None
        self._token_expires_at = 0.0
        self._lock = threading.Lock()
        self._client = httpx.Client(
            base_url=GITHUB_API,
            headers={
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "sentinals-dashboard",
            },
            timeout=20,
        )

    def _app_jwt(self) -> str:
        now = int(time.time())
        payload = {"iat": now - 60, "exp": now + 9 * 60, "iss": self.app_id}
        return jwt.encode(payload, self._private_key, algorithm="RS256")

    def _installation_token(self) -> str:
        with self._lock:
            # Refresh a few minutes before GitHub expires it.
            if self._token and time.time() < self._token_expires_at - 300:
                return self._token
            resp = self._client.post(
                f"/app/installations/{self.installation_id}/access_tokens",
                headers={"Authorization": f"Bearer {self._app_jwt()}"},
            )
            if resp.status_code != 201:
                raise GitHubAppError(
                    f"Could not get installation token ({resp.status_code}): {resp.text[:200]}"
                )
            data = resp.json()
            self._token = data["token"]
            # expires_at looks like 2026-12-06T12:00:00Z
            self._token_expires_at = datetime.fromisoformat(
                data["expires_at"].replace("Z", "+00:00")
            ).timestamp()
            return self._token

    def get(self, path: str, params: dict | None = None) -> httpx.Response:
        resp = self._client.get(
            path,
            params=params,
            headers={"Authorization": f"Bearer {self._installation_token()}"},
        )
        return resp

    def list_repos(self) -> list[dict]:
        repos: list[dict] = []
        page = 1
        while True:
            resp = self.get("/installation/repositories", {"per_page": 100, "page": page})
            resp.raise_for_status()
            batch = resp.json()["repositories"]
            repos.extend(batch)
            if len(batch) < 100:
                return repos
            page += 1
