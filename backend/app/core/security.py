"""密码哈希（bcrypt）与 JWT 签发/校验。"""

from __future__ import annotations

import uuid

from datetime import datetime, timedelta, timezone

import bcrypt

import jwt

from app.core.config import get_config

def hash_password(plain: str) -> str:

    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

def verify_password(plain: str, hashed: str | None) -> bool:

    if not hashed:

        return False

    try:

        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))

    except ValueError:

        return False

def create_access_token(user_id: int, role: str, pwd_epoch: int = 0) -> str:

    cfg = get_config()

    now = datetime.now(timezone.utc)

    payload = {

        "sub": str(user_id),

        "role": role,

        "pwd_epoch": int(pwd_epoch or 0),

        "iat": now,

        "exp": now + timedelta(minutes=cfg.jwt_expire_minutes),

        "jti": uuid.uuid4().hex,

    }

    return jwt.encode(payload, cfg.jwt_secret, algorithm="HS256")


def bump_pwd_epoch(user) -> None:

    """密码变更后递增，使已发出的登录令牌全部失效。"""

    user.pwd_epoch = int(getattr(user, "pwd_epoch", 0) or 0) + 1

def decode_token(token: str) -> dict | None:

    try:

        return jwt.decode(token, get_config().jwt_secret, algorithms=["HS256"])

    except jwt.PyJWTError:

        return None

# ---- 账号规则：用户名仅字母数字且 >4 字符；密码 >8 字符 ----

import re

USERNAME_RE = re.compile(r"^[A-Za-z0-9]{5,64}$")

def validate_username(username: str) -> str:

    """校验并规整用户名；不合法抛 ValueError（调用方转 400）。"""

    u = (username or "").strip()

    if not USERNAME_RE.match(u):

        raise ValueError("用户名仅允许字母和数字，且长度需大于 4 字符（5 位及以上）")

    return u

def validate_password(password: str) -> str:

    """校验密码强度；不合法抛 ValueError（调用方转 400）。"""

    if len(password or "") <= 8:

        raise ValueError("密码长度需大于 8 字符（9 位及以上）")

    return password

def validate_name(name: str) -> str:

    """校验姓名长度（≤6 字符，即最多 6 个汉字）；不合法抛 ValueError（调用方转 400）。"""

    n = (name or "").strip()

    if not n:

        raise ValueError("姓名不能为空")

    if len(n) > 6:

        raise ValueError("姓名过长：最多 6 个汉字（6 字符）")

    return n
