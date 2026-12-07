"""Phase 0 smoke test: verify setup, imports, env handling, and lightweight stack."""

from importlib.util import find_spec
from pathlib import Path

from dotenv import load_dotenv


ROOT_DIR = Path(__file__).resolve().parent.parent


def test_required_structure_exists() -> None:
    assert (ROOT_DIR / "data" / "movie_buddy_starter_3000.xlsx").is_file()
    assert (ROOT_DIR / "data" / "processed").is_dir()
    assert (ROOT_DIR / "src").is_dir()
    assert (ROOT_DIR / "tests").is_dir()
    assert (ROOT_DIR / ".gitignore").is_file()
    assert (ROOT_DIR / ".env.example").is_file()
    assert (ROOT_DIR / "requirements.txt").is_file()


def test_gitignore_hides_env() -> None:
    gitignore_lines = {
        line.strip()
        for line in (ROOT_DIR / ".gitignore").read_text(encoding="utf-8").splitlines()
    }
    assert ".env" in gitignore_lines


def test_core_packages_importable() -> None:
    import chromadb  # noqa: F401
    import fastapi  # noqa: F401
    import fastembed  # noqa: F401
    import groq  # noqa: F401
    import openpyxl  # noqa: F401
    import uvicorn  # noqa: F401


def test_no_heavy_torch_or_sentence_transformers() -> None:
    assert find_spec("torch") is None, "torch must not be installed (512 MB RAM limit)"
    assert find_spec("sentence_transformers") is None, (
        "sentence-transformers must not be installed"
    )


def test_dotenv_loads_cleanly() -> None:
    # Should succeed without error whether or not .env exists yet
    load_dotenv(ROOT_DIR / ".env")
