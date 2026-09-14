from rag_workbench.rag.services.retrieval.rrf import (
    merge_required_candidates,
    rrf_fuse,
)
from rag_workbench.rag.services.retrieval.search_types import VectorSearchResultItem


def _item(
    doc_id: str,
    score: float = 0.5,
    rank: int = 1,
    *,
    must_recall: bool = False,
    custom_fields: dict | None = None,
) -> VectorSearchResultItem:
    fields = dict(custom_fields or {})
    if must_recall:
        fields["must_recall"] = True
    return VectorSearchResultItem(
        id=doc_id,
        content=f"content_{doc_id}",
        score=score,
        raw_score=score,
        rank=rank,
        custom_fields=fields,
    )


class TestRrfFuse:
    def test_sparse_only_head_survives_dense_dominated_list(self):
        """只在稀疏路排第 1 的文档，即使稠密路没有，也应进入融合窗口。"""
        dense = [_item(f"d{i}", 0.9 - i * 0.01, i + 1) for i in range(5)]
        sparse = [_item("tianku", 1.0, 1)] + [_item(f"s{i}", 0.5, i + 2) for i in range(3)]

        fused = rrf_fuse([dense, sparse], limit=5)
        ids = [item.id for item in fused]

        assert "tianku" in ids
        assert ids[0] in {"d0", "tianku"}

    def test_empty_lists_return_empty(self):
        assert rrf_fuse([[], []], limit=10) == []

    def test_limit_zero_returns_empty(self):
        dense = [_item("a", 0.9, 1)]
        assert rrf_fuse([dense], limit=0) == []

    def test_duplicate_id_keeps_first_item(self):
        dense = [_item("a", 0.2, 1)]
        sparse = [_item("a", 0.9, 1)]
        fused = rrf_fuse([dense, sparse], limit=5)
        assert len(fused) == 1
        assert fused[0].id == "a"
        assert fused[0].content == "content_a"
        assert fused[0].rank == 1


class TestMergeRequiredCandidates:
    def test_required_replaces_only_lowest_ranked(self):
        merged = merge_required_candidates(
            [_item("a", 0.9, 1), _item("b", 0.8, 2), _item("c", 0.7, 3)],
            [_item("target", 0.1, 99, must_recall=True)],
            3,
        )

        assert [item.id for item in merged] == ["target", "a", "b"]

    def test_required_existing_id_reuses_ranked_score_and_merges_metadata(self):
        ranked_target = _item(
            "target",
            0.93,
            1,
            custom_fields={"source": "rrf"},
        )
        merged = merge_required_candidates(
            [ranked_target, _item("a", 0.8, 2)],
            [
                _item(
                    "target",
                    0.1,
                    99,
                    must_recall=True,
                    custom_fields={"sparse_quota_term": "天哭"},
                )
            ],
            2,
        )

        assert [item.id for item in merged] == ["target", "a"]
        assert merged[0].score == 0.93
        assert merged[0].rank == 1
        assert merged[0].custom_fields == {
            "source": "rrf",
            "must_recall": True,
            "sparse_quota_term": "天哭",
        }

    def test_required_is_stably_deduplicated_and_capped(self):
        merged = merge_required_candidates(
            [_item("ordinary")],
            [
                _item("first", must_recall=True),
                _item("first", must_recall=True),
                _item("second", must_recall=True),
                _item("third", must_recall=True),
            ],
            2,
        )

        assert [item.id for item in merged] == ["first", "second"]

    def test_non_positive_limit_returns_empty(self):
        assert merge_required_candidates(
            [_item("ordinary")],
            [_item("required", must_recall=True)],
            0,
        ) == []
