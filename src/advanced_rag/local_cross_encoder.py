"""Pinned public MiniLM ONNX cross-encoder, CPU only, with no truncation."""

from dataclasses import dataclass
import importlib.metadata
import json
import time
from functools import lru_cache

from model import DeskError
from naive_rag.local_embeddings import project_path, sha256_file

MODEL_ID = "cross-encoder/ms-marco-MiniLM-L6-v2"
MODEL_REVISION = "233902d25c440f23af6f7d6e94d2946bac0bee0a"
MODEL_FILE = "onnx/model.onnx"
MODEL_FILES = (MODEL_FILE, "tokenizer.json", "config.json")


@lru_cache(maxsize=1)
def configured_reranker():
    """Reuse one offline CPU session across turns; never download implicitly."""
    return LocalCrossEncoder()


@dataclass(frozen=True)
class PairScores:
    scores: tuple[float, ...]
    token_counts: tuple[int, ...]
    fingerprint: dict
    load_s: float = 0.0
    inference_s: float = 0.0


class LocalCrossEncoder:
    """Offline by default. Downloads only the selected ranking model on opt-in."""

    max_tokens = 512

    def __init__(self, *, cache_dir=".desk/models/reranker", threads=2,
                 batch_size=4, allow_download=False):
        if (type(threads) is not int or threads <= 0 or type(batch_size) is not int
                or not 1 <= batch_size <= 20):
            raise DeskError("Reranker threads must be positive; batch size must be between 1 and 20.")
        self.cache_dir = project_path(cache_dir)
        self.threads, self.batch_size = threads, batch_size
        self.allow_download = allow_download
        self._session = self._tokenizer = None
        self._fingerprint = None

    def prepare(self):
        if self._session is not None:
            return
        try:
            import onnxruntime as ort
            from huggingface_hub import snapshot_download
            from tokenizers import Tokenizer
        except ImportError as exc:
            raise DeskError("Local reranker dependencies are missing; install requirements.txt in .venv.") from exc
        try:
            directory = snapshot_download(MODEL_ID, revision=MODEL_REVISION,
                allow_patterns=list(MODEL_FILES), cache_dir=str(self.cache_dir),
                local_files_only=not self.allow_download, token=False, max_workers=1)
            from pathlib import Path
            directory = Path(directory)
            if any(not (directory / name).is_file() for name in MODEL_FILES):
                raise ValueError("selected model snapshot is incomplete")
            config = json.loads((directory / "config.json").read_text(encoding="utf-8"))
            if (config.get("model_type") != "bert" or config.get("max_position_embeddings") != 512
                    or config.get("pad_token_id") != 0):
                raise ValueError("unexpected selected-model configuration")
            tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
            tokenizer.no_truncation()
            tokenizer.no_padding()
            if tokenizer.token_to_id("[PAD]") != 0 or tokenizer.num_special_tokens_to_add(True) != 3:
                raise ValueError("unexpected selected-model pair tokenizer")
            options = ort.SessionOptions()
            options.intra_op_num_threads = self.threads
            options.inter_op_num_threads = 1
            session = ort.InferenceSession(str(directory / MODEL_FILE), sess_options=options,
                                           providers=["CPUExecutionProvider"])
            if session.get_providers() != ["CPUExecutionProvider"]:
                raise ValueError("reranker execution is not CPU-only")
            inputs = session.get_inputs()
            if ({item.name for item in inputs} != {"input_ids", "attention_mask", "token_type_ids"}
                    or any(item.type != "tensor(int64)" for item in inputs)
                    or len(session.get_outputs()) != 1):
                raise ValueError("unexpected selected-model ONNX input/output contract")
            self._fingerprint = dict(model=MODEL_ID, revision=MODEL_REVISION, artifact=MODEL_FILE,
                artifact_sha256={name: sha256_file(directory / name) for name in MODEL_FILES},
                runtime="onnxruntime", providers=session.get_providers(),
                versions={name: importlib.metadata.version(name) for name in
                          ("onnxruntime", "tokenizers", "numpy", "huggingface-hub")},
                max_pair_tokens=self.max_tokens, truncation=False, score_type="cross_encoder_logit",
                threads=self.threads, batch_size=self.batch_size)
            self._tokenizer, self._session = tokenizer, session
        except Exception as exc:
            mode = "download/cache" if self.allow_download else "offline cache"
            raise DeskError(f"Cannot initialize local cross-encoder ({mode}) at {self.cache_dir}: "
                            f"{type(exc).__name__}: {exc}. LLM fallback is deferred; no cloud call was made.") from exc

    def score_pairs(self, question, passages):
        if not isinstance(question, str) or not question.strip():
            raise DeskError("Reranker question must not be empty.")
        if not 1 <= len(passages) <= 20 or any(not isinstance(p, str) or not p.strip() for p in passages):
            raise DeskError("Local cross-encoder needs between 1 and 20 nonempty passages.")
        began = time.perf_counter()
        self.prepare()
        load_s = time.perf_counter() - began
        try:
            import numpy as np
            # The bundled tokenizer's pair post-processor adds all special tokens.
            # Never enable truncation, even if a passage alone fits BGE's budget.
            encodings = self._tokenizer.encode_batch([(question, text) for text in passages])
            counts = tuple(len(item.ids) for item in encodings)
            for index, count in enumerate(counts, 1):
                if count > self.max_tokens:
                    raise DeskError(f"Reranker candidate {index} needs {count} query+passage+special tokens; "
                                    f"limit is {self.max_tokens}. Nothing was truncated or reranked; "
                                    "LLM fallback is deferred.")
            scores, inference_s = [], 0.0
            for start in range(0, len(encodings), self.batch_size):
                batch = encodings[start:start + self.batch_size]
                width = max(len(item.ids) for item in batch)
                ids = np.zeros((len(batch), width), dtype=np.int64)
                mask, types = np.zeros_like(ids), np.zeros_like(ids)
                for row, encoding in enumerate(batch):
                    size = len(encoding.ids)
                    ids[row, :size], mask[row, :size], types[row, :size] = (
                        encoding.ids, encoding.attention_mask, encoding.type_ids)
                began = time.perf_counter()
                outputs = self._session.run(None, dict(input_ids=ids, attention_mask=mask, token_type_ids=types))
                inference_s += time.perf_counter() - began
                logits = np.asarray(outputs[0])
                if logits.shape != (len(batch), 1) or not np.isfinite(logits).all():
                    raise ValueError("cross-encoder returned invalid score shape or non-finite logits")
                scores.extend(float(value) for value in logits[:, 0])
            return PairScores(tuple(scores), counts, dict(self._fingerprint), load_s, inference_s)
        except DeskError:
            raise
        except Exception as exc:
            raise DeskError(f"Local cross-encoder scoring failed: {type(exc).__name__}: {exc}. "
                            "LLM fallback is deferred; no cloud call was made.") from exc
