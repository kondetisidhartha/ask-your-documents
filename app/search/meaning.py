"""Turns text into 384 numbers. Texts with a similar meaning get similar numbers.

The model is bge-small-en-v1.5. It is part of this repository and runs inside the app, so search
costs nothing and has no usage limit.
"""

from functools import lru_cache
from pathlib import Path

import numpy as np
import onnxruntime
from tokenizers import Tokenizer

MODEL = Path(__file__).parent / "model"
MAX_TOKENS = 512
BATCH_SIZE = 16

# The model was trained with this sentence in front of questions, but not in front of passages.
QUESTION_PREFIX = "Represent this sentence for searching relevant passages: "


@lru_cache
def load_model() -> tuple[Tokenizer, onnxruntime.InferenceSession]:
    tokenizer = Tokenizer.from_file(str(MODEL / "tokenizer.json"))
    tokenizer.enable_truncation(MAX_TOKENS)
    tokenizer.enable_padding()
    return tokenizer, onnxruntime.InferenceSession(
        MODEL / "model.onnx", providers=["CPUExecutionProvider"]
    )


def embed_passages(texts: list[str]) -> list[list[float]]:
    tokenizer, model = load_model()
    vectors = []
    for start in range(0, len(texts), BATCH_SIZE):
        encoded = tokenizer.encode_batch(texts[start : start + BATCH_SIZE])
        ids = np.array([item.ids for item in encoded], dtype=np.int64)
        output = model.run(
            None,
            {
                "input_ids": ids,
                "attention_mask": np.array([item.attention_mask for item in encoded], np.int64),
                "token_type_ids": np.zeros_like(ids),
            },
        )[0]
        first = output[:, 0]  # This model puts the meaning of the whole text in the first token.
        vectors.extend((first / np.linalg.norm(first, axis=1, keepdims=True)).tolist())
    return vectors


def embed_question(question: str) -> list[float]:
    return embed_passages([QUESTION_PREFIX + question])[0]
