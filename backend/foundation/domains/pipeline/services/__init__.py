"""文档加工流水线服务：load → chunk → embed → 写入向量库，以及集合与产物登记。

对应迁移前 ``studio/services/pipeline/`` 这一层——迁移到 backend/ 时该层被压平到
``foundation/services/`` 根，本次恢复，使 pipeline / configuration / eval 三个子域
与根级共享件（base_service、worker_lock）分层一致。
"""
