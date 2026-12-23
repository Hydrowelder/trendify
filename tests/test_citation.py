"""Tests for `scripts/gen_citation.py`, which keeps the abstract and keywords of `CITATION.cff` the same as those of `pyproject.toml`."""

import importlib
import tomllib
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).parents[1]

CITATION = """cff-version: 1.2.0
title: Example
abstract: Old words.
authors:
  - family-names: Gable
    given-names: David
keywords:
  - old
  - older
license: MIT
"""


@pytest.fixture
def generator(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """The script, which lives in `scripts/`."""
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    return importlib.import_module("gen_citation")


def test_the_abstract_and_keywords_are_replaced_and_the_rest_is_kept(
    generator: ModuleType,
) -> None:
    text = generator.render(CITATION, "New words, plainly.", ["new", "two words"])

    assert "abstract: New words, plainly.\n" in text
    assert "keywords:\n  - new\n  - two words\nlicense: MIT\n" in text
    assert "old" not in text.lower().replace("older", "")
    # nothing else is touched
    assert "authors:\n  - family-names: Gable\n    given-names: David\n" in text
    assert text.startswith("cff-version: 1.2.0\ntitle: Example\n")


@pytest.mark.parametrize(
    "words",
    [
        "A suite: for trendify",
        "Ends with a colon:",
        "Has a #hash after a space # here",
        "- starts like a list",
        '"quoted"',
        "",
    ],
)
def test_text_that_yaml_would_misread_is_quoted(
    generator: ModuleType, words: str
) -> None:
    import yaml

    text = generator.render(CITATION, words, [words or "x"])

    assert yaml.safe_load(text)["abstract"] == words


def test_a_second_run_changes_nothing(generator: ModuleType) -> None:
    once = generator.render(CITATION, "New words.", ["new"])

    assert generator.render(once, "New words.", ["new"]) == once


def test_a_file_without_the_entries_is_refused(generator: ModuleType) -> None:
    with pytest.raises(SystemExit, match="abstract"):
        generator.render("title: Example\n", "Words.", ["word"])


def test_the_committed_citation_matches_the_project(generator: ModuleType) -> None:
    """Fails when `pyproject.toml` changed and `scripts/gen_citation.py` has not been run."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]
    current = (ROOT / "CITATION.cff").read_text(encoding="utf-8")

    assert (
        generator.render(current, project["description"], project["keywords"])
        == current
    )
