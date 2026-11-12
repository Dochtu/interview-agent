from collections.abc import Generator

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.security import decode_token
from app.db.models import User
from app.db.session import SessionLocal
# 获取配置
settings = get_settings()

# 获取用户信息的Token，用于依赖注入
oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.api_prefix}/auth/login")

# 获取数据库连接
def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# 登录状态无效或已过期
def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="登录状态无效或已过期",
        headers={"WWW-Authenticate": "Bearer"},
    )

# 获取当前用户
def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    payload = decode_token(token)
    if payload is None:
        raise _unauthorized()

    try:
        user_id = int(payload.get("sub", ""))
    except (TypeError, ValueError):
        raise _unauthorized()

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise _unauthorized()

    return user

def get_current_admin(current: User = Depends(get_current_user)) -> User:
    """要求当前用户是管理员。

    这里用 403 而不是 404：用户已经登录成功，身份明确，
    问题不是"资源不存在"，而是"权限不足"。和"别人的会话返回 404"是两回事——
    那个场景要隐藏资源的存在性，这个场景要明确拒绝。
    """
    if current.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="需要管理员权限",
        )
    return current
