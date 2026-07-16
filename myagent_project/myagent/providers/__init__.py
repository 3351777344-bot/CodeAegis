"""providers 包 — 多模型适配层"""

from myagent.providers.base import BaseProvider
from myagent.providers.deepseek import DeepSeekProvider

__all__ = ["BaseProvider", "DeepSeekProvider"]
