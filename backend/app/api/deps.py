"""
API 依赖注入
"""
from app.services.config_service import ConfigService

# 全局服务实例
config_service = ConfigService()

def get_config_service() -> ConfigService:
    """获取配置服务实例"""
    return config_service

