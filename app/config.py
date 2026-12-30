"""Settings for the whole app. Values come from the .env file, never from the code."""
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

# FAISS and PyTorch each bring their own OpenMP library. On a Mac, running both with many threads
# can crash Python, so keep them to one thread and let the second copy load.
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")


# The workflow writes its status to its own branch of the public repository. A copy of the project can point to its own.
STATUS_URL = "https://raw.githubusercontent.com/mohsiniqbalcui/us-visa-assistant/pipeline-status/status.json"


@dataclass(frozen=True)
class Settings:
    """Everything that can change without editing code."""
    llm_provider: str
    groq_api_key: str
    groq_model: str
    hf_model: str
    embedding_model: str
    database_url: str
    save_data: bool
    knowledge_dir: Path
    index_dir: Path
    reviewers: str = ""  # the reviewer accounts, with scrambled passwords
    usage_numbers: bool = False  # count what is used, without any personal detail
    status_url: str = ""  # where the rule update publishes its last result


def load_settings() -> Settings:
    """Read the settings, using a safe default for each one that is missing."""
    data_dir = ROOT / "data"
    data_dir.mkdir(exist_ok=True)
    return Settings(
        llm_provider=os.getenv("LLM_PROVIDER", "groq").strip().lower(),
        groq_api_key=os.getenv("GROQ_API_KEY", "").strip(),
        groq_model=os.getenv("GROQ_MODEL", "").strip() or "openai/gpt-oss-120b",
        hf_model=os.getenv("HF_MODEL", "").strip() or "Qwen/Qwen2.5-1.5B-Instruct",
        embedding_model=os.getenv("EMBEDDING_MODEL", "").strip() or "sentence-transformers/all-MiniLM-L6-v2",
        database_url=os.getenv("DATABASE_URL", "").strip() or f"sqlite:///{data_dir / 'app.db'}",
        # Off unless .env turns it on, because a hosted app has many visitors and one shared disk.
        save_data=os.getenv("SAVE_DATA", "no").strip().lower() == "yes",
        knowledge_dir=ROOT / "knowledge_base",
        index_dir=data_dir / "index",
        reviewers=os.getenv("REVIEWERS", "").strip(),
        usage_numbers=os.getenv("USAGE_NUMBERS", "yes").strip().lower() == "yes",
        status_url=os.getenv("PIPELINE_STATUS_URL", "").strip() or STATUS_URL,
    )
