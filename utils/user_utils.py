"""
Вспомогательные функции для работы с пользователями
"""
from typing import Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models import User


async def get_or_create_user(session: AsyncSession, tg_id: int, username: Optional[str] = None, 
                             first_name: Optional[str] = None, last_name: Optional[str] = None) -> User:
    """Получить или создать пользователя"""
    result = await session.execute(select(User).where(User.tg_id == tg_id))
    user = result.scalar_one_or_none()
    
    if user:
        # Обновляем данные, если они изменились
        if username and user.username != username:
            user.username = username
        if first_name and user.first_name != first_name:
            user.first_name = first_name
        if last_name and user.last_name != last_name:
            user.last_name = last_name
        await session.commit()
    else:
        # Создаем нового пользователя
        user = User(
            tg_id=tg_id,
            username=username,
            first_name=first_name,
            last_name=last_name
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
    
    return user


def get_user_display_name(user: User) -> str:
    """Получить отображаемое имя пользователя"""
    if user.first_name and user.last_name:
        return f"{user.first_name} {user.last_name}"
    elif user.first_name:
        return user.first_name
    elif user.username:
        return f"@{user.username}"
    else:
        return f"User {user.tg_id}"
