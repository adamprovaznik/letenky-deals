"""Hlídá, že requirements.txt obsahuje všechno z requirements-fetch.txt (jinak by web na Streamlit
Cloud nebo testy neměly knihovnu, kterou stahování potřebuje)."""
from pathlib import Path

ROOT = Path(__file__).parent.parent


def read_libraries(name):
    libraries = set()
    for line in (ROOT / name).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            libraries.add(line)
    return libraries


def test_fetch_libraries_are_in_main_requirements():
    assert read_libraries("requirements-fetch.txt") <= read_libraries("requirements.txt")
