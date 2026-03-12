#!/usr/bin/env python3
from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.auth import hash_password  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.models.users import User  # noqa: E402


async def main() -> int:
    email = os.getenv("DEFAULT_ADMIN_EMAIL", "").strip().lower()
    password = os.getenv("DEFAULT_ADMIN_PASSWORD", "")
    if not email or not password:
        print("DEFAULT_ADMIN_EMAIL and DEFAULT_ADMIN_PASSWORD are required.")
        return 1

    settings = get_settings()
    engine = create_async_engine(settings.database_url, future=True)
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False)

    async with session_factory() as session:
        existing = (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()
        if existing is not None:
            print(f"Admin user already exists: {email}")
            await engine.dispose()
            return 0

        user = User(email=email, hashed_password=hash_password(password), role="admin", is_active=True)
        session.add(user)
        await session.commit()
        print(f"Admin user created: {email} (id={user.id})")

    await engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
