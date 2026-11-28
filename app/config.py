"""服务配置：全部来自环境变量 / 项目根目录的 .env 文件。"""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# 加载项目根目录下的 .env（不存在时静默跳过）。
# 注意：已存在的环境变量优先级更高，方便本地临时覆盖。
load_dotenv(BASE_DIR / ".env")


def _get_bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


class Settings:
    """运行期配置。修改 .env 后重启服务生效。"""

    def __init__(self) -> None:
        # ---------- 模型 ----------
        self.deepseek_api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
        self.deepseek_base_url = os.getenv(
            "DEEPSEEK_BASE_URL", "https://api.deepseek.com"
        ).rstrip("/")
        self.model = os.getenv("MODEL", "deepseek-chat").strip()
        self.max_tokens = int(os.getenv("MAX_TOKENS", "2048"))
        self.request_timeout = float(os.getenv("REQUEST_TIMEOUT", "60"))
        # demo 用：true 时不调用真实模型，直接返回固定回复，便于 App 联调
        self.mock_llm = _get_bool("MOCK_LLM", False)

        # ---------- 会话 ----------
        self.system_prompt = os.getenv(
            "SYSTEM_PROMPT", "你是一个简洁、友好的 AI 助手。"
        )
        self.max_history_messages = int(os.getenv("MAX_HISTORY_MESSAGES", "40"))

        # ---------- 存储 ----------
        db_path = Path(os.getenv("DB_PATH", "data/chat.db"))
        self.db_path = db_path if db_path.is_absolute() else BASE_DIR / db_path

        # ---------- 服务 ----------
        self.host = os.getenv("HOST", "0.0.0.0")
        self.port = int(os.getenv("PORT", "8000"))
        self.log_level = os.getenv("LOG_LEVEL", "INFO").upper()


settings = Settings()
