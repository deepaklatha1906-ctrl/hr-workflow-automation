"""ONNX MiniLM-L6-V2 embedding wrapper.

Imports chromadb's ONNX embedding function lazily so tests can inject a fake.
"""

from __future__ import annotations

from functools import lru_cache


@lru_cache(maxsize=1)
def _onnx_embedder():
    """Load the ONNX MiniLM model once per process."""
    from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

    return ONNXMiniLM_L6_V2()


class LocalMiniLM:
    """Wrapper around the ONNX MiniLM embedding function."""

    def __init__(self) -> None:
        self._fn = _onnx_embedder()

    @staticmethod
    def name() -> str:
        # Match chromadb's bundled ONNX embedder so a collection created with
        # this wrapper can be re-opened with the native embedding function.
        return "onnx_mini_lm_l6_v2"

    def is_legacy(self) -> bool:
        return False

    def get_config(self) -> dict:
        return {}

    @classmethod
    def build_from_config(cls, config: dict) -> "LocalMiniLM":
        return cls()

    def supported_spaces(self) -> list[str]:
        return ["cosine"]

    def default_space(self) -> str:
        return "cosine"

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return self._fn(texts)

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]

    def __call__(self, input: list[str]) -> list[list[float]]:  # noqa: A002
        return self.embed_documents(input)


def get_embedding_function() -> LocalMiniLM:
    return LocalMiniLM()


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Convenience function for one-off embedding without the class."""
    return get_embedding_function().embed_documents(texts)


def embed_query(text: str) -> list[float]:
    """Convenience function for a single query embedding."""
    return get_embedding_function().embed_query(text)