"""
Inline-клавиатуры для бота
"""
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder


# === ГЛАВНОЕ МЕНЮ ===
def get_main_menu_keyboard() -> InlineKeyboardMarkup:
    """Главное меню (стартовое)"""
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="🎄 Создать комнату", callback_data="create_room")
    )
    builder.row(
        InlineKeyboardButton(text="🚪 Присоединиться к комнате", callback_data="join_room")
    )
    builder.row(
        InlineKeyboardButton(text="🏠 Мои комнаты", callback_data="my_rooms")
    )
    return builder.as_markup()


# === ПОСЛЕ СОЗДАНИЯ КОМНАТЫ (АДМИН) ===
def get_room_created_keyboard(room_id: int) -> InlineKeyboardMarkup:
    """Клавиатура после создания комнаты"""
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="⚙️ Настроить правила комнаты", callback_data=f"room_rules:{room_id}")
    )
    builder.row(
        InlineKeyboardButton(text="🔗 Получить ссылку-приглашение", callback_data=f"room_invite:{room_id}")
    )
    builder.row(
        InlineKeyboardButton(text="📋 Перейти к комнате", callback_data=f"room_menu:{room_id}")
    )
    return builder.as_markup()


# === МЕНЮ КОМНАТЫ (АДМИНИСТРАТОР) ===
def get_room_menu_admin_keyboard(room_id: int, status: str, all_ready: bool, min_participants_met: bool) -> InlineKeyboardMarkup:
    """Меню комнаты для администратора"""
    builder = InlineKeyboardBuilder()
    
    # Кнопка заполнения профиля (всегда доступна до розыгрыша)
    if status in ["draft", "collecting", "ready"]:
        builder.row(
            InlineKeyboardButton(text="✏️ Заполнить профиль", callback_data=f"participant_fill:{room_id}")
        )
    
    builder.row(
        InlineKeyboardButton(text="📋 Правила комнаты", callback_data=f"room_rules:{room_id}")
    )
    builder.row(
        InlineKeyboardButton(text="👥 Список участников", callback_data=f"room_participants:{room_id}")
    )
    builder.row(
        InlineKeyboardButton(text="🔗 Ссылка/код приглашения", callback_data=f"room_invite:{room_id}")
    )
    
    # Кнопка запуска розыгрыша (активна только если все готовы)
    if status in ["collecting", "ready"] and all_ready and min_participants_met:
        builder.row(
            InlineKeyboardButton(text="🎲 Запустить розыгрыш", callback_data=f"room_roll:{room_id}")
        )
    
    # Просмотр результатов (если розыгрыш проведен)
    if status == "rolled":
        builder.row(
            InlineKeyboardButton(text="🎅 Кому я дарю подарок?", callback_data=f"show_recipient:{room_id}")
        )
        builder.row(
            InlineKeyboardButton(text="📊 Просмотр распределения", callback_data=f"room_assignments:{room_id}")
        )
        builder.row(
            InlineKeyboardButton(text="👤 Мой профиль", callback_data=f"my_profile:{room_id}")
        )
    
    # Закрытие для новых участников (только в draft)
    if status == "draft":
        builder.row(
            InlineKeyboardButton(text="🔒 Закрыть для новых участников", callback_data=f"room_close_for_new:{room_id}")
        )
    
    # Завершение игры (только после розыгрыша)
    if status == "rolled":
        builder.row(
            InlineKeyboardButton(text="🏁 Завершить игру", callback_data=f"room_close_confirm:{room_id}")
        )
    
    builder.row(
        InlineKeyboardButton(text="🔙 Назад", callback_data="my_rooms")
    )
    
    return builder.as_markup()


# === МЕНЮ КОМНАТЫ (УЧАСТНИК) ===
def get_room_menu_participant_keyboard(room_id: int, status: str, is_ready: bool) -> InlineKeyboardMarkup:
    """Меню комнаты для обычного участника"""
    builder = InlineKeyboardBuilder()
    
    # Если еще не заполнил профиль или хочет изменить
    if status in ["collecting", "ready"] and not is_ready:
        builder.row(
            InlineKeyboardButton(text="✏️ Заполнить профиль", callback_data=f"participant_fill:{room_id}")
        )
    elif status in ["collecting", "ready"] and is_ready:
        builder.row(
            InlineKeyboardButton(text="✏️ Изменить профиль", callback_data=f"participant_fill:{room_id}")
        )
    
    # Если розыгрыш проведен - показать получателя
    if status == "rolled":
        builder.row(
            InlineKeyboardButton(text="🎅 Кому я дарю подарок?", callback_data=f"show_recipient:{room_id}")
        )
        builder.row(
            InlineKeyboardButton(text="✅ Отметить, что подарок готов", callback_data=f"gift_ready:{room_id}")
        )
    
    # Просмотр своего профиля
    builder.row(
        InlineKeyboardButton(text="👤 Мой профиль", callback_data=f"my_profile:{room_id}")
    )
    
    # Выйти из комнаты (только до розыгрыша)
    if status in ["collecting", "ready"]:
        builder.row(
            InlineKeyboardButton(text="🚪 Выйти из комнаты", callback_data=f"leave_room_confirm:{room_id}")
        )
    
    builder.row(
        InlineKeyboardButton(text="🔙 Назад", callback_data="my_rooms")
    )
    
    return builder.as_markup()


# === НАСТРОЙКА ПРАВИЛ КОМНАТЫ ===
def get_room_rules_keyboard(room_id: int) -> InlineKeyboardMarkup:
    """Клавиатура настройки правил комнаты"""
    builder = InlineKeyboardBuilder()
    
    builder.row(
        InlineKeyboardButton(text="✏️ Изменить текст правил", callback_data=f"room_rules_edit_text:{room_id}")
    )
    builder.row(
        InlineKeyboardButton(text="💰 Установить бюджет", callback_data=f"room_budget_menu:{room_id}")
    )
    builder.row(
        InlineKeyboardButton(text="📅 Установить дату вручения подарков", callback_data=f"room_set_deadline:{room_id}")
    )
    builder.row(
        InlineKeyboardButton(text="🔙 Назад к комнате", callback_data=f"room_menu:{room_id}")
    )
    
    return builder.as_markup()


# === УСТАНОВКА БЮДЖЕТА ===
def get_budget_menu_keyboard(room_id: int) -> InlineKeyboardMarkup:
    """Меню выбора бюджета"""
    builder = InlineKeyboardBuilder()
    
    builder.row(
        InlineKeyboardButton(text="До 500 ₽", callback_data=f"set_budget:{room_id}:0:500")
    )
    builder.row(
        InlineKeyboardButton(text="До 1000 ₽", callback_data=f"set_budget:{room_id}:0:1000")
    )
    builder.row(
        InlineKeyboardButton(text="До 2000 ₽", callback_data=f"set_budget:{room_id}:0:2000")
    )
    builder.row(
        InlineKeyboardButton(text="✏️ Свой бюджет", callback_data=f"set_custom_budget:{room_id}")
    )
    builder.row(
        InlineKeyboardButton(text="🔙 Назад", callback_data=f"room_rules:{room_id}")
    )
    
    return builder.as_markup()


# === ПОСЛЕ ПРИСОЕДИНЕНИЯ К КОМНАТЕ ===
def get_joined_room_keyboard(room_id: int) -> InlineKeyboardMarkup:
    """Клавиатура после присоединения к комнате"""
    builder = InlineKeyboardBuilder()
    
    builder.row(
        InlineKeyboardButton(text="✏️ Заполнить профиль", callback_data=f"participant_fill:{room_id}")
    )
    builder.row(
        InlineKeyboardButton(text="🚪 Выйти из комнаты", callback_data=f"leave_room_confirm:{room_id}")
    )
    
    return builder.as_markup()


# === ЗАПОЛНЕНИЕ ПРОФИЛЯ УЧАСТНИКА ===
def get_profile_fill_continue_keyboard(room_id: int) -> InlineKeyboardMarkup:
    """Кнопка продолжения после ввода контакта"""
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="➡️ Продолжить", callback_data=f"participant_wish:{room_id}")
    )
    return builder.as_markup()


def get_photo_step_keyboard(room_id: int) -> InlineKeyboardMarkup:
    """Клавиатура этапа добавления фото"""
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="📸 Добавить фото", callback_data=f"participant_photo:{room_id}")
    )
    builder.row(
        InlineKeyboardButton(text="⏭️ Пропустить фото", callback_data=f"participant_skip_photo:{room_id}")
    )
    return builder.as_markup()


def get_profile_preview_keyboard(room_id: int) -> InlineKeyboardMarkup:
    """Клавиатура предпросмотра профиля"""
    builder = InlineKeyboardBuilder()
    
    builder.row(
        InlineKeyboardButton(text="✅ Всё верно", callback_data=f"participant_finish:{room_id}")
    )
    builder.row(
        InlineKeyboardButton(text="📞 Изменить контакт", callback_data=f"participant_edit_contact:{room_id}"),
    )
    builder.row(
        InlineKeyboardButton(text="🎁 Изменить пожелания", callback_data=f"participant_edit_wish:{room_id}")
    )
    builder.row(
        InlineKeyboardButton(text="📸 Изменить/добавить фото", callback_data=f"participant_edit_photo:{room_id}")
    )
    
    return builder.as_markup()


# === ПОДТВЕРЖДЕНИЕ РОЗЫГРЫША ===
def get_roll_confirmation_keyboard(room_id: int) -> InlineKeyboardMarkup:
    """Подтверждение запуска розыгрыша"""
    builder = InlineKeyboardBuilder()
    
    builder.row(
        InlineKeyboardButton(text="✅ Да, запустить", callback_data=f"room_roll_confirm:{room_id}")
    )
    builder.row(
        InlineKeyboardButton(text="❌ Отмена", callback_data=f"room_menu:{room_id}")
    )
    
    return builder.as_markup()


# === ПОДТВЕРЖДЕНИЕ ВЫХОДА ИЗ КОМНАТЫ ===
def get_leave_room_confirmation_keyboard(room_id: int) -> InlineKeyboardMarkup:
    """Подтверждение выхода из комнаты"""
    builder = InlineKeyboardBuilder()
    
    builder.row(
        InlineKeyboardButton(text="✅ Да, выйти", callback_data=f"leave_room:{room_id}")
    )
    builder.row(
        InlineKeyboardButton(text="❌ Отмена", callback_data=f"room_menu:{room_id}")
    )
    
    return builder.as_markup()


# === ПОДТВЕРЖДЕНИЕ ЗАКРЫТИЯ КОМНАТЫ ===
def get_close_room_confirmation_keyboard(room_id: int) -> InlineKeyboardMarkup:
    """Подтверждение закрытия комнаты"""
    builder = InlineKeyboardBuilder()
    
    builder.row(
        InlineKeyboardButton(text="✅ Да, закрыть", callback_data=f"room_close:{room_id}")
    )
    builder.row(
        InlineKeyboardButton(text="❌ Отмена", callback_data=f"room_menu:{room_id}")
    )
    
    return builder.as_markup()


# === ПРОСМОТР ПОЛУЧАТЕЛЯ (ДЛЯ САНТЫ) ===
def get_show_recipient_keyboard(room_id: int) -> InlineKeyboardMarkup:
    """Кнопка для повторного просмотра получателя"""
    builder = InlineKeyboardBuilder()
    
    builder.row(
        InlineKeyboardButton(text="🔄 Показать ещё раз", callback_data=f"show_recipient:{room_id}")
    )
    builder.row(
        InlineKeyboardButton(text="🔙 Вернуться к комнате", callback_data=f"room_menu:{room_id}")
    )
    
    return builder.as_markup()


# === НАЗАД К ГЛАВНОМУ МЕНЮ ===
def get_back_to_main_keyboard() -> InlineKeyboardMarkup:
    """Кнопка возврата в главное меню"""
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="🔙 Главное меню", callback_data="main_menu")
    )
    return builder.as_markup()


# === КНОПКИ ОТМЕНЫ ===
def get_cancel_keyboard() -> InlineKeyboardMarkup:
    """Кнопка отмены текущего действия"""
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="❌ Отменить", callback_data="cancel_action")
    )
    return builder.as_markup()


def get_cancel_to_room_keyboard(room_id: int) -> InlineKeyboardMarkup:
    """Кнопка отмены с возвратом к комнате"""
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="❌ Отменить", callback_data=f"room_menu:{room_id}")
    )
    return builder.as_markup()


def get_share_contact_keyboard() -> ReplyKeyboardMarkup:
    """Клавиатура с кнопкой поделиться контактом Telegram"""
    builder = ReplyKeyboardBuilder()
    builder.row(
        KeyboardButton(text="📱 Поделиться контактом Telegram", request_contact=True)
    )
    builder.row(
        KeyboardButton(text="✏️ Ввести контакт вручную")
    )
    return builder.as_markup(resize_keyboard=True, one_time_keyboard=True)
