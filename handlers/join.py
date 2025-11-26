"""
Обработчики присоединения к комнате
"""
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext

import texts
import keyboards
from states import JoinRoomStates
from utils import get_room_by_code, join_room, get_participant, leave_room
from database import async_session_maker

router = Router()


@router.callback_query(F.data == "join_room")
async def callback_join_room(callback: CallbackQuery, state: FSMContext):
    """Начало присоединения к комнате"""
    await callback.message.edit_text(
        texts.JOIN_ROOM_REQUEST,
        reply_markup=keyboards.get_cancel_keyboard(),
        parse_mode="HTML"
    )
    await state.set_state(JoinRoomStates.waiting_for_code)
    await callback.answer()


@router.message(JoinRoomStates.waiting_for_code)
async def process_room_code(message: Message, state: FSMContext):
    """Обработка кода комнаты"""
    code = message.text.strip().upper()
    
    async with async_session_maker() as session:
        room = await get_room_by_code(session, code)
        
        if not room or room.status.value == "closed":
            await message.answer(
                texts.ROOM_NOT_FOUND.format(code=code),
                reply_markup=keyboards.get_main_menu_keyboard(),
                parse_mode="HTML"
            )
            await state.clear()
            return
        
        # Проверяем, не является ли пользователь уже участником
        participant = await get_participant(session, message.from_user.id, room.id)
        
        if participant:
            await message.answer(
                texts.ALREADY_IN_ROOM,
                reply_markup=keyboards.get_room_menu_participant_keyboard(
                    room.id, room.status.value, participant.is_ready
                ),
                parse_mode="HTML"
            )
        else:
            # Добавляем в комнату
            participant = await join_room(session, message.from_user.id, room.id)
            
            await message.answer(
                texts.JOINED_ROOM.format(title=room.title),
                reply_markup=keyboards.get_room_menu_participant_keyboard(
                    room.id, room.status.value, participant.is_ready
                ),
                parse_mode="HTML"
            )
    
    await state.clear()


# === ВЫХОД ИЗ КОМНАТЫ ===
@router.callback_query(F.data.startswith("leave_room_confirm:"))
async def callback_leave_room_confirm(callback: CallbackQuery):
    """Подтверждение выхода из комнаты"""
    room_id = int(callback.data.split(":")[1])
    
    async with async_session_maker() as session:
        from utils import get_room_by_id
        room = await get_room_by_id(session, room_id)
        
        if not room:
            await callback.answer("❌ Комната не найдена", show_alert=True)
            return
        
        # Проверяем статус комнаты
        if room.status.value in ["rolled", "closed"]:
            await callback.answer(texts.CANNOT_LEAVE_AFTER_ROLL, show_alert=True)
            return
        
        await callback.message.edit_text(
            texts.LEAVE_ROOM_CONFIRMATION.format(title=room.title),
            reply_markup=keyboards.get_leave_room_confirmation_keyboard(room_id),
            parse_mode="HTML"
        )
    
    await callback.answer()


@router.callback_query(F.data.startswith("leave_room:"))
async def callback_leave_room(callback: CallbackQuery):
    """Выйти из комнаты"""
    room_id = int(callback.data.split(":")[1])
    
    async with async_session_maker() as session:
        from utils import get_room_by_id
        room = await get_room_by_id(session, room_id)
        
        if not room:
            await callback.answer("❌ Комната не найдена", show_alert=True)
            return
        
        # Выходим из комнаты
        success = await leave_room(session, callback.from_user.id, room_id)
        
        if success:
            await callback.message.edit_text(
                texts.LEFT_ROOM.format(title=room.title),
                reply_markup=keyboards.get_back_to_main_keyboard(),
                parse_mode="HTML"
            )
        else:
            await callback.answer(texts.CANNOT_LEAVE_AFTER_ROLL, show_alert=True)
    
    await callback.answer()
