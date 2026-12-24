"""Loads the text and color files, so no screen holds its own words or colors."""
from functools import lru_cache
from pathlib import Path

import yaml

HERE = Path(__file__).parent


@lru_cache
def load(name: str) -> dict:
    """Read one YAML resource file once and keep it."""
    return yaml.safe_load((HERE / f"{name}.yaml").read_text(encoding="utf-8"))


def text(key: str, **values) -> str:
    """Get a string by its dotted key, such as text('ask.title'), and fill in any {values}."""
    item = load("strings")
    for part in key.split("."):
        item = item[part]
    return item.format(**values) if values else item


def color(key: str) -> str:
    """Get a color by its dotted key, such as color('status.strong')."""
    item = load("colors")
    for part in key.split("."):
        item = item[part]
    return item
