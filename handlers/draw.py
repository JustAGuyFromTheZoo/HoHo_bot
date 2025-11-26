"""
Обработчики розыгрыша и результатов
"""
from aiogram import Router, F, Bot
from aiogram.types import CallbackQuery
from sqlalchemy import select

import texts
import keyboards
import config
from models import RoomStatus, Assignment
from utils import (
    get_room_by_id, 
    is_room_admin, 
    perform_draw,
    get_santa_assignment,
    get_participant,
    get_user_display_name,
    mark_assignment_notified
)
from database import async_session_maker

router = Router()


# === ЗАПУСК РОЗЫГРЫША ===
@router.callback_query(F.data.startswith("room_roll:"))
async def callback_room_roll(callback: CallbackQuery):
    """Показать подтверждение розыгрыша"""
    room_id = int(callback.data.split(":")[1])
    
    async with async_session_maker() as session:
        room = await get_room_by_id(session, room_id)
        
        if not room:
            await callback.answer("❌ Комната не найдена", show_alert=True)
            return
        
        # Проверяем права администратора
        is_admin = await is_room_admin(session, callback.from_user.id, room_id)
        
        if not is_admin:
            await callback.answer(texts.ONLY_ADMIN, show_alert=True)
            return
        
        # Проверяем статус комнаты
        if room.status == RoomStatus.ROLLED:
            await callback.answer(texts.ROLL_ALREADY_DONE, show_alert=True)
            return
        
        # Проверяем количество участников
        total_participants = len(room.participants)
        ready_participants = sum(1 for p in room.participants if p.is_ready)
        
        if total_participants < config.MIN_PARTICIPANTS:
            await callback.answer(
                texts.NOT_ENOUGH_PARTICIPANTS.format(
                    min_count=config.MIN_PARTICIPANTS,
                    current_count=total_participants
                ),
                show_alert=True
            )
            return
        
        if ready_participants != total_participants:
            await callback.answer(
                texts.NOT_ALL_READY.format(
                    ready_count=ready_participants,
                    total_count=total_participants
                ),
                show_alert=True
            )
            return
        
        # Показываем подтверждение
        await callback.message.edit_text(
            texts.ROLL_CONFIRMATION,
            reply_markup=keyboards.get_roll_confirmation_keyboard(room_id),
            parse_mode="HTML"
        )
    
    await callback.answer()


@router.callback_query(F.data.startswith("room_roll_confirm:"))
async def callback_room_roll_confirm(callback: CallbackQuery):
    """Подтвердить и провести розыгрыш"""
    room_id = int(callback.data.split(":")[1])
    
    # Сообщаем о начале розыгрыша
    await callback.message.edit_text(
        texts.ROLL_IN_PROGRESS,
        parse_mode="HTML"
    )
    
    async with async_session_maker() as session:
        room = await get_room_by_id(session, room_id)
        
        if not room:
            await callback.answer("❌ Комната не найдена", show_alert=True)
            return
        
        # Проверяем права администратора
        is_admin = await is_room_admin(session, callback.from_user.id, room_id)
        
        if not is_admin:
            await callback.answer(texts.ONLY_ADMIN, show_alert=True)
            return
        
        # Проводим розыгрыш
        success = await perform_draw(session, room_id)
        
        if not success:
            await callback.message.edit_text(
                "❌ Не удалось провести розыгрыш. Попробуйте позже.",
                reply_markup=keyboards.get_room_menu_admin_keyboard(
                    room_id, "collecting", False, False
                ),
                parse_mode="HTML"
            )
            await callback.answer()
            return
        
        # Получаем обновленную комнату
        room = await get_room_by_id(session, room_id)
        
        # Отправляем уведомления всем Сантам
        bot: Bot = callback.bot
        await send_santa_notifications(bot, session, room_id)
        
        # Уведомляем администратора
        await callback.message.edit_text(
            texts.ROLL_COMPLETED_ADMIN,
            reply_markup=keyboards.get_room_menu_admin_keyboard(
                room_id, room.status.value, True, True
            ),
            parse_mode="HTML"
        )
    
    await callback.answer("✅ Розыгрыш завершён!")


async def send_santa_notifications(bot: Bot, session, room_id: int):
    """Отправить уведомления всем Сантам"""
    # Получаем все назначения в комнате
    result = await session.execute(
        select(Assignment)
        .where(Assignment.room_id == room_id)
    )
    assignments = result.scalars().all()
    
    for assignment in assignments:
        # Получаем данные получателя
        recipient_participant = await get_participant(
            session, 
            assignment.recipient_user_id, 
            room_id
        )
        
        if not recipient_participant:
            continue
        
        recipient_name = get_user_display_name(recipient_participant.user)
        recipient_contact = recipient_participant.contact or "<i>не указан</i>"
        recipient_wish = recipient_participant.wish_text or "<i>не указаны</i>"
        
        # Формируем сообщение
        message_text = texts.SANTA_ASSIGNMENT.format(
            recipient_name=recipient_name,
            recipient_contact=recipient_contact,
            recipient_wish=recipient_wish
        )
        
        try:
            # Если есть фото получателя
            if recipient_participant.photo_file_id:
                await bot.send_photo(
                    chat_id=assignment.santa_user_id,
                    photo=recipient_participant.photo_file_id,
                    caption=texts.SANTA_ASSIGNMENT_WITH_PHOTO.format(
                        recipient_name=recipient_name,
                        recipient_contact=recipient_contact,
                        recipient_wish=recipient_wish
                    ),
                    reply_markup=keyboards.get_show_recipient_keyboard(room_id),
                    parse_mode="HTML"
                )
            else:
                await bot.send_message(
                    chat_id=assignment.santa_user_id,
                    text=message_text,
                    reply_markup=keyboards.get_show_recipient_keyboard(room_id),
                    parse_mode="HTML"
                )
            
            # Отмечаем, что уведомление отправлено
            await mark_assignment_notified(session, assignment.id)
            
        except Exception as e:
            # Логируем ошибку, но продолжаем
            print(f"Ошибка отправки уведомления пользователю {assignment.santa_user_id}: {e}")
    
    # Отправляем общее уведомление всем получателям
    participants = await session.execute(
        select(Assignment)
        .where(Assignment.room_id == room_id)
    )
    
    for assignment in participants.scalars().all():
        try:
            await bot.send_message(
                chat_id=assignment.recipient_user_id,
                text=texts.RECIPIENT_NOTIFICATION,
                parse_mode="HTML"
            )
        except Exception as e:
            print(f"Ошибка отправки уведомления получателю {assignment.recipient_user_id}: {e}")


# === ПРОСМОТР НАЗНАЧЕНИЯ (ДЛЯ САНТЫ) ===
@router.callback_query(F.data.startswith("show_recipient:"))
async def callback_show_recipient(callback: CallbackQuery):
    """Показать информацию о получателе"""
    room_id = int(callback.data.split(":")[1])
    
    async with async_session_maker() as session:
        room = await get_room_by_id(session, room_id)
        
        if not room:
            await callback.answer("❌ Комната не найдена", show_alert=True)
            return
        
        # Проверяем, что розыгрыш проведен
        if room.status != RoomStatus.ROLLED:
            await callback.answer("❌ Розыгрыш ещё не проведён", show_alert=True)
            return
        
        # Получаем назначение для Санты
        assignment = await get_santa_assignment(session, callback.from_user.id, room_id)
        
        if not assignment:
            await callback.answer("❌ Назначение не найдено", show_alert=True)
            return
        
        # Получаем данные получателя
        recipient_participant = await get_participant(
            session, 
            assignment.recipient_user_id, 
            room_id
        )
        
        if not recipient_participant:
            await callback.answer("❌ Данные получателя не найдены", show_alert=True)
            return
        
        recipient_name = get_user_display_name(recipient_participant.user)
        recipient_contact = recipient_participant.contact or "<i>не указан</i>"
        recipient_wish = recipient_participant.wish_text or "<i>не указаны</i>"
        
        # Формируем сообщение
        if recipient_participant.photo_file_id:
            # Если есть фото, отправляем новое сообщение с фото
            await callback.bot.send_photo(
                chat_id=callback.from_user.id,
                photo=recipient_participant.photo_file_id,
                caption=texts.SANTA_ASSIGNMENT_WITH_PHOTO.format(
                    recipient_name=recipient_name,
                    recipient_contact=recipient_contact,
                    recipient_wish=recipient_wish
                ),
                reply_markup=keyboards.get_show_recipient_keyboard(room_id),
                parse_mode="HTML"
            )
            await callback.answer("📩 Информация о получателе отправлена")
        else:
            await callback.message.edit_text(
                texts.SANTA_ASSIGNMENT.format(
                    recipient_name=recipient_name,
                    recipient_contact=recipient_contact,
                    recipient_wish=recipient_wish
                ),
                reply_markup=keyboards.get_show_recipient_keyboard(room_id),
                parse_mode="HTML"
            )
            await callback.answer()


# === ОТМЕТИТЬ ПОДАРОК ГОТОВЫМ ===
@router.callback_query(F.data.startswith("gift_ready:"))
async def callback_gift_ready(callback: CallbackQuery):
    """Отметить, что подарок подготовлен"""
    room_id = int(callback.data.split(":")[1])
    
    async with async_session_maker() as session:
        participant = await get_participant(session, callback.from_user.id, room_id)
        
        if not participant:
            await callback.answer("❌ Вы не являетесь участником этой комнаты", show_alert=True)
            return
        
        participant.gift_ready = True
        await session.commit()
        
        await callback.answer(texts.GIFT_READY_MARKED, show_alert=False)


# === ПРОСМОТР РАСПРЕДЕЛЕНИЯ (ДЛЯ АДМИНА) ===
@router.callback_query(F.data.startswith("room_assignments:"))
async def callback_room_assignments(callback: CallbackQuery):
    """Показать распределение (только для админа)"""
    room_id = int(callback.data.split(":")[1])
    
    async with async_session_maker() as session:
        room = await get_room_by_id(session, room_id)
        
        if not room:
            await callback.answer("❌ Комната не найдена", show_alert=True)
            return
        
        # Проверяем права администратора
        is_admin = await is_room_admin(session, callback.from_user.id, room_id)
        
        if not is_admin:
            await callback.answer(texts.ONLY_ADMIN, show_alert=True)
            return
        
        # Получаем все назначения
        result = await session.execute(
            select(Assignment)
            .where(Assignment.room_id == room_id)
        )
        assignments = result.scalars().all()
        
        if not assignments:
            await callback.answer("❌ Розыгрыш ещё не проведён", show_alert=True)
            return
        
        # Формируем список назначений
        assignments_info = []
        for assignment in assignments:
            santa_participant = await get_participant(
                session, 
                assignment.santa_user_id, 
                room_id
            )
            recipient_participant = await get_participant(
                session, 
                assignment.recipient_user_id, 
                room_id
            )
            
            if santa_participant and recipient_participant:
                santa_name = get_user_display_name(santa_participant.user)
                recipient_name = get_user_display_name(recipient_participant.user)
                gift_status = "✅" if santa_participant.gift_ready else "⏳"
                
                assignments_info.append(
                    f"{gift_status} <b>{santa_name}</b> → <b>{recipient_name}</b>"
                )
        
        from aiogram.utils.keyboard import InlineKeyboardBuilder
        from aiogram.types import InlineKeyboardButton
        
        builder = InlineKeyboardBuilder()
        builder.row(
            InlineKeyboardButton(text="🔙 Назад", callback_data=f"room_menu:{room_id}")
        )
        
        await callback.message.edit_text(
            f"📊 <b>Распределение в комнате «{room.title}»</b>\n\n" + 
            "\n".join(assignments_info) +
            "\n\n<i>✅ - подарок подготовлен\n⏳ - в процессе</i>",
            reply_markup=builder.as_markup(),
            parse_mode="HTML"
        )
    
    await callback.answer()
