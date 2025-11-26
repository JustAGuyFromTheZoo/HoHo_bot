"""
Базовые обработчики: старт, главное меню
"""
from aiogram import Router, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

import texts
import keyboards
from utils import get_or_create_user, get_user_rooms, get_participant
from database import async_session_maker

router = Router()


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    """Обработка команды /start"""
    # Очищаем состояние FSM
    await state.clear()
    
    # Создаем/обновляем пользователя в БД
    async with async_session_maker() as session:
        await get_or_create_user(
            session,
            tg_id=message.from_user.id,
            username=message.from_user.username,
            first_name=message.from_user.first_name,
            last_name=message.from_user.last_name
        )
    
    # Проверяем deep-link (приглашение в комнату)
    if message.text and len(message.text.split()) > 1:
        args = message.text.split()[1]
        
        # Формат: room_ABCD1234
        if args.startswith("room_"):
            room_code = args[5:]  # Убираем "room_"
            await handle_room_invite(message, room_code, state)
            return
    
    # Обычный старт - показываем главное меню
    await message.answer(
        texts.WELCOME_MESSAGE,
        reply_markup=keyboards.get_main_menu_keyboard(),
        parse_mode="HTML"
    )


async def handle_room_invite(message: Message, room_code: str, state: FSMContext):
    """Обработка приглашения в комнату через deep-link"""
    from utils import get_room_by_code, join_room, get_participant
    
    async with async_session_maker() as session:
        room = await get_room_by_code(session, room_code)
        
        if not room or room.status.value == "closed":
            await message.answer(
                texts.ROOM_NOT_FOUND.format(code=room_code),
                reply_markup=keyboards.get_main_menu_keyboard(),
                parse_mode="HTML"
            )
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
            await join_room(session, message.from_user.id, room.id)
            
            await message.answer(
                texts.JOINED_ROOM.format(title=room.title),
                reply_markup=keyboards.get_joined_room_keyboard(room.id),
                parse_mode="HTML"
            )


@router.callback_query(F.data == "main_menu")
async def callback_main_menu(callback: CallbackQuery, state: FSMContext):
    """Возврат в главное меню"""
    await state.clear()
    
    await callback.message.edit_text(
        texts.WELCOME_MESSAGE,
        reply_markup=keyboards.get_main_menu_keyboard(),
        parse_mode="HTML"
    )
    try:
        await callback.answer()
    except Exception:
        pass


@router.callback_query(F.data == "my_rooms")
async def callback_my_rooms(callback: CallbackQuery):
    """Показать список комнат пользователя"""
    async with async_session_maker() as session:
        rooms = await get_user_rooms(session, callback.from_user.id)
        
        if not rooms:
            await callback.message.edit_text(
                texts.MY_ROOMS_EMPTY,
                reply_markup=keyboards.get_main_menu_keyboard(),
                parse_mode="HTML"
            )
        else:
            # Формируем список комнат
            from utils import get_participant
            
            rooms_list = []
            for room in rooms:
                participant = await get_participant(session, callback.from_user.id, room.id)
                role = "Администратор" if (participant and participant.is_admin) else "Участник"
                status_text = texts.STATUS_TEXTS.get(room.status.value, room.status.value)
                
                rooms_list.append(
                    texts.ROOM_INFO_SHORT.format(
                        title=room.title,
                        status_text=status_text,
                        code=room.code,
                        role=role
                    )
                )
            
            # Создаем клавиатуру с кнопками комнат
            builder = InlineKeyboardBuilder()
            
            for i, room in enumerate(rooms, 1):
                builder.row(
                    InlineKeyboardButton(
                        text=f"{i}. {room.title}",
                        callback_data=f"room_menu:{room.id}"
                    )
                )
            
            builder.row(
                InlineKeyboardButton(text="🔙 Главное меню", callback_data="main_menu")
            )
            
            await callback.message.edit_text(
                texts.MY_ROOMS_LIST.format(rooms_list="\n\n".join(rooms_list)),
                reply_markup=builder.as_markup(),
                parse_mode="HTML"
            )
    
    try:
        await callback.answer()
    except Exception:
        pass  # Игнорируем ошибки старых callback query


@router.callback_query(F.data == "cancel")
async def callback_cancel_action(callback: CallbackQuery, state: FSMContext):
    """Отмена текущего действия"""
    from aiogram.types import ReplyKeyboardRemove
    
    # Получаем данные о комнате, если они есть
    state_data = await state.get_data()
    room_id = state_data.get("room_id")
    return_to_room = state_data.get("return_to_room")
    
    await state.clear()
    
    # Если нужно вернуться в меню комнаты
    if room_id and return_to_room:
        from utils import get_room_by_id, is_room_admin
        from models import RoomStatus
        import config
        
        async with async_session_maker() as session:
            room = await get_room_by_id(session, room_id)
            is_admin = await is_room_admin(session, callback.from_user.id, room_id)
            
            if room and is_admin:
                # Возвращаемся в меню администратора
                total_participants = len(room.participants)
                ready_participants = sum(1 for p in room.participants if p.is_ready)
                all_ready = ready_participants == total_participants and total_participants > 0
                min_participants_met = total_participants >= config.MIN_PARTICIPANTS
                
                additional_info = ""
                if room.status == RoomStatus.ROLLED:
                    additional_info = "\\n✅ <b>Розыгрыш завершён!</b>"
                elif room.status == RoomStatus.READY:
                    additional_info = "\\n✨ <b>Все готовы! Можно запускать розыгрыш.</b>"
                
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
            elif room:
                # Возвращаемся в меню участника
                participant = await get_participant(session, callback.from_user.id, room_id)
                message_text = "🏠 Вы вернулись в меню комнаты."
                keyboard = keyboards.get_room_menu_participant_keyboard(
                    room_id, 
                    room.status.value, 
                    participant.is_ready if participant else False
                )
            else:
                # Комната не найдена - в главное меню
                message_text = texts.ACTION_CANCELLED + "\\n\\n" + texts.WELCOME_MESSAGE
                keyboard = keyboards.get_main_menu_keyboard()
        
        # Удаляем клавиатуру ReplyKeyboard если она была
        await callback.message.answer(
            "⏹",
            reply_markup=ReplyKeyboardRemove()
        )
        
        # Показываем нужное меню
        await callback.message.answer(
            message_text,
            reply_markup=keyboard,
            parse_mode="HTML"
        )
        try:
            await callback.message.delete()
        except Exception:
            pass
    else:
        # Просто возвращаемся в главное меню
        await callback.message.answer(
            "⏹",
            reply_markup=ReplyKeyboardRemove()
        )
        await callback.message.answer(
            texts.ACTION_CANCELLED + "\\n\\n" + texts.WELCOME_MESSAGE,
            reply_markup=keyboards.get_main_menu_keyboard(),
            parse_mode="HTML"
        )
        try:
            await callback.message.delete()
        except Exception:
            pass
    
    try:
        await callback.answer()
    except Exception:
        pass


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    """Отмена текущего действия через команду /cancel"""
    current_state = await state.get_state()
    
    if current_state is None:
        await message.answer(
            "Нет активных действий для отмены.",
            reply_markup=keyboards.get_main_menu_keyboard()
        )
    else:
        await state.clear()
        await message.answer(
            texts.ACTION_CANCELLED + "\n\n" + texts.WELCOME_MESSAGE,
            reply_markup=keyboards.get_main_menu_keyboard(),
            parse_mode="HTML"
        )
