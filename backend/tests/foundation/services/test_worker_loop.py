"""WorkerLoop 信号协议回归。

request_stop 由 _install_signal_handlers 直接注册为 SIGINT/SIGTERM 处理器，
signal 模块固定以 (signum, frame) 双参调用——签名必须同时兼容该协议与
测试/业务代码的无参/单参调用（历史上因缺 frame 参数在停服时抛 TypeError）。
"""

import signal

from foundation.services.worker_loop import WorkerLoop


def _make_loop() -> WorkerLoop:
    return WorkerLoop(name="test", claim=lambda: None)


def test_request_stop_accepts_signal_handler_signature():
    loop = _make_loop()
    loop.request_stop(signal.SIGTERM, None)  # type: ignore[call-arg]
    assert loop.stop_event.is_set()


def test_request_stop_accepts_optional_and_no_args():
    loop = _make_loop()
    loop.request_stop(signal.SIGINT)
    assert loop.stop_event.is_set()

    loop2 = _make_loop()
    loop2.request_stop()
    assert loop2.stop_event.is_set()
