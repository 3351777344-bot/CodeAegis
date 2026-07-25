"""配置加载 —— 从环境变量 / .env 文件读取 API Key、Base URL、模型名称。

查找 .env 的优先级（找到第一个即停止）：
  1. 当前工作目录 (cwd)
  2. myagent 包的上级目录 (myagent_project/)
  3. 用户主目录 (~)

使用 pydantic-settings 提供类型校验与默认值；python-dotenv 自动加载 .env。
"""

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings


# ---------------------------------------------------------------------------
# 智能定位 .env 文件
# ---------------------------------------------------------------------------

def _find_dotenv() -> str | None:
    """在多个候选位置搜索 .env 文件，返回第一个存在的路径（或 None）。"""
    candidates: list[Path] = []

    # 1) 当前工作目录
    candidates.append(Path.cwd() / ".env")

    # 2) myagent 包所在的项目根目录 (myagent_project/)
    try:
        import myagent
        pkg_dir = Path(myagent.__file__).resolve().parent  # myagent/
        project_dir = pkg_dir.parent  # myagent_project/
        candidates.append(project_dir / ".env")
    except Exception:
        pass

    # 3) 用户主目录
    candidates.append(Path.home() / ".myagent.env")

    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)

    return None


# 加载找到的 .env（如果有），保证 import config 时环境变量已就绪
_env_path = _find_dotenv()
if _env_path:
    load_dotenv(_env_path)


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

class Settings(BaseSettings):
    """聚合所有可配置项，每项均可通过环境变量覆盖（大小写不敏感）。"""

    # ── LLM Provider ──────────────────────────────────────────────
    api_key: str = os.getenv("API_KEY", "")
    base_url: str = os.getenv("BASE_URL", "https://api.deepseek.com/v1")
    model_name: str = "deepseek-v4-flash"

    # ── Agent ─────────────────────────────────────────────────────
    max_turns: int = 15  # ReAct 最大轮次，防止无限循环
    project_root: str = os.getenv("PROJECT_ROOT", os.getcwd())

    # ── Execution Backend ────────────────────────────────────────
    execution_backend: str = "local"
    execution_timeout: int = 30
    docker_image: str = "codeaegis-execution:0.9.1"
    docker_memory: str = "512m"
    docker_cpus: str = "1.0"
    docker_pids_limit: int = 128

    # ── External MCP Host ────────────────────────────────────────
    mcp_external_enabled: bool = False
    mcp_config_file: str = ".codeaegis/mcp.json"
    mcp_timeout: int = 30

    # ── Cloud Execution ──────────────────────────────────────────
    cloud_execution_url: str = ""
    cloud_execution_token: str = ""
    cloud_max_upload_mb: int = 20
    cloud_poll_interval: float = 0.5

    # ── 网络 ─────────────────────────────────────────────────────
    bypass_proxy: bool = Field(
        default=os.getenv("MYAGENT_BYPASS_PROXY", "1") not in ("0", "false", "False", "no"),
        validation_alias="MYAGENT_BYPASS_PROXY",
    )
    request_timeout: int = int(os.getenv("REQUEST_TIMEOUT", "60"))

    model_config = {
        "env_file": _env_path or ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


# ---------------------------------------------------------------------------
# 单例
# ---------------------------------------------------------------------------

@lru_cache
def get_settings() -> Settings:
    """单例 Settings 实例（惰性初始化 + 缓存）。"""
    return Settings()
