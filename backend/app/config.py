from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import SecretStr, BaseModel
from pathlib import Path

# 将字符串变为URL安全的字符串
from urllib.parse import quote_plus


BASE_DIR = Path(__file__).resolve().parent.parent
# 定义数据库配置类
class DatabaseSettings(BaseModel):
    host:str = "127.0.0.1"
    port:int = 3306
    user:str = "root"
    password: SecretStr = SecretStr("")
    name:str = "interview_agent"
    echo:bool = False
    pool_size: int = 5  # 默认保持 5 个长连接
    max_overflow: int = 10  # 高峰期最多允许额外再开 10 个连接

    @property
    def url(self) -> str:
        pwd = quote_plus(self.password.get_secret_value())
        return (
            f"mysql+pymysql://{self.user}:{pwd}@{self.host}:{self.port}"
            f"/{self.name}?charset=utf8mb4"
        )

class LLMSettings(BaseModel):
    provider: str = "mock"
    api_key: SecretStr = SecretStr("")
    base_url: str = "https://api.deepseek.com/v1"
    model: str = "deepseek-chat"
    temperature: float = 0.0
    timeout: int = 60


class QdrantSettings(BaseModel):
    mode: str = "local"          # local | server
    path: str = "./qdrant_data"
    host: str = "127.0.0.1"
    port: int = 6333
    collection: str = "interview_questions"
    top_k: int = 5
    threshold: float = 0.65


class AgentSettings(BaseModel):
    max_tool_rounds: int = 4      # 工具调用轮次上限，防失控
    max_repair: int = 1           # 输出 JSON 解析失败后的修复次数
    max_rounds: int = 8           # 单场面试最大轮次
    max_followup_depth: int = 2   # 同一轮最多连续追问几层
    max_duration_minutes: int = 45  # 单场面试最长时长


class DocumentSettings(BaseModel):
    provider: str = "mineru"     # mineru | pypdf
    mineru_base: str = "https://mineru.net/api/v4"
    mineru_token: SecretStr = SecretStr("")
    language: str = "ch"
    poll_interval: int = 3
    timeout: int = 180
    max_chars: int = 3000


class EmbeddingSettings(BaseModel):
    provider: str = "hash"       # hash | openai
    api_key: SecretStr = SecretStr("")
    base_url: str = "https://api.siliconflow.cn/v1"
    model: str = "BAAI/bge-m3"
    dim: int = 1024


# 读取配置文件.env，在里面设置配置项，BaseSettings会自动读取
class Settings(BaseSettings):
    app_name:str = "Interview_Agent"
    debug:bool = True
    jwt_secret: SecretStr
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 120
    api_prefix: str = "/api/v1"
    admin_prefix: str = "/api/admin"
    database: DatabaseSettings = DatabaseSettings()
    llm: LLMSettings = LLMSettings()
    qdrant: QdrantSettings = QdrantSettings()
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", env_nested_delimiter="__")
    embedding: EmbeddingSettings = EmbeddingSettings()
    document: DocumentSettings = DocumentSettings()
    agent: AgentSettings = AgentSettings()


# 创建实例化对象
settings = Settings()
# 将实例化对象设置为可缓存的，以便在整个应用中只创建一次
@lru_cache()
def get_settings():
    return settings
