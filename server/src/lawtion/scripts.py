"""Small CLIs registered in pyproject.toml."""

import json
import sys
from pathlib import Path


def dump_openapi() -> None:
    """Write the OpenAPI schema (the API contract) to a file or stdout.

    Usage: uv run lawtion-openapi [path]
    """
    from lawtion.main import create_app

    schema = json.dumps(create_app().openapi(), indent=2, ensure_ascii=False) + "\n"
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(schema, encoding="utf-8", newline="\n")
    else:
        sys.stdout.write(schema)
