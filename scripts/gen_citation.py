"""Sets the abstract and keywords of `CITATION.cff` from the `description` and `keywords` of `pyproject.toml`, so the two cannot differ. Only those two entries are rewritten, and the rest of the file (the authors, an ORCID, a DOI) is left as written."""

import json
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).parents[1]
PYPROJECT = ROOT / "pyproject.toml"
CITATION = ROOT / "CITATION.cff"

_ABSTRACT = re.compile(r"^abstract:.*\n", re.MULTILINE)
_KEYWORDS = re.compile(r"^keywords:[ \t]*\n(?:[ \t]+-.*\n)*", re.MULTILINE)
# what keeps a text from being read as a plain YAML scalar: a character that starts something else, a colon or a hash after a space, or a colon at the end
_NOT_PLAIN = re.compile(r"^[\s\-?:,\[\]{}#&*!|>'\"%@`]|:\s|:$|\s#|\s$")


def scalar(value: str) -> str:
    """`value` as a YAML scalar, plain when it can be and double quoted when it cannot (a JSON string is one)."""
    return json.dumps(value) if not value or _NOT_PLAIN.search(value) else value


def render(text: str, description: str, keywords: list[str]) -> str:
    """`text`, the citation file, with its abstract and its keywords replaced by `description` and `keywords`."""
    for pattern, name in ((_ABSTRACT, "abstract"), (_KEYWORDS, "keywords")):
        if not pattern.search(text):
            raise SystemExit(f"CITATION.cff has no `{name}:` entry to keep up to date.")
    abstract = f"abstract: {scalar(description)}\n"
    listed = "keywords:\n" + "".join(f"  - {scalar(word)}\n" for word in keywords)
    # a function and not a string, which would read backslashes in the text as escapes
    text = _ABSTRACT.sub(lambda _: abstract, text, count=1)
    return _KEYWORDS.sub(lambda _: listed, text, count=1)


def main() -> int:
    project = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]
    current = CITATION.read_text(encoding="utf-8")
    updated = render(current, project["description"], project["keywords"])
    if updated == current:
        return 0
    CITATION.write_text(updated, encoding="utf-8", newline="")
    print("Updated the abstract and keywords of CITATION.cff from pyproject.toml.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
