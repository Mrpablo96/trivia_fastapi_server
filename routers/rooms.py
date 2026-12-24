from secrets import randbelow
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from database import get_db
import models
from OAuth2 import get_current_user

router = APIRouter(prefix="/rooms", tags=["rooms"])

class RoomInput(BaseModel):
    name: str = Field(min_length=3, max_length=20)
    capacity: int = Field(ge=2, le=10)

class ScoreUpdate(BaseModel):
    username: str = Field(min_length=1, max_length=20)
    points: int = Field(ge=200, le=1000)

class TurnUpdate(BaseModel):
    username: str = Field(min_length=1, max_length=20)

def room_data(db, room, user):
    members = (db.query(models.user, models.room_member.points)
               .join(models.room_member, models.user.id == models.room_member.user_id)
               .filter(models.room_member.room_id == room.id).all())
    return {"id": room.id, "name": room.name, "capacity": room.capacity,
            "players": [m.username for m, _ in members],
            "scores": {m.username: points for m, points in members},
            "admin_username": db.query(models.user.username).filter_by(id=room.admin_id).scalar(),
            "active_username": db.query(models.user.username).filter_by(id=room.active_player_id).scalar() if room.active_player_id else None,
            "is_turn": room.active_player_id == user.id,
            "is_admin": room.admin_id == user.id}

@router.post("/{code}/turn")
def give_turn(code: str, request: TurnUpdate, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    room = db.query(models.room).filter_by(id=code).first()
    if not room: raise HTTPException(status_code=404, detail="Room not found")
    if room.admin_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the room admin can give the turn")
    target = db.query(models.user).filter_by(username=request.username).first()
    if not target: raise HTTPException(status_code=404, detail="Player not found")
    if target.id == room.admin_id:
        raise HTTPException(status_code=400, detail="The admin is the referee and cannot take a player turn")
    if not db.query(models.room_member).filter_by(room_id=code, user_id=target.id).first():
        raise HTTPException(status_code=404, detail="Player is not in this room")
    room.active_player_id = target.id
    db.commit()
    return {"active_username": target.username}

@router.post("/{code}/scores/increase")
def update_score(code: str, request: ScoreUpdate, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    if request.points not in (200, 400, 600, 800, 1000):
        raise HTTPException(status_code=422, detail="Points must be 200, 400, 600, 800, or 1000")
    room = db.query(models.room).filter_by(id=code).first()
    if not room: raise HTTPException(status_code=404, detail="Room not found")
    if room.admin_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the room admin can update scores")
    target = db.query(models.user).filter_by(username=request.username).first()
    if not target: raise HTTPException(status_code=404, detail="Player not found")
    member = db.query(models.room_member).filter_by(room_id=code, user_id=target.id).first()
    if not member: raise HTTPException(status_code=404, detail="Player is not in this room")
    member.points += request.points
    db.commit()
    return {"username": target.username, "points": member.points, "added": request.points}

@router.post("", status_code=status.HTTP_201_CREATED)
def create_room(request: RoomInput, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    code = str(100000 + randbelow(900000))
    while db.query(models.room).filter_by(id=code).first(): code = str(100000 + randbelow(900000))
    room = models.room(id=code, name=request.name, capacity=request.capacity, admin_id=current_user.id)
    db.add(room); db.flush()
    db.add(models.room_member(room_id=code, user_id=current_user.id)); db.commit(); db.refresh(room)
    return room_data(db, room, current_user)

@router.post("/{code}/join")
def join_room(code: str, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    room = db.query(models.room).filter_by(id=code).first()
    if not room: raise HTTPException(status_code=404, detail="Room not found")
    exists = db.query(models.room_member).filter_by(room_id=code, user_id=current_user.id).first()
    members = db.query(models.room_member).filter_by(room_id=code).count()
    if not exists:
        if members >= room.capacity: raise HTTPException(status_code=409, detail="Room is full")
        db.add(models.room_member(room_id=code, user_id=current_user.id)); db.commit()
    return room_data(db, room, current_user)

@router.get("/{code}")
def get_room(code: str, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    room = db.query(models.room).filter_by(id=code).first()
    if not room: raise HTTPException(status_code=404, detail="Room not found")
    if not db.query(models.room_member).filter_by(room_id=code, user_id=current_user.id).first():
        raise HTTPException(status_code=403, detail="Join this room first")
    return room_data(db, room, current_user)

@router.post("/{code}/leave")
def leave_room(code: str, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    room = db.query(models.room).filter_by(id=code).first()
    if not room:
        raise HTTPException(status_code=404, detail="Room not found")
    if room.admin_id == current_user.id:
        raise HTTPException(status_code=409, detail="The room admin must end the room")
    membership = db.query(models.room_member).filter_by(room_id=code, user_id=current_user.id).first()
    if not membership:
        raise HTTPException(status_code=403, detail="You are not a member of this room")
    if room.active_player_id == current_user.id:
        room.active_player_id = None
    db.delete(membership)
    remaining = (db.query(models.room_member)
                 .filter(models.room_member.room_id == code, models.room_member.user_id != current_user.id)
                 .order_by(models.room_member.id).all())
    if not remaining:
        db.query(models.chat_message).filter_by(room_id=code).delete()
        db.delete(room)
        db.commit()
        return {"message": "You left the room. The empty room was closed."}
    db.commit()
    return {"message": "You left the room."}

@router.delete("/{code}/members/{username}", status_code=status.HTTP_200_OK)
def kick_member(code: str, username: str, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    room = db.query(models.room).filter_by(id=code).first()
    if not room:
        raise HTTPException(status_code=404, detail="Room not found")
    if room.admin_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the room admin can kick players")
    target = db.query(models.user).filter_by(username=username).first()
    if not target:
        raise HTTPException(status_code=404, detail="Player not found")
    if target.id == current_user.id:
        raise HTTPException(status_code=400, detail="The room admin cannot kick themselves")
    membership = db.query(models.room_member).filter_by(room_id=code, user_id=target.id).first()
    if not membership:
        raise HTTPException(status_code=404, detail="Player is not in this room")
    if room.active_player_id == target.id:
        room.active_player_id = None
    db.delete(membership)
    db.commit()
    return {"message": f"{username} was removed from the room"}

@router.delete("/{code}", status_code=status.HTTP_204_NO_CONTENT)
def delete_room(code: str, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    room = db.query(models.room).filter_by(id=code).first()
    if not room: raise HTTPException(status_code=404, detail="Room not found")
    if room.admin_id != current_user.id: raise HTTPException(status_code=403, detail="Only the room admin can delete it")
    db.query(models.room_member).filter_by(room_id=code).delete()
    db.query(models.chat_message).filter_by(room_id=code).delete()
    db.delete(room); db.commit()
