"""密码哈希与 JWT 签发/校验。"""

from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.config import get_settings

settings = get_settings()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# 登录密码的校验机制
def hash_password(plain: str) -> str:
    """把明文密码转成 bcrypt 哈希。"""
    return pwd_context.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    """比对明文与哈希是否匹配。"""
    return pwd_context.verify(plain, hashed)


def create_access_token(subject: str, role: str) -> str:
    """签发 JWT。subject 是用户标识，role 用于后续权限判断。"""
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=settings.access_token_expire_minutes
    )
    payload = {"sub": str(subject), "role": role, "exp": expire}
    return jwt.encode(
        payload,
        settings.jwt_secret.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )

# 进行 JWT 的校验与解码
def decode_token(token: str) -> dict | None:
    """校验并解出 payload，失败返回 None。"""
    try:
        return jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
        )
    except JWTError:
        return None
