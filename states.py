"""
Состояния FSM (Finite State Machine) для бота
"""
from aiogram.fsm.state import State, StatesGroup


class CreateRoomStates(StatesGroup):
    """Состояния создания комнаты"""
    waiting_for_title = State()  # Ожидание названия комнаты
    waiting_for_rules = State()  # Ожидание текста правил


class JoinRoomStates(StatesGroup):
    """Состояния присоединения к комнате"""
    waiting_for_code = State()  # Ожидание кода комнаты


class ParticipantProfileStates(StatesGroup):
    """Состояния заполнения профиля участника"""
    waiting_for_contact = State()  # Ожидание контактной информации
    waiting_for_wish = State()  # Ожидание пожеланий к подарку
    waiting_for_photo = State()  # Ожидание фотографии
    
    # Редактирование профиля
    editing_contact = State()
    editing_wish = State()
    editing_photo = State()


class RoomSettingsStates(StatesGroup):
    """Состояния настройки комнаты (для админа)"""
    editing_rules_text = State()  # Редактирование текста правил
    editing_budget_min = State()  # Редактирование минимального бюджета
    editing_budget_max = State()  # Редактирование максимального бюджета
    editing_custom_budget = State()  # Ввод кастомного бюджета
    editing_deadline = State()  # Установка даты вручения подарков
