"""Hugging Face Transformers: the alternative. The model runs on this computer, so nothing is sent out."""
import json

from app.llm.base import LLMError, parse, strict_schema


class HuggingFaceLLM:
    external = False

    def __init__(self, model: str):
        self.name = model
        self._pipeline = None

    def _load(self):
        """Download and load the model on first use. This can take several minutes."""
        if self._pipeline is None:
            from transformers import pipeline
            try:
                self._pipeline = pipeline("text-generation", model=self.name)
            except Exception as error:  # download, memory and model errors all have different types
                raise LLMError("no_model", self.name) from error
        return self._pipeline

    def structured(self, system: str, user: str, shape):
        """Small local models have no strict mode, so describe the shape, check it and try twice."""
        messages = [{"role": "system", "content": f"{system}\nReply with JSON only, matching this schema:\n"
                                                  f"{json.dumps(strict_schema(shape))}"},
                    {"role": "user", "content": user}]
        generate, last = self._load(), None
        for _ in range(2):
            output = generate(messages, max_new_tokens=1200, do_sample=False, return_full_text=False)
            try:
                return parse(output[0]["generated_text"], shape)
            except LLMError as error:
                last = error
        raise last
