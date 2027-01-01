import os

# The module-level app in app.main is not used by tests; keep it from creating a file on disk.
os.environ["DATABASE_PATH"] = ":memory:"
# Tests never reach a real model, whatever a developer's .env says (load_dotenv won't override this).
os.environ["LLM_PROVIDER"] = "baseline"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import UploadLimits  # noqa: E402
from app.main import create_app  # noqa: E402

# Importing app.main loads the developer's .env. Drop any real keys so no test can reach a paid API.
for _name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "GEMINI_API_KEY"):
    os.environ.pop(_name, None)
os.environ["LLM_PROVIDER"] = "baseline"


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(str(tmp_path / "test.db")))


@pytest.fixture
def make_client(tmp_path):
    """A client with custom upload limits or rule config."""
    def _make(**kwargs):
        return TestClient(create_app(str(tmp_path / "custom.db"), **kwargs))
    return _make


@pytest.fixture
def small_limits():
    return UploadLimits(max_file_bytes=2_000, max_rows=3)
