"""
pytest 配置：在任何 src.* 模块导入前设置必要的环境变量，
避免 src.core.config 因缺少 .env 而抛出 RuntimeError。
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("JWT_SECRET_KEY", "test-only-not-real")
os.environ.setdefault("AUTH_EXEMPT_PATHS", "/health,/docs")
os.environ.setdefault("ROLE_USER_API_WHITELIST", "/api/v1/document-qa/*")

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))
