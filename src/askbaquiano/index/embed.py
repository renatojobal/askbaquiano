"""Voyage embeddings, in batches that respect the API limits."""
import voyageai
from tqdm import tqdm

from askbaquiano.config import settings
from askbaquiano.index import EMBED_DIM, EMBED_MODEL

MAX_BATCH_TEXTS = 128
MAX_BATCH_CHARS = 200_000   # ~50K tokens, well below the 120K-per-batch limit


def make_client() -> voyageai.Client:
    return voyageai.Client(api_key=settings.voyage_api_key or None, max_retries=6)


def _batches(texts: list[str]):
    batch, size = [], 0
    for i, t in enumerate(texts):
        if batch and (len(batch) >= MAX_BATCH_TEXTS or size + len(t) > MAX_BATCH_CHARS):
            yield batch
            batch, size = [], 0
        batch.append(i)
        size += len(t)
    if batch:
        yield batch


def embed(texts: list[str], input_type: str = "document",
          client: voyageai.Client | None = None) -> tuple[list[list[float]], int]:
    """Returns (vectors in the same order, tokens billed)."""
    client = client or make_client()
    vectors: list[list[float] | None] = [None] * len(texts)
    tokens = 0
    batches = list(_batches(texts))
    for batch in tqdm(batches, desc="voyage", disable=len(batches) < 2):
        r = client.embed([texts[i] for i in batch], model=EMBED_MODEL,
                         input_type=input_type, output_dimension=EMBED_DIM)
        tokens += r.total_tokens
        for i, v in zip(batch, r.embeddings, strict=True):
            vectors[i] = v
    return vectors, tokens


def embed_query(text: str, client: voyageai.Client | None = None) -> list[float]:
    vectors, _ = embed([text], input_type="query", client=client)
    return vectors[0]
