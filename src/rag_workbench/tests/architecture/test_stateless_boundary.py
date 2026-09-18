from pathlib import Path


ROOT = Path(__file__).resolve().parents[4]


def test_fresh_schema_has_no_stateful_tables():
    schema = (ROOT / "sql/schema.sql").read_text()
    for table in (
        "CREATE TABLE public.sys_user",
        "CREATE TABLE public.rag_chat_sessions",
        "CREATE TABLE public.rag_messages",
        "CREATE TABLE public.rag_message_retrieval_details",
        "CREATE TABLE public.rag_user_memory_profiles",
    ):
        assert table not in schema
    assert "rag_mem0_" not in schema
    assert "graphrag_mem0_" not in schema


def test_stateful_migration_only_targets_mem0_prefixes():
    migration = (ROOT / "sql/migrations/20260918_remove_stateful_domains.sql").read_text()
    assert "DROP TABLE IF EXISTS public.sys_user" in migration
    assert "c.relname LIKE 'rag_mem0_%'" in migration
    assert "c.relname LIKE 'graphrag_mem0_%'" in migration


def test_query_contract_has_no_identity_fields():
    source = (ROOT / "src/rag_workbench/schemas/chat/req/document_qa_req.py").read_text()
    assert "session_id:" not in source
    assert "user_id:" not in source
