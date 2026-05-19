import pytest

from src.services.evaluation.eval_judge_service import _build_ragas_embeddings_from_fn


@pytest.mark.asyncio
async def test_build_ragas_embeddings_from_fn_supports_current_ragas_interface():
    async def embed_fn(texts: list[str]) -> list[list[float]]:
        return [[float(len(text))] for text in texts]

    embeddings = _build_ragas_embeddings_from_fn(embed_fn)

    assert embeddings is not None
    assert embeddings.embed_query("abc") == [3.0]
    assert embeddings.embed_documents(["a", "abcd"]) == [[1.0], [4.0]]
    assert await embeddings.aembed_query("xy") == [2.0]
    assert await embeddings.aembed_documents(["mn"]) == [[2.0]]
