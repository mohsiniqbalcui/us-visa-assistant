"""One small interface for every language model, so agents never know which one is in use."""
import json
import re
from typing import Protocol, TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    """The model could not give a usable answer. `kind` picks the message shown on screen."""

    def __init__(self, kind: str, detail: str = ""):
        super().__init__(f"{kind}: {detail}")
        self.kind = kind


class LLM(Protocol):
    """What the agents may use."""
    name: str
    external: bool  # True when text leaves this computer, so consent is needed first

    def structured(self, system: str, user: str, shape: type[T]) -> T: ...


def strict_schema(shape: type[BaseModel]) -> dict:
    """The JSON schema in the form Groq's strict mode needs: no references, every field required."""
    root = shape.model_json_schema()
    definitions = root.pop("$defs", {})

    def clean(node):
        if isinstance(node, list):
            return [clean(n) for n in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            return clean(definitions[node["$ref"].split("/")[-1]])
        # Titles and descriptions only cost tokens.
        out = {k: clean(v) for k, v in node.items() if k not in ("title", "description", "default")}
        if node.get("type") == "object":
            # Clean each field by name, so a field that is called "title" is not dropped.
            out["properties"] = {k: clean(v) for k, v in node.get("properties", {}).items()}
            out["required"] = list(out["properties"])
            out["additionalProperties"] = False
        return out

    return clean(root)


def parse(raw: str, shape: type[T]) -> T:
    """Read the JSON out of a reply and check it against the expected shape."""
    match = re.search(r"\{.*\}", raw or "", flags=re.S)
    if not match:
        raise LLMError("bad_reply", "no JSON")
    try:
        return shape.model_validate(json.loads(match.group(0)))
    except (ValidationError, json.JSONDecodeError) as error:
        raise LLMError("bad_reply", str(error)[:300]) from error
