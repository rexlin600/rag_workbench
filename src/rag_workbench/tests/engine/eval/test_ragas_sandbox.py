import pytest
from rag_workbench.engine.eval import ragas_sandbox


@pytest.mark.asyncio
async def test_sandbox_hard_terminates_non_cooperative_child(monkeypatch):
    """RAGAS 忽略协程取消时，题级预算仍必须释放 worker。"""

    class _Process:
        exitcode = None

        def __init__(self):
            self.terminated = False
            self.pid = 9876

        def poll(self):
            return None

        def wait(self, timeout=None):
            self.terminated = True

        stdin = type("_Stdin", (), {"write": lambda *_: None, "close": lambda *_: None})()
        stdout = type("_Stdout", (), {"read": lambda *_: ""})()

    process = _Process()

    monkeypatch.setattr(ragas_sandbox.subprocess, "Popen", lambda *_, **__: process)
    killed = []
    monkeypatch.setattr(ragas_sandbox.os, "killpg", lambda pid, sig: killed.append((pid, sig)))

    with pytest.raises(ragas_sandbox.RagasSandboxTimeout):
        await ragas_sandbox.aevaluate_in_sandbox(
            sample={},
            llm_config={},
            judge_llm_parameters={},
            prompt_template={},
            embedding=None,
            include_context_metrics=False,
            request_timeout=1,
            max_retries=0,
            total_timeout=0.001,
            metric_keys=["faithfulness"],
            raise_exceptions=True,
        )

    assert killed == [(9876, ragas_sandbox.signal.SIGTERM)]
    assert process.terminated is True
