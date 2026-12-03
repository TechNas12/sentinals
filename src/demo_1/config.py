import os

from dotenv import load_dotenv

from demo_1.utils import get_project_root

DEFAULT_OPENAI_MODEL = "gpt-4o-mini"

# Load .env from the project root; real environment variables take precedence.
load_dotenv(get_project_root() / ".env", override=False)


def get_openai_api_key() -> str | None:
    return os.getenv("OPENAI_API_KEY") or None


def get_openai_model() -> str:
    return os.getenv("OPENAI_MODEL") or DEFAULT_OPENAI_MODEL
