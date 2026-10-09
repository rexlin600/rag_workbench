"""厂商层（vendor）：provider 身份归一 + 鉴权（API Key 环境变量）默认值。

目录层（``provider_registry.catalog``）提供厂商的能力元数据（模型清单/上下文窗口/
维度/成本等）；本层只回答"这个 provider 是谁、API Key 从哪个环境变量读"。
协议层（``protocols``）负责"这个 provider 走哪种接入协议"；运行时层
（``runtime``）负责"用哪个适配器类实例化、超时/重试/缓存如何配置"。
"""
from __future__ import annotations

from typing import Dict, Optional

# provider → 默认环境变量名（api_key_env 留空时自动推断）
API_KEY_ENV_DEFAULTS: Dict[str, str] = {
    # 阿里云 DashScope
    "alibaba": "DASHSCOPE_API_KEY",
    "aliyun": "DASHSCOPE_API_KEY",
    "dashscope": "DASHSCOPE_API_KEY",
    "qwen": "DASHSCOPE_API_KEY",
    "tongyi": "DASHSCOPE_API_KEY",
    "alibaba_cloud": "DASHSCOPE_API_KEY",
    # 火山方舟
    "bytedance": "ARK_API_KEY",
    "volc": "ARK_API_KEY",
    "volcengine": "ARK_API_KEY",
    "doubao": "ARK_API_KEY",
    # OpenAI 系
    "openai": "OPENAI_API_KEY",
    "azure_openai": "AZURE_OPENAI_API_KEY",
    # Anthropic
    "anthropic": "ANTHROPIC_API_KEY",
    "claude": "ANTHROPIC_API_KEY",
    # Google
    "gemini": "GEMINI_API_KEY",
    # 智谱
    "zhipu": "ZHIPUAI_API_KEY",
    "zhipuai": "ZHIPUAI_API_KEY",
    "bigmodel": "ZHIPUAI_API_KEY",
    "z.ai": "ZHIPUAI_API_KEY",
    "zhipu_ai": "ZHIPUAI_API_KEY",
    # HuggingFace
    "huggingface": "HUGGINGFACE_API_KEY",
    # 百度千帆
    "baidu": "QIANFAN_API_KEY",
    "qianfan": "QIANFAN_API_KEY",
    # 其他
    "deepseek": "DEEPSEEK_API_KEY",
    "mistral": "MISTRAL_API_KEY",
    "cohere": "COHERE_API_KEY",
    "siliconflow": "SILICONFLOW_API_KEY",
    "moonshot": "MOONSHOT_API_KEY",
    "minimax": "MINIMAX_API_KEY",
    "modelscope": "MODELSCOPE_API_KEY",
    "hunyuan": "HUNYUAN_API_KEY",
    "lkeap": "LKEAP_API_KEY",
    "longcat": "LONGCAT_API_KEY",
    "mimo": "MIMO_API_KEY",
    "jina": "JINA_API_KEY",
    "novita": "NOVITA_API_KEY",
    "nvidia": "NVIDIA_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "requesty": "REQUESTY_API_KEY",
    "qiniu": "QINIU_API_KEY",
    "gpustack": "GPUSTACK_API_KEY",
    "litellm": "LITELLM_API_KEY",
}

# provider 别名 → 规范名（用于鉴权推断与协议路由；向量库品牌别名也在此归一）
PROVIDER_ALIASES: Dict[str, str] = {
    "aliyun": "alibaba",
    "dashscope": "alibaba",
    "qwen": "alibaba",
    "tongyi": "alibaba",
    "alibaba_cloud": "alibaba",
    "zhipuai": "zhipu",
    "bigmodel": "zhipu",
    "z.ai": "zhipu",
    "zhipu_ai": "zhipu",
    "volc": "bytedance",
    "volcengine": "bytedance",
    "doubao": "bytedance",
    "claude": "anthropic",
    "qianfan": "baidu",
    "zilliz": "milvus",
}


def canonical_provider(provider: str) -> str:
    """把任意写法的 provider 归一为规范名（大小写不敏感）。"""
    token = (provider or "").strip().lower()
    return PROVIDER_ALIASES.get(token, token)


def api_key_env(provider: str) -> Optional[str]:
    """返回 provider 的默认 API Key 环境变量名（无则 None）。"""
    return API_KEY_ENV_DEFAULTS.get(canonical_provider(provider))
