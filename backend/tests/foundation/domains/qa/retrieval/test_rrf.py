import pytest

from foundation.domains.qa.services.retrieval.rrf import (
    merge_required_candidates,
    rrf_fuse,
)
from foundation.domains.qa.services.retrieval.search_types import VectorSearchResultItem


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

    def test_weights_flip_fusion_order(self):
        """加权 RRF：权重先验应能翻转等权时的融合排序。"""
        # 单命中两路各排第 1：等权时并列，权重高者胜出
        dense = [_item("dense_only", 0.9, 1)]
        sparse = [_item("sparse_only", 0.9, 1)]
        fused = rrf_fuse([dense, sparse], limit=2, weights=[3.0, 1.0])
        assert [item.id for item in fused] == ["dense_only", "sparse_only"]
        assert fused[0].score > fused[1].score

        fused_rev = rrf_fuse([dense, sparse], limit=2, weights=[1.0, 3.0])
        assert [item.id for item in fused_rev] == ["sparse_only", "dense_only"]

    def test_default_weights_equal_legacy_fuse(self):
        """缺省权重 = 等权 RRF：与不传 weights 的旧行为完全一致。"""
        dense = [_item("a", 0.9, 1), _item("b", 0.8, 2)]
        sparse = [_item("b", 0.9, 1), _item("c", 0.5, 2)]
        legacy = rrf_fuse([dense, sparse], limit=3)
        weighted = rrf_fuse([dense, sparse], limit=3, weights=[1.0, 1.0])
        assert [i.id for i in legacy] == [i.id for i in weighted]
        assert [i.score for i in legacy] == [i.score for i in weighted]

    def test_zero_weight_path_contributes_nothing(self):
        """权重 0 的路不贡献分数（仅剩另一路排序）。"""
        dense = [_item("d1", 0.9, 1), _item("d2", 0.8, 2)]
        sparse = [_item("s1", 0.9, 1)]
        fused = rrf_fuse([dense, sparse], limit=3, weights=[1.0, 0.0])
        assert [item.id for item in fused] == ["d1", "d2", "s1"]

    def test_weight_length_mismatch_raises(self):
        with pytest.raises(ValueError):
            rrf_fuse([[_item("a")]], limit=1, weights=[1.0, 1.0])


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
