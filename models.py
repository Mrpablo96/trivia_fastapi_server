from database import base
from sqlalchemy import Column, Integer, String, ForeignKey, DateTime, Text, Boolean, Float
from datetime import datetime, timezone

class user(base):
    __tablename__ = 'user'
    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String, nullable=False, unique=True, index=True)
    password = Column(String, nullable=False)

class room(base):
    __tablename__ = 'room'
    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    capacity = Column(Integer, nullable=False)
    admin_id = Column(Integer, ForeignKey('user.id'), nullable=False)
    active_player_id = Column(Integer, ForeignKey('user.id'), nullable=True)
    current_question = Column(String, nullable=True)
    question_deadline = Column(Float, nullable=True)
    selected_option = Column(String, nullable=True)
    question_results = Column(Text, nullable=True)
    wrong_attempts = Column(Text, nullable=True)
    steal_counts = Column(Text, nullable=True)

class room_member(base):
    __tablename__ = 'room_member'
    id = Column(Integer, primary_key=True, autoincrement=True)
    room_id = Column(String, ForeignKey('room.id', ondelete='CASCADE'), nullable=False)
    user_id = Column(Integer, ForeignKey('user.id'), nullable=False)
    points = Column(Integer, nullable=False, default=0)

class chat_message(base):
    __tablename__ = 'chat_message'
    id = Column(Integer, primary_key=True, autoincrement=True)
    room_id = Column(String, ForeignKey('room.id', ondelete='CASCADE'), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey('user.id'), nullable=False)
    username = Column(String, nullable=False)
    content = Column(Text, nullable=False)
    is_system = Column(Boolean, nullable=False, default=False, server_default="0")
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
