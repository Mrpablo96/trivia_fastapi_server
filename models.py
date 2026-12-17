from database import base
from sqlalchemy import Column, Integer, String, ForeignKey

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

class room_member(base):
    __tablename__ = 'room_member'
    id = Column(Integer, primary_key=True, autoincrement=True)
    room_id = Column(String, ForeignKey('room.id', ondelete='CASCADE'), nullable=False)
    user_id = Column(Integer, ForeignKey('user.id'), nullable=False)
