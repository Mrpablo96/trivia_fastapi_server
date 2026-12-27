from secrets import randbelow
import json
import time
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from database import get_db
import models
from OAuth2 import get_current_user
from room_events import add_announcement, publish_announcement, player_can_act, question_expired

router = APIRouter(prefix="/rooms", tags=["rooms"])

class RoomInput(BaseModel):
    name: str = Field(min_length=3, max_length=20)
    capacity: int = Field(ge=2, le=10)

class ScoreUpdate(BaseModel):
    username: str = Field(min_length=1, max_length=20)
    points: int = Field(ge=200, le=1000)

class TurnUpdate(BaseModel):
    username: str = Field(min_length=1, max_length=20)

class QuestionEvent(BaseModel):
    category: int = Field(ge=1, le=5)
    points: int
    copy: int = Field(ge=1, le=2)

class AnswerEvent(QuestionEvent):
    option: str

# Edit these names when you rename the categories on the board.
CATEGORY_NAMES = {1: "catagory1", 2: "catagory2", 3: "catagory3", 4: "catagory4", 5: "catagory5"}

def require_turn(db, code, user, event):
    if event.points not in (200, 400, 600, 800, 1000):
        raise HTTPException(status_code=422, detail="Invalid question points")
    room = db.query(models.room).filter_by(id=code).first()
    if not room: raise HTTPException(status_code=404, detail="Room not found")
    if not player_can_act(room, user.id) or not db.query(models.room_member).filter_by(room_id=code, user_id=user.id).first():
        raise HTTPException(status_code=403, detail="Only the player with the turn can choose")
    return room

@router.post("/{code}/events/question")
async def announce_question(code: str, request: QuestionEvent, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    room = require_turn(db, code, current_user, request)
    question = f"{request.category}_{request.points}{'_2' if request.copy == 2 else ''}.html"
    result = json.loads(room.question_results or "{}").get(question)
    attempts = json.loads(room.wrong_attempts or "{}").get(question, [])
    if result in ("correct", "wrong") or current_user.id in attempts:
        raise HTTPException(status_code=409, detail="تمت الإجابة على هذا السؤال مسبقاً")
    if room.current_question and room.current_question != question:
        raise HTTPException(status_code=409, detail="A question is already active")
    if result == "retry" and not room.current_question:
        counts = json.loads(room.steal_counts or "{}")
        key = str(current_user.id)
        if counts.get(key, 0) >= 2:
            raise HTTPException(status_code=409, detail="انتهت محاولات سرقة الإجابة")
        counts[key] = counts.get(key, 0) + 1
        room.steal_counts = json.dumps(counts)
    if not room.current_question:
        room.question_deadline = time.time() + 60
    room.current_question = question
    item = add_announcement(db, code, current_user.id, f'الاعب "{current_user.username}" اختار السؤال {request.points} في فئة "{CATEGORY_NAMES[request.category]}"')
    db.commit()
    await publish_announcement(db, item, room.admin_id)
    return {"ok": True}

@router.post("/{code}/events/answer")
async def announce_answer(code: str, request: AnswerEvent, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    room = require_turn(db, code, current_user, request)
    expected = f"{request.category}_{request.points}{'_2' if request.copy == 2 else ''}.html"
    if room.current_question != expected:
        raise HTTPException(status_code=409, detail="This question is no longer active")
    if request.option not in ("A", "B", "C", "D"):
        raise HTTPException(status_code=422, detail="Invalid answer option")
    if room.selected_option is not None:
        raise HTTPException(status_code=409, detail="تم تأكيد الإجابة مسبقاً")
    room.selected_option = request.option
    item = add_announcement(db, code, current_user.id, f'الاعب "{current_user.username}" اختار الخيار "{request.option}" في السؤال {request.points} في الفئة "{CATEGORY_NAMES[request.category]}"')
    db.commit()
    await publish_announcement(db, item, room.admin_id)
    return {"ok": True}

def mark_question(room, result):
    if not room.current_question:
        return
    results = json.loads(room.question_results or "{}")
    results[room.current_question] = result
    room.question_results = json.dumps(results)

def mark_wrong_attempt(room, user_id):
    if not room.current_question:
        return
    attempts = json.loads(room.wrong_attempts or "{}")
    players = attempts.setdefault(room.current_question, [])
    if user_id not in players:
        players.append(user_id)
    room.wrong_attempts = json.dumps(attempts)
    mark_question(room, "wrong" if len(players) >= 2 else "retry")

def room_data(db, room, user):
    members = (db.query(models.user, models.room_member.points)
               .join(models.room_member, models.user.id == models.room_member.user_id)
               .filter(models.room_member.room_id == room.id).all())
    results = json.loads(room.question_results or "{}")
    is_steal = bool(room.current_question and results.get(room.current_question) == "retry")
    question_points = int(room.current_question.split("_")[1].split(".")[0]) if room.current_question else None
    attempts = json.loads(room.wrong_attempts or "{}")
    remaining = max(0, 2 - json.loads(room.steal_counts or "{}").get(str(user.id), 0))
    return {"id": room.id, "name": room.name, "capacity": room.capacity,
            "current_question": room.current_question,
            "current_question_is_steal": is_steal,
            "current_question_value": question_points // 2 if is_steal else question_points,
            "discounted_questions": list(attempts),
            "steals_remaining": remaining,
            "question_deadline": room.question_deadline,
            "server_time": time.time(),
            "turn_expired": question_expired(room),
            "answer_confirmed": room.selected_option is not None,
            "question_results": json.loads(room.question_results or "{}"),
            "blocked_questions": [question for question, players in attempts.items()
                                  if user.id in players],
            "selected_option": room.selected_option if room.active_player_id == user.id else None,
            "players": [m.username for m, _ in members],
            "scores": {m.username: points for m, points in members},
            "admin_username": db.query(models.user.username).filter_by(id=room.admin_id).scalar(),
            "active_username": db.query(models.user.username).filter_by(id=room.active_player_id).scalar() if room.active_player_id else None,
            "is_turn": player_can_act(room, user.id),
            "is_admin": room.admin_id == user.id}

@router.post("/{code}/turn")
async def give_turn(code: str, request: TurnUpdate, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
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
    if room.current_question and room.active_player_id != target.id and (question_expired(room) or room.selected_option is not None):
        raise HTTPException(status_code=409, detail="احكم على السؤال الحالي أولاً")
    if room.active_player_id != target.id:
        room.current_question = None
        room.question_deadline = None
        room.selected_option = None
    room.active_player_id = target.id
    item = add_announcement(db, code, current_user.id, f'تم اعطاء الدور للاعب "{target.username}"')
    db.commit()
    await publish_announcement(db, item, room.admin_id)
    return {"active_username": target.username}

@router.post("/{code}/question/close")
async def close_question(code: str, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    room = db.query(models.room).filter_by(id=code).first()
    if not room: raise HTTPException(status_code=404, detail="Room not found")
    if room.admin_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the room admin can close the question")
    room.current_question = None
    room.question_deadline = None
    room.selected_option = None
    db.commit()
    return {"ok": True}

@router.post("/{code}/turn/end")
async def end_wrong_turn(code: str, request: TurnUpdate, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    room = db.query(models.room).filter_by(id=code).first()
    if not room: raise HTTPException(status_code=404, detail="Room not found")
    if room.admin_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the room admin can end the turn")
    target = db.query(models.user).filter_by(username=request.username).first()
    if not target or room.active_player_id != target.id:
        raise HTTPException(status_code=409, detail="This player does not have the turn")
    mark_wrong_attempt(room, target.id)
    room.active_player_id = None
    room.current_question = None
    room.question_deadline = None
    room.selected_option = None
    item = add_announcement(db, code, current_user.id, f'اجابة خاطئة ! انتهى دور الاعب: "{target.username}"')
    db.commit()
    await publish_announcement(db, item, room.admin_id)
    return {"ok": True}

@router.post("/{code}/scores/increase")
async def update_score(code: str, request: ScoreUpdate, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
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
    awarded_points = request.points
    if room.active_player_id == target.id and room.current_question:
        if json.loads(room.question_results or "{}").get(room.current_question) == "retry":
            awarded_points = int(room.current_question.split("_")[1].split(".")[0]) // 2
    member.points += awarded_points
    if room.active_player_id == target.id and room.current_question:
        mark_question(room, "correct")
        room.current_question = None
        room.question_deadline = None
        room.selected_option = None
        room.active_player_id = None
    item = add_announcement(db, code, current_user.id, f'قام الادمن بزيادة {awarded_points} نقطة للاعب "{target.username}"')
    db.commit()
    await publish_announcement(db, item, room.admin_id)
    return {"username": target.username, "points": member.points, "added": awarded_points}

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
        room.current_question = None
        room.question_deadline = None
        room.selected_option = None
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
async def kick_member(code: str, username: str, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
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
        room.current_question = None
        room.question_deadline = None
        room.selected_option = None
    db.delete(membership)
    item = add_announcement(db, code, current_user.id, f'قام الادمن بطرد اللاعب "{target.username}" من الروم')
    db.commit()
    await publish_announcement(db, item, room.admin_id)
    return {"message": f"{username} was removed from the room"}

@router.delete("/{code}", status_code=status.HTTP_204_NO_CONTENT)
def delete_room(code: str, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    room = db.query(models.room).filter_by(id=code).first()
    if not room: raise HTTPException(status_code=404, detail="Room not found")
    if room.admin_id != current_user.id: raise HTTPException(status_code=403, detail="Only the room admin can delete it")
    db.query(models.room_member).filter_by(room_id=code).delete()
    db.query(models.chat_message).filter_by(room_id=code).delete()
    db.delete(room); db.commit()
