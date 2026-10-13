"""model_management 域路由测试包。

六域均有 tests/server/<域>/test_contract.py，无包标记时 pytest 按 basename
导入会互相冲突（import file mismatch），故域目录统一为包。
"""
