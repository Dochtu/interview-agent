# 处理用户注册、输出和访问令牌的 Pydantic 模型
from pydantic import BaseModel, ConfigDict, Field, field_validator

# 用户注册的输入模型
class UserRegisterIn(BaseModel):
    username: str = Field(min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_]+$") #正则表达式
    password: str = Field(min_length=6)
    email: str | None = None

    @field_validator("password")
    @classmethod
    # 校验密码长度
    def check_bcrypt_limit(cls, v: str) -> str:
        if len(v.encode("utf-8")) > 72:
            raise ValueError("密码 UTF-8 编码后不能超过 72 字节")
        return v

# 用户注册的输出模型
class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str | None
    role: str

# 访问令牌的输出模型
class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
