"""Stands between the agents and the language model, so no agent can send personal details by mistake."""
from app.domain.privacy import Hider, known_name  # noqa: F401 (the screens take both from here)
from app.llm.base import LLM

# Added to the instructions when something was hidden, so quotes keep their markers and still match the document.
NOTE = ("\n\nWords in square brackets with a number, such as [person-1], stand in for personal details. "
        "When you quote such a passage, copy the marker exactly. Never guess what it stands for.")


class PrivateLLM:
    """Wraps any model. It hides the details on the way out and puts them back on the way in."""

    def __init__(self, model: LLM, names: list[str]):
        self.model, self.names = model, names
        self.name, self.external = model.name, model.external

    def structured(self, system: str, user: str, shape):
        hider = Hider(self.names)
        safe = hider.hide(user)
        reply = self.model.structured(system + NOTE if hider.originals else system, safe, shape)
        # The reply was already checked against the shape. Check it again after the words changed.
        return shape.model_validate(hider.restore(reply.model_dump()))
