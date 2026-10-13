"""评测 worker 进程入口（瘦壳，实现在 runner/worker.py）。

启动方式：python -m eval_runner
"""

from eval_runner.runner.worker import main

if __name__ == "__main__":
    main()
