"""DeepSeek Provider —— 基于 OpenAI SDK，默认 LLM 适配器。"""

from typing import Any

import httpx
from openai import OpenAI

from myagent.config import get_settings
from myagent.providers.base import BaseProvider


class DeepSeekProvider(BaseProvider):
    """通过 OpenAI-compatible 接口调用 DeepSeek（或其他兼容模型）。"""

    def __init__(self) -> None:
        settings = get_settings()
        self._model = settings.model_name

        # 构建 HTTP 客户端 —— 默认忽略系统代理 (HTTP_PROXY/HTTPS_PROXY)，
        # 避免 Clash/v2ray 关闭后残留环境变量导致 Connection error。
        http_kwargs: dict[str, Any] = {
            "timeout": httpx.Timeout(settings.request_timeout),
        }
        if settings.bypass_proxy:
            http_kwargs["trust_env"] = False

        self._client = OpenAI(
            api_key=settings.api_key,
            base_url=settings.base_url,
            http_client=httpx.Client(**http_kwargs),
        )

    # -----------------------------------------------------------------
    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """调用 DeepSeek Chat API，返回助手消息。

        Raises:
            RuntimeError: API 调用失败时抛出，携带原始异常信息。
        """
        kwargs: dict[str, Any] = {
            "model": self._model,
            "messages": messages,
        }
        if tools:
            kwargs["tools"] = tools

        try:
            completion = self._client.chat.completions.create(**kwargs)
        except Exception as exc:
            raise RuntimeError(f"LLM API 调用失败: {exc}") from exc

        choice = completion.choices[0]
        msg = choice.message

        result: dict[str, Any] = {
            "role": "assistant",
            "content": msg.content,
        }

        # 解析 tool_calls（如果有）
        if msg.tool_calls:
            result["tool_calls"] = [
                {
                    "id": tc.id,
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in msg.tool_calls
            ]

        return result
