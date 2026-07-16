"""多模型适配层抽象基类。

所有 Provider 必须实现 chat() 方法，接收消息列表与 tools schema，返回模型响应。
"""

from abc import ABC, abstractmethod
from typing import Any


class BaseProvider(ABC):
    """LLM 适配器抽象基类。"""

    @abstractmethod
    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """发送对话请求，返回模型响应。

        Args:
            messages: OpenAI 格式的消息列表 [{"role":"user","content":"..."}, ...]
            tools: 工具 schema 列表（OpenAI function-calling 格式）

        Returns:
            模型返回的助手消息 dict，格式：
            {
                "role": "assistant",
                "content": "..." | None,
                "tool_calls": [...] | None,
            }
        """
        ...
