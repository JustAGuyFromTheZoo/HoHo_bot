"""
Алгоритм розыгрыша - дерранжмент (derangement)
Каждый участник получает другого участника, никто не может получить самого себя
"""
import random
from typing import List, Dict
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models import Room, Participant, Assignment, RoomStatus


def create_derangement(items: List[int]) -> Dict[int, int]:
    """
    Создать дерранжмент (перестановку без фиксированных точек)
    
    Args:
        items: Список ID участников
    
    Returns:
        Словарь {santa_id: recipient_id}
    """
    if len(items) < 2:
        raise ValueError("Нужно минимум 2 участника")
    
    n = len(items)
    recipients = items.copy()
    
    # Пытаемся создать дерранжмент (с ограничением попыток)
    max_attempts = 1000
    for attempt in range(max_attempts):
        random.shuffle(recipients)
        
        # Проверяем, что никто не получил самого себя
        is_valid = True
        for i in range(n):
            if items[i] == recipients[i]:
                is_valid = False
                break
        
        if is_valid:
            # Создаем словарь santa -> recipient
            return {items[i]: recipients[i] for i in range(n)}
    
    # Если не удалось создать случайным образом, используем циклический сдвиг
    # Это гарантированно даст дерранжмент
    return {items[i]: items[(i + 1) % n] for i in range(n)}


async def perform_draw(session: AsyncSession, room_id: int) -> bool:
    """
    Провести розыгрыш в комнате
    
    Args:
        session: Сессия базы данных
        room_id: ID комнаты
    
    Returns:
        True если розыгрыш успешен, False если нет
    """
    # Получаем комнату с участниками
    result = await session.execute(
        select(Room)
        .where(Room.id == room_id)
    )
    room = result.scalar_one_or_none()
    
    if not room:
        return False
    
    # Проверяем статус комнаты
    if room.status == RoomStatus.ROLLED:
        return False  # Уже проведен
    
    # Получаем всех готовых участников
    result = await session.execute(
        select(Participant)
        .where(Participant.room_id == room_id, Participant.is_ready == True)
    )
    participants = list(result.scalars().all())
    
    if len(participants) < 2:
        return False
    
    # Создаем дерранжмент
    participant_ids = [p.user_id for p in participants]
    assignments_dict = create_derangement(participant_ids)
    
    # Сохраняем назначения в базу
    for santa_id, recipient_id in assignments_dict.items():
        assignment = Assignment(
            room_id=room_id,
            santa_user_id=santa_id,
            recipient_user_id=recipient_id,
            notified=False
        )
        session.add(assignment)
    
    # Обновляем статус комнаты
    room.status = RoomStatus.ROLLED
    room.rolled_at = datetime.utcnow()
    
    await session.commit()
    
    return True


async def get_santa_assignment(session: AsyncSession, user_id: int, room_id: int) -> Assignment:
    """
    Получить назначение для Санты (кому он дарит)
    
    Args:
        session: Сессия базы данных
        user_id: ID пользователя (Санты)
        room_id: ID комнаты
    
    Returns:
        Объект Assignment или None
    """
    result = await session.execute(
        select(Assignment)
        .where(Assignment.santa_user_id == user_id, Assignment.room_id == room_id)
    )
    return result.scalar_one_or_none()


async def mark_assignment_notified(session: AsyncSession, assignment_id: int):
    """Отметить, что Санта был уведомлен"""
    result = await session.execute(
        select(Assignment)
        .where(Assignment.id == assignment_id)
    )
    assignment = result.scalar_one_or_none()
    
    if assignment:
        assignment.notified = True
        await session.commit()
