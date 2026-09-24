from typing import Any, Dict, Optional

from pydantic import BaseModel, Field

TEMPLATE_TYPE_CHOICES = {
    1: "RAG查询",
    2: "规划检索",
    3: "HyDE",
    4: "重排序",
    5: "内容摘要",
    6: "查询扩展",
    7: "查询分解",
    8: "编程问答",
    9: "文本翻译",
    10: "答案精炼",
    11: "格式转换",
    12: "意图识别",
    13: "文档分级",
    14: "提示词优化",
    15: "上下文压缩",
    16: "直接生成",
    17: "用户画像提炼",
    18: "长期记忆抽取",
    19: "图谱抽取",
    20: "RAGAS评测",
}

LANGUAGE_CHOICES = {
    1: "中文",
    2: "英文",
    3: "多语言",
}


class PromptTemplateBase(BaseModel):
    """提示词模板基础模型"""

    template_code: str = Field(..., min_length=1, max_length=64, description="模板标识码")
    template_name: str = Field(..., min_length=1, max_length=100, description="模板名称")
    template_type: int = Field(..., ge=1, le=30, description="模板类型")
    language: int = Field(default=1, ge=1, le=3, description="语言")
    version: str = Field(default="v1.0", max_length=32, description="模板版本号")
    system_prompt: Optional[str] = Field(None, description="系统提示词")
    user_prompt_template: str = Field(..., min_length=1, description="用户提示词模板")
    variables: Dict[str, Any] = Field(default_factory=dict, description="模板变量定义")
    example_input: Optional[Dict[str, Any]] = Field(None, description="示例输入数据")
    example_output: Optional[str] = Field(None, description="示例输出结果")
    description: Optional[str] = Field(None, description="模板描述说明")
