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

    def request(
        self, method: str, path: str, json: dict | None = None, params: dict | None = None
    ) -> httpx.Response:
        """Any API call as the installation (used for writes: reviews, comments)."""
        return self._client.request(
            method,
            path,
            json=json,
            params=params,
            headers={"Authorization": f"Bearer {self._installation_token()}"},
        )

    def app_slug(self) -> str:
        """The app's slug; its bot account is "<slug>[bot]"."""
        if not getattr(self, "_slug", None):
            resp = self._client.get("/app", headers={"Authorization": f"Bearer {self._app_jwt()}"})
            if resp.status_code != 200:
                raise GitHubAppError(f"Could not read the app ({resp.status_code})")
            self._slug = resp.json()["slug"]
        return self._slug

    def download_tarball(self, owner: str, repo: str, ref: str, max_bytes: int) -> bytes:
        """Download a repo snapshot (.tar.gz) at `ref`, refusing anything over `max_bytes`.

        GitHub answers with a redirect to codeload.github.com; httpx drops the
        Authorization header when it follows a redirect to another host.
        """
        chunks: list[bytes] = []
        size = 0
        with self._client.stream(
            "GET",
            f"/repos/{owner}/{repo}/tarball/{ref}",
            headers={"Authorization": f"Bearer {self._installation_token()}"},
            follow_redirects=True,
            timeout=120,
        ) as resp:
            if resp.status_code == 404:
                raise GitHubAppError("Repository not found or the app has no access")
            if resp.status_code >= 400:
                raise GitHubAppError(f"Could not download the repository ({resp.status_code})")
            for chunk in resp.iter_bytes():
                size += len(chunk)
                if size > max_bytes:
                    raise GitHubAppError(
                        f"Repository snapshot is larger than {max_bytes // (1024 * 1024)} MB"
                    )
                chunks.append(chunk)
        return b"".join(chunks)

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
