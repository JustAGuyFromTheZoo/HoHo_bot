"""
Вспомогательные функции для работы с комнатами
"""
import string
import random
from typing import Optional, List
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from models import Room, User, Participant, Assignment, RoomStatus
import config


def generate_room_code(length: int = config.ROOM_CODE_LENGTH) -> str:
    """Генерация уникального кода комнаты"""
    characters = string.ascii_uppercase + string.digits
    return ''.join(random.choices(characters, k=length))


async def create_room(session: AsyncSession, owner_id: int, title: str) -> Room:
    """Создание новой комнаты"""
    # Генерируем уникальный код
    while True:
        code = generate_room_code()
        # Проверяем, что код уникален
        result = await session.execute(select(Room).where(Room.code == code))
        if result.scalar_one_or_none() is None:
            break
    
    # Создаем комнату
    room = Room(
        code=code,
        title=title,
        owner_id=owner_id,
        status=RoomStatus.COLLECTING
    )
    
    session.add(room)
    await session.commit()
    await session.refresh(room)
    
    # Добавляем владельца как участника и админа
    participant = Participant(
        user_id=owner_id,
        room_id=room.id,
        is_admin=True
    )
    session.add(participant)
    await session.commit()
    
    return room


async def get_room_by_code(session: AsyncSession, code: str) -> Optional[Room]:
    """Получить комнату по коду"""
    result = await session.execute(
        select(Room)
        .where(Room.code == code.upper())
        .options(selectinload(Room.participants).selectinload(Participant.user))
    )
    return result.scalar_one_or_none()


async def get_room_by_id(session: AsyncSession, room_id: int) -> Optional[Room]:
    """Получить комнату по ID"""
    result = await session.execute(
        select(Room)
        .where(Room.id == room_id)
        .options(selectinload(Room.participants).selectinload(Participant.user))
    )
    return result.scalar_one_or_none()


async def get_user_rooms(session: AsyncSession, user_id: int) -> List[Room]:
    """Получить все комнаты пользователя"""
    result = await session.execute(
        select(Room)
        .join(Participant)
        .where(Participant.user_id == user_id)
        .options(selectinload(Room.participants))
        .order_by(Room.created_at.desc())
    )
    return list(result.scalars().all())


async def get_participant(session: AsyncSession, user_id: int, room_id: int) -> Optional[Participant]:
    """Получить участника комнаты"""
    result = await session.execute(
        select(Participant)
        .where(Participant.user_id == user_id, Participant.room_id == room_id)
        .options(selectinload(Participant.room), selectinload(Participant.user))
    )
    return result.scalar_one_or_none()


async def is_room_admin(session: AsyncSession, user_id: int, room_id: int) -> bool:
    """Проверить, является ли пользователь администратором комнаты"""
    participant = await get_participant(session, user_id, room_id)
    return participant is not None and (participant.is_admin or participant.room.owner_id == user_id)


async def join_room(session: AsyncSession, user_id: int, room_id: int) -> Participant:
    """Присоединиться к комнате"""
    # Проверяем, не является ли пользователь уже участником
    participant = await get_participant(session, user_id, room_id)
    if participant:
        return participant
    
    # Создаем нового участника
    participant = Participant(
        user_id=user_id,
        room_id=room_id,
        is_admin=False
    )
    
    session.add(participant)
    await session.commit()
    await session.refresh(participant)
    
    return participant


async def leave_room(session: AsyncSession, user_id: int, room_id: int) -> bool:
    """Выйти из комнаты (до розыгрыша)"""
    participant = await get_participant(session, user_id, room_id)
    
    if not participant:
        return False
    
    # Проверяем статус комнаты
    if participant.room.status in [RoomStatus.ROLLED, RoomStatus.CLOSED]:
        return False
    
    await session.delete(participant)
    await session.commit()
    
    return True


async def update_room_status(session: AsyncSession, room_id: int):
    """Обновить статус комнаты на основе готовности участников"""
    room = await get_room_by_id(session, room_id)
    
    if not room or room.status in [RoomStatus.ROLLED, RoomStatus.CLOSED]:
        return
    
    participants = room.participants
    total = len(participants)
    ready_count = sum(1 for p in participants if p.is_ready)
    
    # Если все готовы и минимум участников достигнут
    if total >= config.MIN_PARTICIPANTS and ready_count == total:
        room.status = RoomStatus.READY
    else:
        room.status = RoomStatus.COLLECTING
    
    await session.commit()


def get_room_invite_link(bot_username: str, room_code: str) -> str:
    """Сгенерировать invite-ссылку для комнаты"""
    return f"https://t.me/{bot_username}?start=room_{room_code}"
