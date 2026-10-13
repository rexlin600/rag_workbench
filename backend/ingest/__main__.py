"""图谱构建 worker 进程入口（瘦壳）。

职责：六类加工任务（load/chunk/embed/store/graph_extract/graph_index）的
轮询领取与执行；环境准备、调度锁、WorkerLoop 主循环与 SIGTERM 排水语义
全部在 ingest.worker.build_ingest_worker / main 中实现。

启动方式：python -m ingest
评测执行在 eval_runner worker（python -m eval_runner）。
"""

from ingest.worker import main

if __name__ == "__main__":
    main()
