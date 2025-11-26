"""
Обработчики создания и управления комнатой
"""
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext

import texts
import keyboards
import config
from states import CreateRoomStates, RoomSettingsStates
from models import RoomStatus
from utils import (
    create_room, 
    get_room_by_id, 
    is_room_admin, 
    get_participant,
    update_room_status,
    get_room_invite_link,
    get_user_display_name
)
from database import async_session_maker

router = Router()


# === СОЗДАНИЕ КОМНАТЫ ===
@router.callback_query(F.data == "create_room")
async def callback_create_room(callback: CallbackQuery, state: FSMContext):
    """Начало создания комнаты"""
    await callback.message.edit_text(
        texts.ROOM_TITLE_REQUEST,
        reply_markup=keyboards.get_cancel_keyboard(),
        parse_mode="HTML"
    )
    await state.set_state(CreateRoomStates.waiting_for_title)
    await callback.answer()


@router.message(CreateRoomStates.waiting_for_title)
async def process_room_title(message: Message, state: FSMContext):
    """Обработка названия комнаты"""
    title = message.text.strip()
    
    if len(title) < 3:
        await message.answer("❌ Название слишком короткое. Минимум 3 символа.")
        return
    
    if len(title) > 100:
        await message.answer("❌ Название слишком длинное. Максимум 100 символов.")
        return
    
    # Создаем комнату
    async with async_session_maker() as session:
        room = await create_room(session, message.from_user.id, title)
        
        await message.answer(
            texts.ROOM_CREATED.format(title=room.title, code=room.code),
            reply_markup=keyboards.get_room_created_keyboard(room.id),
            parse_mode="HTML"
        )
    
    await state.clear()


# === МЕНЮ КОМНАТЫ ===
@router.callback_query(F.data.startswith("room_menu:"))
async def callback_room_menu(callback: CallbackQuery):
    """Показать меню комнаты"""
    room_id = int(callback.data.split(":")[1])
    
    async with async_session_maker() as session:
        room = await get_room_by_id(session, room_id)
        
        if not room:
            await callback.answer("❌ Комната не найдена", show_alert=True)
            return
        
        participant = await get_participant(session, callback.from_user.id, room_id)
        
        if not participant:
            await callback.answer("❌ Вы не являетесь участником этой комнаты", show_alert=True)
            return
        
        is_admin = await is_room_admin(session, callback.from_user.id, room_id)
        
        # Подсчет участников
        total_participants = len(room.participants)
        ready_participants = sum(1 for p in room.participants if p.is_ready)
        
        # Дополнительная информация для админа
        additional_info = ""
        if room.status == RoomStatus.ROLLED:
            additional_info = "\n✅ <b>Розыгрыш завершён!</b>"
        elif room.status == RoomStatus.READY:
            additional_info = "\n✨ <b>Все готовы! Можно запускать розыгрыш.</b>"
        
        # Формируем сообщение
        message_text = texts.ROOM_MENU_ADMIN.format(
            title=room.title,
            code=room.code,
            status_text=texts.STATUS_TEXTS.get(room.status.value, room.status.value),
            participants_count=total_participants,
            ready_count=ready_participants,
            additional_info=additional_info
        )
        
        # Выбираем клавиатуру
        if is_admin:
            all_ready = ready_participants == total_participants and total_participants > 0
            min_participants_met = total_participants >= config.MIN_PARTICIPANTS
            
            keyboard = keyboards.get_room_menu_admin_keyboard(
                room_id, 
                room.status.value, 
                all_ready, 
                min_participants_met
            )
        else:
            keyboard = keyboards.get_room_menu_participant_keyboard(
                room_id, 
                room.status.value, 
                participant.is_ready
            )
        
        await callback.message.edit_text(
            message_text,
            reply_markup=keyboard,
            parse_mode="HTML"
        )
    
    await callback.answer()


# === ПРАВИЛА КОМНАТЫ ===
@router.callback_query(F.data.startswith("room_rules:"))
async def callback_room_rules(callback: CallbackQuery):
    """Показать правила комнаты"""
    room_id = int(callback.data.split(":")[1])
    
    async with async_session_maker() as session:
        room = await get_room_by_id(session, room_id)
        
        if not room:
            await callback.answer("❌ Комната не найдена", show_alert=True)
            return
        
        # Проверяем права администратора
        is_admin = await is_room_admin(session, callback.from_user.id, room_id)
        
        if not is_admin:
            await callback.answer("❌ Только администратор может изменять правила", show_alert=True)
            return
        
        # Формируем текст правил и бюджета
        rules_text = room.rules_text if room.rules_text else texts.NO_RULES
        
        if room.budget_min and room.budget_max:
            budget_text = f"{room.budget_min}-{room.budget_max} ₽"
        elif room.budget_max:
            budget_text = f"До {room.budget_max} ₽"
        else:
            budget_text = texts.NO_BUDGET
        
        deadline_text = room.deadline.strftime("%d.%m.%Y") if room.deadline else "Не установлена"
        
        await callback.message.edit_text(
            texts.ROOM_RULES_MENU.format(
                rules_text=rules_text,
                budget_text=budget_text,
                deadline_text=deadline_text
            ),
            reply_markup=keyboards.get_room_rules_keyboard(room_id),
            parse_mode="HTML"
        )
    
    await callback.answer()


@router.callback_query(F.data.startswith("room_rules_edit_text:"))
async def callback_edit_rules_text(callback: CallbackQuery, state: FSMContext):
    """Начать редактирование текста правил"""
    room_id = int(callback.data.split(":")[1])
    
    await callback.message.edit_text(
        texts.RULES_TEXT_REQUEST,
        reply_markup=keyboards.get_cancel_to_room_keyboard(room_id),
        parse_mode="HTML"
    )
    
    await state.set_state(RoomSettingsStates.editing_rules_text)
    await state.update_data(room_id=room_id)
    await callback.answer()


@router.message(RoomSettingsStates.editing_rules_text)
async def process_rules_text(message: Message, state: FSMContext):
    """Обработка нового текста правил"""
    data = await state.get_data()
    room_id = data.get("room_id")
    
    rules_text = message.text.strip()
    
    async with async_session_maker() as session:
        room = await get_room_by_id(session, room_id)
        
        if not room:
            await message.answer("❌ Комната не найдена")
            await state.clear()
            return
        
        room.rules_text = rules_text
        await session.commit()
        
        await message.answer(
            texts.RULES_UPDATED,
            reply_markup=keyboards.get_room_rules_keyboard(room_id),
            parse_mode="HTML"
        )
    
    await state.clear()


# === БЮДЖЕТ ===
@router.callback_query(F.data.startswith("room_budget_menu:"))
async def callback_budget_menu(callback: CallbackQuery):
    """Показать меню выбора бюджета"""
    room_id = int(callback.data.split(":")[1])
    
    await callback.message.edit_text(
        "💰 <b>Выберите бюджет для подарков:</b>",
        reply_markup=keyboards.get_budget_menu_keyboard(room_id),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data.startswith("set_budget:"))
async def callback_set_budget(callback: CallbackQuery):
    """Установить бюджет"""
    parts = callback.data.split(":")
    room_id = int(parts[1])
    budget_min = int(parts[2])
    budget_max = int(parts[3])
    
    async with async_session_maker() as session:
        room = await get_room_by_id(session, room_id)
        
        if not room:
            await callback.answer("❌ Комната не найдена", show_alert=True)
            return
        
        room.budget_min = budget_min if budget_min > 0 else None
        room.budget_max = budget_max
        await session.commit()
        
        budget_text = f"до {budget_max} ₽" if budget_min == 0 else f"{budget_min}-{budget_max} ₽"
        
        await callback.message.edit_text(
            texts.BUDGET_SET.format(budget_text=budget_text),
            reply_markup=keyboards.get_room_rules_keyboard(room_id),
            parse_mode="HTML"
        )
    
    await callback.answer()


@router.callback_query(F.data.startswith("set_custom_budget:"))
async def callback_set_custom_budget(callback: CallbackQuery, state: FSMContext):
    """Начать ввод кастомного бюджета"""
    room_id = int(callback.data.split(":")[1])
    
    await callback.message.edit_text(
        "✏️ <b>Свой бюджет</b>\n\nВведите максимальную сумму бюджета в рублях (например: 1500)\n\nИли укажите диапазон через дефис (например: 500-1500)",
        reply_markup=keyboards.get_cancel_to_room_keyboard(room_id),
        parse_mode="HTML"
    )
    
    await state.set_state(RoomSettingsStates.editing_custom_budget)
    await state.update_data(room_id=room_id)
    await callback.answer()


@router.message(RoomSettingsStates.editing_custom_budget)
async def process_custom_budget(message: Message, state: FSMContext):
    """Обработка кастомного бюджета"""
    data = await state.get_data()
    room_id = data.get("room_id")
    
    budget_text = message.text.strip()
    
    try:
        if "-" in budget_text:
            # Диапазон
            parts = budget_text.split("-")
            budget_min = int(parts[0].strip())
            budget_max = int(parts[1].strip())
            
            if budget_min >= budget_max:
                await message.answer("❌ Минимальная сумма должна быть меньше максимальной")
                return
        else:
            # Только максимум
            budget_min = 0
            budget_max = int(budget_text)
        
        if budget_max <= 0:
            await message.answer("❌ Бюджет должен быть больше 0")
            return
        
        async with async_session_maker() as session:
            room = await get_room_by_id(session, room_id)
            
            if not room:
                await message.answer("❌ Комната не найдена")
                await state.clear()
                return
            
            room.budget_min = budget_min if budget_min > 0 else None
            room.budget_max = budget_max
            await session.commit()
            
            result_text = f"до {budget_max} ₽" if budget_min == 0 else f"{budget_min}-{budget_max} ₽"
            
            await message.answer(
                texts.BUDGET_SET.format(budget_text=result_text),
                reply_markup=keyboards.get_room_rules_keyboard(room_id),
                parse_mode="HTML"
            )
        
        await state.clear()
        
    except ValueError:
        await message.answer("❌ Неверный формат. Введите число (например: 1500) или диапазон (например: 500-1500)")


# === ПРИГЛАШЕНИЕ В КОМНАТУ ===
@router.callback_query(F.data.startswith("room_invite:"))
async def callback_room_invite(callback: CallbackQuery):
    """Показать ссылку-приглашение"""
    room_id = int(callback.data.split(":")[1])
    
    async with async_session_maker() as session:
        room = await get_room_by_id(session, room_id)
        
        if not room:
            await callback.answer("❌ Комната не найдена", show_alert=True)
            return
        
        invite_link = get_room_invite_link(config.BOT_USERNAME, room.code)
        
        await callback.message.edit_text(
            texts.INVITE_LINK_MESSAGE.format(
                code=room.code,
                invite_link=invite_link
            ),
            reply_markup=keyboards.get_room_menu_admin_keyboard(
                room_id, room.status.value, False, False
            ),
            parse_mode="HTML"
        )
    
    await callback.answer("📋 Ссылка и код скопированы", show_alert=False)


# === СПИСОК УЧАСТНИКОВ ===
@router.callback_query(F.data.startswith("room_participants:"))
async def callback_room_participants(callback: CallbackQuery):
    """Показать список участников комнаты"""
    room_id = int(callback.data.split(":")[1])
    
    async with async_session_maker() as session:
        room = await get_room_by_id(session, room_id)
        
        if not room:
            await callback.answer("❌ Комната не найдена", show_alert=True)
            return
        
        participants_info = []
        
        for participant in room.participants:
            emoji = "✅" if participant.is_ready else "⏳"
            name = get_user_display_name(participant.user)
            admin_badge = "👑" if participant.is_admin else ""
            contact = participant.contact if participant.contact else "<i>не указан</i>"
            ready_status = "Да ✅" if participant.is_ready else "Нет ⏳"
            
            participants_info.append(
                texts.PARTICIPANT_INFO_LINE.format(
                    emoji=emoji,
                    name=name,
                    admin_badge=admin_badge,
                    contact=contact,
                    ready_status=ready_status
                )
            )
        
        from aiogram.utils.keyboard import InlineKeyboardBuilder
        from aiogram.types import InlineKeyboardButton
        
        builder = InlineKeyboardBuilder()
        builder.row(
            InlineKeyboardButton(text="🔙 Назад", callback_data=f"room_menu:{room_id}")
        )
        
        await callback.message.edit_text(
            texts.PARTICIPANTS_LIST.format(
                title=room.title,
                participants_info="\n\n".join(participants_info)
            ),
            reply_markup=builder.as_markup(),
            parse_mode="HTML"
        )
    
    await callback.answer()


# === ЗАКРЫТИЕ КОМНАТЫ ===
@router.callback_query(F.data.startswith("room_close_for_new:"))
async def callback_close_for_new_participants(callback: CallbackQuery):
    """Закрыть комнату для новых участников"""
    room_id = int(callback.data.split(":")[1])
    
    async with async_session_maker() as session:
        room = await get_room_by_id(session, room_id)
        
        if not room:
            await callback.answer("❌ Комната не найдена", show_alert=True)
            return
        
        is_admin = await is_room_admin(session, callback.from_user.id, room_id)
        
        if not is_admin:
            await callback.answer("❌ Только администратор может закрыть комнату", show_alert=True)
            return
        
        # Проверяем минимальное количество участников
        if len(room.participants) < config.MIN_PARTICIPANTS:
            await callback.answer(
                f"❌ Недостаточно участников. Минимум: {config.MIN_PARTICIPANTS}",
                show_alert=True
            )
            return
        
        room.status = RoomStatus.COLLECTING
        await session.commit()
        
        await callback.answer("✅ Комната закрыта для новых участников", show_alert=True)
        
        # Обновляем меню
        total_participants = len(room.participants)
        ready_participants = sum(1 for p in room.participants if p.is_ready)
        all_ready = ready_participants == total_participants and total_participants > 0
        min_participants_met = total_participants >= config.MIN_PARTICIPANTS
        
        message_text = texts.ROOM_MENU_ADMIN.format(
            title=room.title,
            code=room.code,
            status_text=texts.STATUS_TEXTS.get(room.status.value, room.status.value),
            participants_count=total_participants,
            ready_count=ready_participants,
            additional_info=""
        )
        
        await callback.message.edit_text(
            message_text,
            reply_markup=keyboards.get_room_menu_admin_keyboard(
                room_id,
                room.status.value,
                all_ready,
                min_participants_met
            ),
            parse_mode="HTML"
        )


@router.callback_query(F.data.startswith("room_close_confirm:"))
async def callback_close_room_confirm(callback: CallbackQuery):
    """Подтверждение закрытия комнаты"""
    room_id = int(callback.data.split(":")[1])
    
    async with async_session_maker() as session:
        room = await get_room_by_id(session, room_id)
        
        if not room:
            await callback.answer("❌ Комната не найдена", show_alert=True)
            return
        
        await callback.message.edit_text(
            texts.CLOSE_ROOM_CONFIRMATION.format(title=room.title),
            reply_markup=keyboards.get_close_room_confirmation_keyboard(room_id),
            parse_mode="HTML"
        )
    
    await callback.answer()


@router.callback_query(F.data.startswith("room_close:"))
async def callback_close_room(callback: CallbackQuery):
    """Закрыть комнату"""
    room_id = int(callback.data.split(":")[1])
    
    async with async_session_maker() as session:
        room = await get_room_by_id(session, room_id)
        
        if not room:
            await callback.answer("❌ Комната не найдена", show_alert=True)
            return
        
        is_admin = await is_room_admin(session, callback.from_user.id, room_id)
        
        if not is_admin:
            await callback.answer("❌ Только администратор может закрыть комнату", show_alert=True)
            return
        
        room.status = RoomStatus.CLOSED
        await session.commit()
        
        await callback.message.edit_text(
            texts.ROOM_CLOSED_SUCCESS.format(title=room.title),
            reply_markup=keyboards.get_back_to_main_keyboard(),
            parse_mode="HTML"
        )
    
    await callback.answer()


# === УСТАНОВКА ДАТЫ ОКОНЧАНИЯ ===
@router.callback_query(F.data.startswith("room_set_deadline:"))
async def callback_set_deadline(callback: CallbackQuery, state: FSMContext):
    """Начать установку даты окончания"""
    room_id = int(callback.data.split(":")[1])
    
    async with async_session_maker() as session:
        is_admin = await is_room_admin(session, callback.from_user.id, room_id)
        
        if not is_admin:
            await callback.answer("❌ Только администратор может изменять настройки", show_alert=True)
            return
    
    await callback.message.edit_text(
        texts.DEADLINE_REQUEST,
        reply_markup=keyboards.get_cancel_to_room_keyboard(room_id),
        parse_mode="HTML"
    )
    
    await state.set_state(RoomSettingsStates.editing_deadline)
    await state.update_data(room_id=room_id)
    await callback.answer()


@router.message(RoomSettingsStates.editing_deadline)
async def process_deadline(message: Message, state: FSMContext):
    """Обработка даты окончания"""
    from datetime import datetime
    
    date_text = message.text.strip()
    data = await state.get_data()
    room_id = data.get("room_id")
    
    # Парсим дату
    try:
        deadline = datetime.strptime(date_text, "%d.%m.%Y")
        
        # Проверяем, что дата в будущем
        if deadline < datetime.now():
            await message.answer("❌ Дата должна быть в будущем.")
            return
        
    except ValueError:
        await message.answer(texts.DEADLINE_INVALID, parse_mode="HTML")
        return
    
    async with async_session_maker() as session:
        room = await get_room_by_id(session, room_id)
        
        if not room:
            await message.answer("❌ Комната не найдена")
            await state.clear()
            return
        
        room.deadline = deadline
        await session.commit()
    
    await message.answer(
        texts.DEADLINE_SET.format(date=deadline.strftime("%d.%m.%Y")),
        parse_mode="HTML"
    )
    
    await message.answer(
        f"🏠 <b>Комната «{room.title}»</b>",
        reply_markup=keyboards.get_room_rules_keyboard(room_id),
        parse_mode="HTML"
    )
    
    await state.clear()
