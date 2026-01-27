"""
知识问答默认配置 Schema (DTO)
用于 API 请求和响应的数据模型
"""

from datetime import datetime
from typing import Any, Dict, Optional

from sqlmodel import Field, SQLModel


class QAConfigDefaultsBase(SQLModel):
    """知识问答默认配置基础模型"""

    name: str = Field(max_length=64, description="配置名称")
    description: Optional[str] = Field(default=None, description="配置描述")
    prompt_template_id: int = Field(description="提示词模板 ID")
    llm_config_id: int = Field(description="LLM 配置 ID")
    llm_parameters: Dict[str, Any] = Field(default_factory=dict, description="LLM 参数配置")
    is_active: bool = Field(default=True, description="是否为当前激活的配置")


class QAConfigDefaultsCreate(QAConfigDefaultsBase):
    """创建知识问答默认配置的请求模型"""

    pass


class QAConfigDefaultsUpdate(SQLModel):
    """更新知识问答默认配置的请求模型"""

    name: Optional[str] = Field(default=None, max_length=64, description="配置名称")
    description: Optional[str] = Field(default=None, description="配置描述")
    prompt_template_id: Optional[int] = Field(default=None, description="提示词模板 ID")
    llm_config_id: Optional[int] = Field(default=None, description="LLM 配置 ID")
    llm_parameters: Optional[Dict[str, Any]] = Field(default=None, description="LLM 参数配置")
    is_active: Optional[bool] = Field(default=None, description="是否为当前激活的配置")


class PromptTemplateInfo(SQLModel):
    """提示词模板信息（嵌套）"""

    id: int
    template_name: str
    template_type: int
    system_prompt: Optional[str] = None
    user_prompt_template: str = None
    is_default: bool = False
    is_enabled: bool = False


class LLMConfigInfo(SQLModel):
    """LLM 配置信息（嵌套）"""

    id: int
    provider: str
    provider_display_name: str
    model_name: str
    model_display_name: str
    description: Optional[str] = None


class QAConfigDefaultsRead(QAConfigDefaultsBase):
    """知识问答默认配置响应模型"""

    id: int
    created_at: datetime
    updated_at: datetime


class QAConfigDefaultsWithRelations(QAConfigDefaultsRead):
    """带关联信息的知识问答默认配置响应模型"""

    prompt_template: PromptTemplateInfo
    llm_config: LLMConfigInfo
