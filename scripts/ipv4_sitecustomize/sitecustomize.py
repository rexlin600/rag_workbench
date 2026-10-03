"""IPv4 优先兜底（随 PYTHONPATH 注入所有子进程，幂等）。

背景：本机 IPv6 路由损坏时，Python httpx/openai 对双栈域名优先 AAAA 记录
导致 LLM 调用连接超时（curl 走 IPv4 正常）。本模块把 getaddrinfo 过滤为
IPv4 优先：仅当结果里存在 A 记录时才丢弃 AAAA，纯 IPv6 主机不受影响。

由 scripts/run_eval_worker.py 通过 PYTHONPATH 注入：worker 主进程手动
import，沙箱子进程（subprocess 继承 PYTHONPATH）解释器启动时自动加载。
"""
import socket

if not getattr(socket.getaddrinfo, "_ipv4_first_patched", False):
    _orig_getaddrinfo = socket.getaddrinfo

    def _ipv4_first(host, port, family=0, type=0, proto=0, flags=0):
        res = _orig_getaddrinfo(
            host, port, family or socket.AF_UNSPEC,
            type or socket.SOCK_STREAM, proto or 0, flags,
        )
        v4 = [r for r in res if r[0] == socket.AF_INET]
        return v4 if v4 else res

    _ipv4_first._ipv4_first_patched = True
    socket.getaddrinfo = _ipv4_first
