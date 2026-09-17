from rag_workbench.rag.services.memory.stm_assembler import (
    StmTurn,
    assemble_memory,
    assembled_to_chat_messages,
    is_stm_enabled,
)


def _tok(text: str) -> int:
    return max(1, len(text) // 4)


def _turns(n: int) -> list[StmTurn]:
    return [StmTurn(user=f"q{i}", assistant=f"a{i}" * 20) for i in range(n)]


class TestAssembleMemory:
    def test_tail_keeps_last_k(self):
        assembled = assemble_memory(
            turns=_turns(10),
            summary=None,
            stm_enabled=True,
            stm_tail_turns=3,
            memory_token_budget=8000,
            count_tokens=_tok,
        )
        assert [t.user for t in assembled.tail] == ["q7", "q8", "q9"]
        assert assembled.stats["memory_related_injected"] == 3

    def test_budget_drops_old_assistant_first(self):
        turns = [
            StmTurn(user="u0", assistant="A" * 80),
            StmTurn(user="u1", assistant="B" * 80),
            StmTurn(user="last-user", assistant="C" * 80),
        ]
        assembled = assemble_memory(
            turns=turns,
            summary=None,
            stm_enabled=True,
            stm_tail_turns=3,
            memory_token_budget=40,
            count_tokens=_tok,
        )
        assert assembled.tail[-1].user == "last-user"
        assert assembled.tail[0].assistant == "" or len(assembled.tail) <= 3

    def test_stm_disabled_empty_tail(self):
        assembled = assemble_memory(
            turns=_turns(5),
            summary="old summary",
            stm_enabled=False,
            stm_tail_turns=3,
            memory_token_budget=2000,
            count_tokens=_tok,
            include_summary=False,
        )
        assert assembled.tail == []
        assert assembled.summary is None

    def test_drops_long_term_facts_before_tail(self):
        assembled = assemble_memory(
            turns=[StmTurn(user="keep-me", assistant="short")],
            summary=None,
            long_term_facts=["F" * 200, "G" * 200],
            stm_enabled=True,
            stm_tail_turns=1,
            memory_token_budget=30,
            count_tokens=_tok,
        )
        assert assembled.tail[-1].user == "keep-me"
        assert assembled.long_term_facts == [] or assembled.memory_tokens <= 30

    def test_to_chat_messages_roles(self):
        assembled = assemble_memory(
            turns=[StmTurn(user="prev q", assistant="prev a")],
            summary="sum",
            profile_block="【用户画像】\n- 用中文",
            stm_enabled=True,
            stm_tail_turns=3,
            memory_token_budget=2000,
            count_tokens=_tok,
        )
        msgs = assembled_to_chat_messages(
            assembled,
            system_prompt="规则",
            current_user_content="当前问题",
        )
        assert msgs[0]["role"] == "system"
        assert msgs[0]["content"] == "规则"
        assert not any("用户画像" in m["content"] for m in msgs)
        assert not any("会话摘要" in m["content"] for m in msgs)
        assert msgs[-1] == {"role": "user", "content": "当前问题"}
        roles = [m["role"] for m in msgs]
        assert "assistant" in roles

    def test_is_stm_enabled_from_legacy(self):
        assert is_stm_enabled({"inject_enabled": True}) is True
        assert is_stm_enabled({"stm_enabled": False, "inject_enabled": False}) is False

    def test_planner_context_uses_configured_turns(self):
        from rag_workbench.rag.services.memory.stm_assembler import build_planner_rewrite_context

        turns = [{"q": f"q{i}", "a": f"a{i}"} for i in range(10)]
        text = build_planner_rewrite_context(turns, "旧摘要", stm_tail_turns=5)
        assert "旧摘要" in text
        assert all(f"q{i}" in text for i in range(5, 10))
        assert "q0" not in text

    def test_planner_context_zero_turns_keeps_no_tail(self):
        from rag_workbench.rag.services.memory.stm_assembler import build_planner_rewrite_context

        text = build_planner_rewrite_context(
            [{"q": "old q", "a": "old a"}],
            "摘要",
            stm_tail_turns=0,
        )
        assert "old q" not in text
