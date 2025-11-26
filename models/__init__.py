"""
Модели базы данных для бота "Тайный Санта"
"""
from datetime import datetime
from typing import Optional, List
from sqlalchemy import String, Integer, BigInteger, Boolean, Text, ForeignKey, DateTime, Enum as SQLEnum, CheckConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
import enum


class Base(DeclarativeBase):
    """Базовый класс для всех моделей"""
    pass


class RoomStatus(enum.Enum):
    """Статусы комнаты"""
    DRAFT = "draft"  # Только создана
    COLLECTING = "collecting"  # Собираются участники
    READY = "ready"  # Все готовы к розыгрышу
    ROLLED = "rolled"  # Розыгрыш проведен
    CLOSED = "closed"  # Комната закрыта


class User(Base):
    """Модель пользователя Telegram"""
    __tablename__ = "users"

    tg_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, index=True)
    username: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    first_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    last_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # Связи
    owned_rooms: Mapped[List["Room"]] = relationship("Room", back_populates="owner", foreign_keys="Room.owner_id")
    participations: Mapped[List["Participant"]] = relationship("Participant", back_populates="user")
    santa_assignments: Mapped[List["Assignment"]] = relationship("Assignment", back_populates="santa", foreign_keys="Assignment.santa_user_id")
    recipient_assignments: Mapped[List["Assignment"]] = relationship("Assignment", back_populates="recipient", foreign_keys="Assignment.recipient_user_id")

    def __repr__(self):
        return f"<User {self.tg_id} (@{self.username})>"


class Room(Base):
    """Модель комнаты для игры"""
    __tablename__ = "rooms"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, index=True, nullable=False)  # Короткий код для приглашений
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    owner_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.tg_id"), nullable=False)
    
    # Правила и бюджет
    rules_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    budget_min: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    budget_max: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    deadline: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)  # Дата вручения подарков
    
    # Статус
    status: Mapped[RoomStatus] = mapped_column(SQLEnum(RoomStatus), default=RoomStatus.DRAFT, nullable=False)
    
    # Даты
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    rolled_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    
    # Связи
    owner: Mapped["User"] = relationship("User", back_populates="owned_rooms", foreign_keys=[owner_id])
    participants: Mapped[List["Participant"]] = relationship("Participant", back_populates="room", cascade="all, delete-orphan")
    assignments: Mapped[List["Assignment"]] = relationship("Assignment", back_populates="room", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Room {self.code}: {self.title} ({self.status.value})>"


class Participant(Base):
    """Модель участника комнаты"""
    __tablename__ = "participants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.tg_id"), nullable=False)
    room_id: Mapped[int] = mapped_column(Integer, ForeignKey("rooms.id"), nullable=False)
    
    # Данные участника
    contact: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)  # Контакт (телефон, почта, соцсеть)
    wish_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # Пожелания к подарку
    photo_file_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)  # File ID фотографии в Telegram
    
    # Статусы
    is_ready: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)  # Закончил заполнение профиля
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)  # Является ли администратором
    
    # Дополнительно
    gift_ready: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)  # Отметил, что подарок подготовлен
    joined_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    
    # Связи
    user: Mapped["User"] = relationship("User", back_populates="participations")
    room: Mapped["Room"] = relationship("Room", back_populates="participants")

    def __repr__(self):
        return f"<Participant user_id={self.user_id} room={self.room_id} ready={self.is_ready}>"

    # Уникальность: один пользователь может быть участником комнаты только один раз
    __table_args__ = (
        CheckConstraint('user_id > 0', name='check_user_id_positive'),
        CheckConstraint('room_id > 0', name='check_room_id_positive'),
    )


class Assignment(Base):
    """Модель назначения (кто кому дарит)"""
    __tablename__ = "assignments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    room_id: Mapped[int] = mapped_column(Integer, ForeignKey("rooms.id"), nullable=False)
    santa_user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.tg_id"), nullable=False)  # Кто дарит
    recipient_user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.tg_id"), nullable=False)  # Кому дарит
    
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    notified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)  # Уведомлен ли Санта
    
    # Связи
    room: Mapped["Room"] = relationship("Room", back_populates="assignments")
    santa: Mapped["User"] = relationship("User", back_populates="santa_assignments", foreign_keys=[santa_user_id])
    recipient: Mapped["User"] = relationship("User", back_populates="recipient_assignments", foreign_keys=[recipient_user_id])

    def __repr__(self):
        return f"<Assignment room={self.room_id}: Santa {self.santa_user_id} → Recipient {self.recipient_user_id}>"

    # Ограничение: Санта не может быть получателем самого себя
    __table_args__ = (
        CheckConstraint('santa_user_id != recipient_user_id', name='check_no_self_assignment'),
    )
