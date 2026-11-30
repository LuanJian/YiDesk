"""不删库重置管理员口令。

在项目根目录执行（口令不回显，不会进命令参数）：

    PYTHONPATH=backend backend/.venv/bin/python -m app.cli.reset_password

无交互环境可改为环境变量（用完即弃，不要写进配置文件）：

    ITOPS_RESET_USERNAME=admin ITOPS_RESET_PASSWORD=... PYTHONPATH=backend python -m app.cli.reset_password

只接受角色为 admin 的账号。成功后该账号已发出的登录令牌全部失效。
"""

from __future__ import annotations

import getpass
import os
import sys

from sqlalchemy.orm import Session


def reset_admin_password(db: Session, username: str, new_password: str) -> None:
    """重置指定管理员的口令。用户名不是在职管理员，或口令不合规则，抛 ValueError。"""
    from sqlalchemy import select

    from app.core.security import bump_pwd_epoch, hash_password, validate_password
    from app.models.user import User

    name = (username or "").strip()
    if not name:
        raise ValueError("请填写管理员用户名")
    validate_password(new_password)
    user = db.scalar(select(User).where(User.username == name))
    if user is None or user.role != "admin":
        raise ValueError("没有这个管理员账号")
    user.password_hash = hash_password(new_password)
    bump_pwd_epoch(user)
    db.commit()


def main() -> int:
    username = os.environ.get("ITOPS_RESET_USERNAME", "").strip()
    password = os.environ.get("ITOPS_RESET_PASSWORD", "")
    if not username or not password:
        if not sys.stdin.isatty():
            print("请在终端中运行，或同时设置 ITOPS_RESET_USERNAME 与 ITOPS_RESET_PASSWORD", file=sys.stderr)
            return 1
        username = input("管理员用户名: ").strip()
        password = getpass.getpass("新口令: ")
        again = getpass.getpass("再输入一次: ")
        if password != again:
            print("两次输入不一致", file=sys.stderr)
            return 1
    from app.models.database import create_session

    db = create_session()
    try:
        reset_admin_password(db, username, password)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    finally:
        db.close()
    print(f"已重置管理员 {username} 的口令，该账号已发出的登录令牌已失效。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
