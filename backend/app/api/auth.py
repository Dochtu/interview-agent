# 定义认证接口函数

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.security import hash_password
from app.db.models import User
from app.schemas.user import UserOut, UserRegisterIn

from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select

from app.api.deps import get_current_user
from app.core.security import create_access_token, hash_password, verify_password
from app.schemas.user import TokenOut, UserOut, UserRegisterIn


# 创建路由器（添加前缀 "/auth"），并添加标签 "认证"
router = APIRouter(prefix="/auth", tags=["认证"])

# 注册接口，接收用户注册信息，返回注册的用户信息
@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegisterIn, db: Session = Depends(get_db)):
    user = User(
        username=payload.username,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role="candidate",
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="用户名或邮箱已被占用",
        )
    db.refresh(user)
    return user

# 登录接口，接收用户名和密码，返回访问令牌
@router.post("/login", response_model=TokenOut)
def login(
    form: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    user = db.scalar(select(User).where(User.username == form.username))

    if user is None or not verify_password(form.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="账号已被停用，请联系管理员",
        )

    token = create_access_token(str(user.id), user.role)
    return {"access_token": token, "token_type": "bearer"}


# 获取当前用户接口，接收当前用户，返回用户信息
@router.get("/me", response_model=UserOut)
def read_me(current: User = Depends(get_current_user)):
    return current
