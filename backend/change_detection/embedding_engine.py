"""
Person 2 — Embedding Engine
Generates embeddings using sentence-transformers (all-MiniLM-L6-v2).
384-dimensional vectors for semantic comparison.
NO LLM usage.
"""

import logging
from typing import List

logger = logging.getLogger(__name__)

# Lazy-load the model to avoid slow startup
_model = None


def _get_model():
    """Lazy-load the sentence-transformers model."""
    global _model
    if _model is None:
        try:
            from sentence_transformers import SentenceTransformer
            logger.info("Loading model: all-MiniLM-L6-v2...")
            _model = SentenceTransformer('all-MiniLM-L6-v2')
            logger.info("Model loaded successfully (384-dim embeddings)")
        except ImportError:
            logger.error(
                "sentence-transformers not installed. "
                "Run: pip install sentence-transformers"
            )
            raise
    return _model


def get_embedding(text: str) -> List[float]:
    """
    Generate a 384-dimensional embedding vector for a given text.
    Uses all-MiniLM-L6-v2 as specified in the tech stack.
    """
    model = _get_model()
    embedding = model.encode(text)
    return embedding.tolist()


def get_embeddings_batch(texts: List[str]) -> List[List[float]]:
    """
    Generate embeddings for multiple texts in one batch (more efficient).
    """
    model = _get_model()
    embeddings = model.encode(texts)
    return [emb.tolist() for emb in embeddings]
