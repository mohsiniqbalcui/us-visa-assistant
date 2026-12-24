"""Groq: the default model. It is a hosted service, so text sent to it leaves this computer."""
import groq

from app.llm.base import LLMError, parse, strict_schema

# Models that Groq documents as supporting strict JSON output (checked 24 December 2026).
STRICT_MODELS = ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b", "meta-models/muse-spark-open")


class GroqLLM:
    external = True

    def __init__(self, api_key: str, model: str, client: groq.Groq | None = None):
        self.name = model
        # The library waits and tries again by itself when the free limit is reached.
        self.client = client or groq.Groq(api_key=api_key, max_retries=3, timeout=60)

    def structured(self, system: str, user: str, shape):
        """Ask for an answer in a fixed shape."""
        options = {}
        if self.name.startswith("openai/gpt-oss"):
            # Short reasoning keeps answers fast and inside the free limits.
            options["reasoning_effort"] = "low"
        try:
            reply = self.client.chat.completions.create(
                model=self.name,
                temperature=0,
                max_completion_tokens=3000,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                response_format={"type": "json_schema", "json_schema": {
                    "name": shape.__name__, "strict": self.name in STRICT_MODELS, "schema": strict_schema(shape)}},
                **options,
            )
        except groq.AuthenticationError as error:
            raise LLMError("bad_key") from error
        except groq.RateLimitError as error:
            raise LLMError("busy") from error
        except groq.NotFoundError as error:
            raise LLMError("no_model", self.name) from error
        except groq.APIConnectionError as error:
            raise LLMError("offline") from error
        except groq.APIError as error:
            # Never log the request here: it can hold the applicant's text.
            raise LLMError("failed", type(error).__name__) from error
        return parse(reply.choices[0].message.content, shape)
