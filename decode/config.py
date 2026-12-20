"""Central configuration. Every value can be overridden with an environment variable."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    """Read KEY=VALUE lines from a local .env file (never committed) without overriding the environment."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().removeprefix("export ").strip()
        os.environ.setdefault(key, value.strip().strip('"').strip("'"))


_load_dotenv(ROOT / ".env")
CORPUS_DIR = Path(os.getenv("DECODE_CORPUS_DIR", ROOT / "database" / "corpus"))
STATS_CSV = Path(os.getenv("DECODE_STATS_CSV", ROOT / "database" / "stats" / "macro.csv"))
GRAPH_PATH = Path(os.getenv("DECODE_GRAPH_PATH", ROOT / "database" / "graph.json"))
RESULTS_DIR = Path(os.getenv("DECODE_RESULTS_DIR", ROOT / "database" / "results"))

# Models (Anthropic API). Cheap model for extraction/answers, stronger one as judge.
EXTRACT_MODEL = os.getenv("DECODE_EXTRACT_MODEL", "claude-haiku-5-5")
ANSWER_MODEL = os.getenv("DECODE_ANSWER_MODEL", "claude-haiku-5-5")
JUDGE_MODEL = os.getenv("DECODE_JUDGE_MODEL", "claude-sonnet-5-5")

# Chunking / retrieval
CHUNK_WORDS = int(os.getenv("DECODE_CHUNK_WORDS", 180))
CHUNK_OVERLAP = int(os.getenv("DECODE_CHUNK_OVERLAP", 40))
TOP_K_CHUNKS = int(os.getenv("DECODE_TOP_K_CHUNKS", 4))
GRAPH_HOPS = int(os.getenv("DECODE_GRAPH_HOPS", 2))
MAX_GRAPH_EDGES = int(os.getenv("DECODE_MAX_GRAPH_EDGES", 25))

# Set DECODE_MOCK=1 to run the whole pipeline offline with a fake LLM (for tests).
MOCK = os.getenv("DECODE_MOCK", "0") == "1"

# Demo recording: DECODE_RECORD=file.jsonl appends every live answer; DECODE_REPLAY=file.jsonl
# returns the recorded answer for the same (system, question) instead of calling the API.
RECORD_PATH = Path(os.environ["DECODE_RECORD"]) if os.getenv("DECODE_RECORD") else None
REPLAY_PATH = Path(os.environ["DECODE_REPLAY"]) if os.getenv("DECODE_REPLAY") else None
