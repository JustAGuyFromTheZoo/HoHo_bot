"""
Обработчики заполнения профиля участника
"""
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, PhotoSize
from aiogram.fsm.context import FSMContext

import config
import texts
import keyboards
from states import ParticipantProfileStates
from models import RoomStatus
from utils import get_participant, get_room_by_id, update_room_status, is_room_admin
from database import async_session_maker

router = Router()


# === НАЧАЛО ЗАПОЛНЕНИЯ ПРОФИЛЯ ===
@router.callback_query(F.data.startswith("participant_fill:"))
async def callback_participant_fill(callback: CallbackQuery, state: FSMContext):
    """Начать заполнение профиля участника"""
    room_id = int(callback.data.split(":")[1])
    
    async with async_session_maker() as session:
        room = await get_room_by_id(session, room_id)
        participant = await get_participant(session, callback.from_user.id, room_id)
        
        if not room:
            await callback.answer("❌ Комната не найдена", show_alert=True)
            return
        
        if not participant:
            await callback.answer("❌ Вы не являетесь участником этой комнаты", show_alert=True)
            return
        
        # Проверяем статус комнаты
        if room.status.value in ["rolled", "closed"]:
            await callback.answer(texts.CANNOT_EDIT_AFTER_ROLL, show_alert=True)
            return
        
        # Проверяем что уже заполнено и начинаем с первого пустого поля
        if not participant.contact:
            # Начинаем с контакта
            await callback.message.answer(
                texts.CONTACT_REQUEST,
                reply_markup=keyboards.get_share_contact_keyboard(),
                parse_mode="HTML"
            )
            await state.set_state(ParticipantProfileStates.waiting_for_contact)
            await state.update_data(room_id=room_id, return_to_room=True)
        elif not participant.wish_text:
            # Контакт уже есть, переходим к пожеланиям
            await callback.message.edit_text(
                texts.WISH_REQUEST,
                reply_markup=keyboards.get_cancel_to_room_keyboard(room_id),
                parse_mode="HTML"
            )
            await state.set_state(ParticipantProfileStates.waiting_for_wish)
            await state.update_data(room_id=room_id, return_to_room=True)
        else:
            # Всё уже заполнено, показываем предпросмотр
            photo_status = "✅ Добавлено" if participant.photo_file_id else "❌ Не добавлено"
            
            profile_text = texts.PROFILE_PREVIEW.format(
                contact=participant.contact or "<i>не указан</i>",
                wish_text=participant.wish_text or "<i>не указаны</i>",
                photo_status=photo_status
            )
            
            await callback.message.edit_text(
                profile_text,
                reply_markup=keyboards.get_profile_preview_keyboard(room_id),
                parse_mode="HTML"
            )
            await state.clear()
    
    await callback.answer()


# === ШАГ 1: КОНТАКТ ===
@router.message(ParticipantProfileStates.waiting_for_contact, F.contact)
async def process_contact_shared(message: Message, state: FSMContext):
    """Обработка поделенного контакта Telegram"""
    from aiogram.types import ReplyKeyboardRemove
    
    data = await state.get_data()
    room_id = data.get("room_id")
    
    # Формируем контакт из данных Telegram
    contact = f"@{message.from_user.username}" if message.from_user.username else f"Telegram ID: {message.from_user.id}"
    if message.contact.phone_number:
        contact = f"{message.contact.phone_number} ({contact})"
    
    async with async_session_maker() as session:
        participant = await get_participant(session, message.from_user.id, room_id)
        
        if not participant:
            await message.answer("❌ Вы не являетесь участником этой комнаты", reply_markup=ReplyKeyboardRemove())
            await state.clear()
            return
        
        participant.contact = contact
        await session.commit()
    
    await message.answer(
        "✅ Контакт сохранён!",
        reply_markup=keyboards.get_profile_fill_continue_keyboard(room_id)
    )
    
    await state.set_state(ParticipantProfileStates.waiting_for_wish)


@router.message(ParticipantProfileStates.waiting_for_contact, F.text == "✏️ Ввести контакт вручную")
async def process_contact_manual_request(message: Message, state: FSMContext):
    """Запрос ручного ввода контакта"""
    from aiogram.types import ReplyKeyboardRemove
    
    data = await state.get_data()
    room_id = data.get("room_id")
    
    await message.answer(
        "Отправьте ваш контакт текстом (телефон, почта или соцсеть):\n\n<i>Пример: +7 999 123-45-67, email@example.com</i>",
        reply_markup=ReplyKeyboardRemove(),
        parse_mode="HTML"
    )


@router.message(ParticipantProfileStates.waiting_for_contact)
async def process_contact(message: Message, state: FSMContext):
    """Обработка контактной информации"""
    from aiogram.types import ReplyKeyboardRemove
    
    contact = message.text.strip()
    
    if len(contact) < 3:
        await message.answer("❌ Контакт слишком короткий. Минимум 3 символа.")
        return
    
    data = await state.get_data()
    room_id = data.get("room_id")
    
    async with async_session_maker() as session:
        participant = await get_participant(session, message.from_user.id, room_id)
        
        if not participant:
            await message.answer("❌ Вы не являетесь участником этой комнаты", reply_markup=ReplyKeyboardRemove())
            await state.clear()
            return
        
        participant.contact = contact
        await session.commit()
    
    await message.answer(
        "✅ Контакт сохранён!",
        reply_markup=keyboards.get_profile_fill_continue_keyboard(room_id)
    )
    
    await state.set_state(ParticipantProfileStates.waiting_for_wish)


# === ШАГ 2: ПОЖЕЛАНИЯ ===
@router.callback_query(F.data.startswith("participant_wish:"))
async def callback_participant_wish(callback: CallbackQuery, state: FSMContext):
    """Переход к вводу пожеланий"""
    room_id = int(callback.data.split(":")[1])
    
    await callback.message.edit_text(
        texts.WISH_REQUEST,
        reply_markup=keyboards.get_cancel_to_room_keyboard(room_id),
        parse_mode="HTML"
    )
    
    await state.set_state(ParticipantProfileStates.waiting_for_wish)
    await state.update_data(room_id=room_id, return_to_room=True)
    await callback.answer()


@router.message(ParticipantProfileStates.waiting_for_wish)
async def process_wish(message: Message, state: FSMContext):
    """Обработка пожеланий к подарку"""
    wish_text = message.text.strip()
    
    if len(wish_text) < 5:
        await message.answer("❌ Пожелания слишком короткие. Минимум 5 символов.")
        return
    
    data = await state.get_data()
    room_id = data.get("room_id")
    
    async with async_session_maker() as session:
        participant = await get_participant(session, message.from_user.id, room_id)
        
        if not participant:
            await message.answer("❌ Вы не являетесь участником этой комнаты")
            await state.clear()
            return
        
        participant.wish_text = wish_text
        await session.commit()
    
    await message.answer(
        "✅ Пожелания сохранены!",
        reply_markup=keyboards.get_photo_step_keyboard(room_id)
    )
    
    # Переходим к фото (но можно пропустить)
    await state.set_state(ParticipantProfileStates.waiting_for_photo)
    await state.update_data(return_to_room=True)


# === ШАГ 3: ФОТО (ОПЦИОНАЛЬНО) ===
@router.callback_query(F.data.startswith("participant_photo:"))
async def callback_participant_photo(callback: CallbackQuery, state: FSMContext):
    """Переход к добавлению фото"""
    room_id = int(callback.data.split(":")[1])
    
    await callback.message.edit_text(
        texts.PHOTO_REQUEST,
        parse_mode="HTML"
    )
    
    await state.set_state(ParticipantProfileStates.waiting_for_photo)
    await state.update_data(room_id=room_id, return_to_room=True)
    await callback.answer()


@router.message(ParticipantProfileStates.waiting_for_photo, F.photo)
async def process_photo(message: Message, state: FSMContext):
    """Обработка фотографии"""
    from aiogram.types import ReplyKeyboardRemove
    
    data = await state.get_data()
    room_id = data.get("room_id")
    
    # Берем наибольшее фото
    photo: PhotoSize = message.photo[-1]
    
    async with async_session_maker() as session:
        participant = await get_participant(session, message.from_user.id, room_id)
        
        if not participant:
            await message.answer("❌ Вы не являетесь участником этой комнаты", reply_markup=ReplyKeyboardRemove())
            await state.clear()
            return
        
        participant.photo_file_id = photo.file_id
        await session.commit()
        
        # Показываем предпросмотр профиля (пока сессия ещё открыта)
        photo_status = "✅ Добавлено" if participant.photo_file_id else "❌ Не добавлено"
        
        profile_text = texts.PROFILE_PREVIEW.format(
            contact=participant.contact or "<i>не указан</i>",
            wish_text=participant.wish_text or "<i>не указаны</i>",
            photo_status=photo_status
        )
        
        await message.answer(
            profile_text,
            reply_markup=keyboards.get_profile_preview_keyboard(room_id),
            parse_mode="HTML"
        )


@router.callback_query(F.data.startswith("participant_skip_photo:"))
async def callback_skip_photo(callback: CallbackQuery, state: FSMContext):
    """Пропустить добавление фото"""
    room_id = int(callback.data.split(":")[1])
    
    # Получаем данные профиля и показываем предпросмотр
    async with async_session_maker() as session:
        participant = await get_participant(session, callback.from_user.id, room_id)
        
        if not participant:
            await callback.answer("❌ Вы не являетесь участником этой комнаты", show_alert=True)
            await state.clear()
            return
        
        photo_status = "✅ Добавлено" if participant.photo_file_id else "❌ Не добавлено"
        
        profile_text = texts.PROFILE_PREVIEW.format(
            contact=participant.contact or "<i>не указан</i>",
            wish_text=participant.wish_text or "<i>не указаны</i>",
            photo_status=photo_status
        )
        
        await callback.message.edit_text(
            profile_text,
            reply_markup=keyboards.get_profile_preview_keyboard(room_id),
            parse_mode="HTML"
        )
    
    await callback.answer()


# === ПРЕДПРОСМОТР ПРОФИЛЯ ===
async def show_profile_preview(message: Message, room_id: int, state: FSMContext):
    """Показать предпросмотр профиля"""
    from aiogram.types import ReplyKeyboardRemove
    
    async with async_session_maker() as session:
        participant = await get_participant(session, message.from_user.id, room_id)
        
        if not participant:
            await message.answer("❌ Вы не являетесь участником этой комнаты", reply_markup=ReplyKeyboardRemove())
            await state.clear()
            return
        
        photo_status = "✅ Добавлено" if participant.photo_file_id else "❌ Не добавлено"
        
        profile_text = texts.PROFILE_PREVIEW.format(
            contact=participant.contact or "<i>не указан</i>",
            wish_text=participant.wish_text or "<i>не указаны</i>",
            photo_status=photo_status
        )
        
        await message.answer(
            profile_text,
            reply_markup=keyboards.get_profile_preview_keyboard(room_id),
            parse_mode="HTML"
        )


# === ЗАВЕРШЕНИЕ ЗАПОЛНЕНИЯ ПРОФИЛЯ ===
@router.callback_query(F.data.startswith("participant_finish:"))
async def callback_participant_finish(callback: CallbackQuery, state: FSMContext):
    """Завершить заполнение профиля"""
    room_id = int(callback.data.split(":")[1])
    
    async with async_session_maker() as session:
        participant = await get_participant(session, callback.from_user.id, room_id)
        
        if not participant:
            await callback.answer("❌ Вы не являетесь участником этой комнаты", show_alert=True)
            await state.clear()
            return
        
        # Проверяем, что все данные заполнены
        if not participant.contact or not participant.wish_text:
            await callback.answer("❌ Заполните все обязательные поля", show_alert=True)
            return
        
        participant.is_ready = True
        await session.commit()
        
        # Обновляем статус комнаты
        await update_room_status(session, room_id)
        
        # Получаем обновленную информацию о комнате
        room = await get_room_by_id(session, room_id)
        is_admin = await is_room_admin(session, callback.from_user.id, room_id)
        
        # Показываем соответствующее меню
        if is_admin:
            total_participants = len(room.participants)
            ready_participants = sum(1 for p in room.participants if p.is_ready)
            all_ready = ready_participants == total_participants and total_participants > 0
            min_participants_met = total_participants >= config.MIN_PARTICIPANTS
            
            additional_info = ""
            if room.status == RoomStatus.ROLLED:
                additional_info = "\n✅ <b>Розыгрыш завершён!</b>"
            elif room.status == RoomStatus.READY:
                additional_info = "\n✨ <b>Все готовы! Можно запускать розыгрыш.</b>"
            
            message_text = texts.ROOM_MENU_ADMIN.format(
                title=room.title,
                code=room.code,
                status_text=texts.STATUS_TEXTS.get(room.status.value, room.status.value),
                participants_count=total_participants,
                ready_count=ready_participants,
                additional_info=additional_info
            )
            
            keyboard = keyboards.get_room_menu_admin_keyboard(
                room_id, 
                room.status.value, 
                all_ready, 
                min_participants_met
            )
        else:
            message_text = texts.PROFILE_COMPLETED
            keyboard = keyboards.get_room_menu_participant_keyboard(
                room_id, room.status.value, True
            )
        
        await callback.message.edit_text(
            message_text,
            reply_markup=keyboard,
            parse_mode="HTML"
        )
    
    await state.clear()
    try:
        await callback.answer()
    except Exception:
        pass


# === РЕДАКТИРОВАНИЕ ПРОФИЛЯ ===
@router.callback_query(F.data.startswith("edit_contact:"))
async def callback_edit_contact(callback: CallbackQuery, state: FSMContext):
    """Редактировать контакт"""
    room_id = int(callback.data.split(":")[1])
    
    await callback.message.answer(
        texts.CONTACT_REQUEST,
        reply_markup=keyboards.get_share_contact_keyboard(),
        parse_mode="HTML"
    )
    
    await state.set_state(ParticipantProfileStates.editing_contact)
    await state.update_data(room_id=room_id, return_to_room=True)
    await callback.answer()


@router.message(ParticipantProfileStates.editing_contact, F.contact)
async def process_edit_contact_shared(message: Message, state: FSMContext):
    """Обработка поделенного контакта при редактировании"""
    from aiogram.types import ReplyKeyboardRemove
    
    data = await state.get_data()
    room_id = data.get("room_id")
    
    contact = f"@{message.from_user.username}" if message.from_user.username else f"Telegram ID: {message.from_user.id}"
    if message.contact.phone_number:
        contact = f"{message.contact.phone_number} ({contact})"
    
    async with async_session_maker() as session:
        participant = await get_participant(session, message.from_user.id, room_id)
        
        if not participant:
            await message.answer("❌ Вы не являетесь участником этой комнаты", reply_markup=ReplyKeyboardRemove())
            await state.clear()
            return
        
        participant.contact = contact
        await session.commit()
        
        # Показываем предпросмотр внутри той же сессии
        photo_status = "✅ Добавлено" if participant.photo_file_id else "❌ Не добавлено"
        
        profile_text = texts.PROFILE_PREVIEW.format(
            contact=participant.contact or "<i>не указан</i>",
            wish_text=participant.wish_text or "<i>не указаны</i>",
            photo_status=photo_status
        )
        
        await message.answer(
            "✅ Контакт обновлён!",
            reply_markup=ReplyKeyboardRemove()
        )
        await message.answer(
            profile_text,
            reply_markup=keyboards.get_profile_preview_keyboard(room_id),
            parse_mode="HTML"
        )


@router.message(ParticipantProfileStates.editing_contact, F.text == "✏️ Ввести контакт вручную")
async def process_edit_contact_manual_request(message: Message, state: FSMContext):
    """Запрос ручного ввода контакта при редактировании"""
    from aiogram.types import ReplyKeyboardRemove
    
    await message.answer(
        "Отправьте ваш контакт текстом:\n\n<i>Пример: +7 999 123-45-67, email@example.com</i>",
        reply_markup=ReplyKeyboardRemove(),
        parse_mode="HTML"
    )


@router.message(ParticipantProfileStates.editing_contact)
async def process_edit_contact(message: Message, state: FSMContext):
    """Обработка нового контакта"""
    from aiogram.types import ReplyKeyboardRemove
    
    contact = message.text.strip()
    
    if len(contact) < 3:
        await message.answer("❌ Контакт слишком короткий. Минимум 3 символа.")
        return
    
    data = await state.get_data()
    room_id = data.get("room_id")
    
    async with async_session_maker() as session:
        participant = await get_participant(session, message.from_user.id, room_id)
        
        if not participant:
            await message.answer("❌ Вы не являетесь участником этой комнаты", reply_markup=ReplyKeyboardRemove())
            await state.clear()
            return
        
        participant.contact = contact
        await session.commit()
        
        # Показываем предпросмотр
        photo_status = "✅ Добавлено" if participant.photo_file_id else "❌ Не добавлено"
        
        profile_text = texts.PROFILE_PREVIEW.format(
            contact=participant.contact or "<i>не указан</i>",
            wish_text=participant.wish_text or "<i>не указаны</i>",
            photo_status=photo_status
        )
        
        await message.answer(
            "✅ Контакт обновлён!",
            reply_markup=ReplyKeyboardRemove()
        )
        await message.answer(
            profile_text,
            reply_markup=keyboards.get_profile_preview_keyboard(room_id),
            parse_mode="HTML"
        )


@router.callback_query(F.data.startswith("participant_edit_wish:"))
async def callback_edit_wish(callback: CallbackQuery, state: FSMContext):
    """Редактировать пожелания"""
    room_id = int(callback.data.split(":")[1])
    
    await callback.message.edit_text(
        texts.WISH_REQUEST,
        reply_markup=keyboards.get_cancel_to_room_keyboard(room_id),
        parse_mode="HTML"
    )
    
    await state.set_state(ParticipantProfileStates.editing_wish)
    await state.update_data(room_id=room_id, return_to_room=True)
    await callback.answer()


@router.message(ParticipantProfileStates.editing_wish)
async def process_edit_wish(message: Message, state: FSMContext):
    """Обработка новых пожеланий"""
    wish_text = message.text.strip()
    
    if len(wish_text) < 5:
        await message.answer("❌ Пожелания слишком короткие. Минимум 5 символов.")
        return
    
    data = await state.get_data()
    room_id = data.get("room_id")
    
    async with async_session_maker() as session:
        participant = await get_participant(session, message.from_user.id, room_id)
        
        if not participant:
            await message.answer("❌ Вы не являетесь участником этой комнаты")
            await state.clear()
            return
        
        participant.wish_text = wish_text
        await session.commit()
        
        # Показываем предпросмотр
        photo_status = "✅ Добавлено" if participant.photo_file_id else "❌ Не добавлено"
        
        profile_text = texts.PROFILE_PREVIEW.format(
            contact=participant.contact or "<i>не указан</i>",
            wish_text=participant.wish_text or "<i>не указаны</i>",
            photo_status=photo_status
        )
        
        await message.answer(
            profile_text,
            reply_markup=keyboards.get_profile_preview_keyboard(room_id),
            parse_mode="HTML"
        )


@router.callback_query(F.data.startswith("participant_edit_photo:"))
async def callback_edit_photo(callback: CallbackQuery, state: FSMContext):
    """Редактировать/добавить фото"""
    room_id = int(callback.data.split(":")[1])
    
    await callback.message.edit_text(
        texts.PHOTO_REQUEST,
        parse_mode="HTML"
    )
    
    await state.set_state(ParticipantProfileStates.editing_photo)
    await state.update_data(room_id=room_id, return_to_room=True)
    await callback.answer()


@router.message(ParticipantProfileStates.editing_photo, F.photo)
async def process_edit_photo(message: Message, state: FSMContext):
    """Обработка нового фото"""
    data = await state.get_data()
    room_id = data.get("room_id")
    
    photo: PhotoSize = message.photo[-1]
    
    async with async_session_maker() as session:
        participant = await get_participant(session, message.from_user.id, room_id)
        
        if not participant:
            await message.answer("❌ Вы не являетесь участником этой комнаты")
            await state.clear()
            return
        
        participant.photo_file_id = photo.file_id
        await session.commit()
        
        # Показываем предпросмотр
        photo_status = "✅ Добавлено" if participant.photo_file_id else "❌ Не добавлено"
        
        profile_text = texts.PROFILE_PREVIEW.format(
            contact=participant.contact or "<i>не указан</i>",
            wish_text=participant.wish_text or "<i>не указаны</i>",
            photo_status=photo_status
        )
        
        await message.answer(
            profile_text,
            reply_markup=keyboards.get_profile_preview_keyboard(room_id),
            parse_mode="HTML"
        )


# === ПРОСМОТР СВОЕГО ПРОФИЛЯ ===
@router.callback_query(F.data.startswith("my_profile:"))
async def callback_my_profile(callback: CallbackQuery):
    """Показать свой профиль"""
    room_id = int(callback.data.split(":")[1])
    
    async with async_session_maker() as session:
        participant = await get_participant(session, callback.from_user.id, room_id)
        
        if not participant:
            await callback.answer("❌ Вы не являетесь участником этой комнаты", show_alert=True)
            return
        
        photo_status = "✅ Добавлено" if participant.photo_file_id else "❌ Не добавлено"
        
        profile_text = f"""👤 <b>Ваш профиль</b>

<b>Контакт:</b> {participant.contact or '<i>не указан</i>'}
<b>Пожелания:</b> {participant.wish_text or '<i>не указаны</i>'}
<b>Фото:</b> {photo_status}
<b>Статус:</b> {'✅ Готов' if participant.is_ready else '⏳ Не готов'}"""
        
        from aiogram.utils.keyboard import InlineKeyboardBuilder
        from aiogram.types import InlineKeyboardButton
        
        builder = InlineKeyboardBuilder()
        builder.row(
            InlineKeyboardButton(text="🔙 Назад", callback_data=f"room_menu:{room_id}")
        )
        
        await callback.message.edit_text(
            profile_text,
            reply_markup=builder.as_markup(),
            parse_mode="HTML"
        )
    
    await callback.answer()
