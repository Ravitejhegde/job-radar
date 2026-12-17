import json
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def load_fixture():
    def _load(name: str):
        return json.loads((FIXTURES / name).read_text(encoding="utf-8"))

    return _load


# Keep tests away from your real data home.
import os as _os  # noqa: E402
import tempfile as _tempfile  # noqa: E402

_os.environ["JOBRADAR_HOME"] = _tempfile.mkdtemp(prefix="jobradar-test-")
