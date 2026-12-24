import pytest


@pytest.fixture(autouse=True)
def private_data(tmp_path, monkeypatch):
    """No test ever reads or writes the user's real memory files."""
    monkeypatch.setenv("GLYPHFORGE_DATA", str(tmp_path / "data"))
