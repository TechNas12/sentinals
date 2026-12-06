"""Forward the GitHub App's webhooks from the smee.io channel to the local API.

Run in its own terminal while `uv run sentinals-api` is running:
    uv run python -m demo_1.smee
"""

import os
import shutil
import subprocess
import sys

import demo_1.config  # noqa: F401  (importing it loads .env)


def main() -> None:
    url = os.getenv("SMEE_URL")
    if not url:
        sys.exit("SMEE_URL is not set in .env")
    npx = shutil.which("npx")
    if not npx:
        sys.exit("npx was not found: install Node.js first.")
    target = os.getenv("SENTINALS_WEBHOOK_TARGET", "http://127.0.0.1:8000/api/webhooks/github")
    print(f"Forwarding GitHub webhooks from the smee.io channel to {target} (Ctrl+C to stop)")
    try:
        sys.exit(subprocess.call([npx, "--yes", "smee-client", "--url", url, "--target", target]))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
