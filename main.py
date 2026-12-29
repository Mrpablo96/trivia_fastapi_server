from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from database import engine, base, migrate_schema
from routers import users, login, rooms
from jose import jwt, JWTError
from datetime import datetime, timezone
import schema
import models
import uvicorn
from room_events import chat, message_data, chat_image_content, IMAGE_PREFIX, player_can_act

@asynccontextmanager
async def lifespan(app: FastAPI):
    migrate_schema()
    base.metadata.create_all(bind=engine)
    yield


app = FastAPI(lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"], allow_credentials=False)

app.include_router(users.router)
app.include_router(login.router)
app.include_router(rooms.router)

@app.websocket("/rooms/{room_id}/chat")
async def room_chat(websocket: WebSocket, room_id: str, token: str):
    from database import session_local
    db = session_local()
    connected = False
    try:
        try:
            payload = jwt.decode(token, __import__('auth_token').SECRET_KEY, algorithms=[__import__('auth_token').ALGORITHM])
            username = payload.get("sub") if payload.get("type", "access") == "access" else None
        except JWTError:
            username = None
        user = None
        if username:
            user = (db.query(models.user).filter_by(id=payload["uid"]).first() if "uid" in payload
                    else db.query(models.user).filter_by(username=username).first())
        room = db.query(models.room).filter_by(id=room_id).first()
        membership = db.query(models.room_member).filter_by(room_id=room_id, user_id=user.id).first() if user and room else None
        if not membership:
            await websocket.close(code=4403, reason="Room membership required")
            return
        if room.end_message:
            await websocket.accept()
            await websocket.send_json({"type": "game_ended", "message": room.end_message})
            await websocket.close(code=4410)
            return
        online = await chat.connect(room_id, user.username, websocket)
        connected = True
        await chat.broadcast(room_id, {"type":"presence_snapshot", "online":online})
        history = (db.query(models.chat_message).filter_by(room_id=room_id)
                   .order_by(models.chat_message.id.desc()).limit(100).all())
        await websocket.send_json({"type": "history", "messages": [message_data(item, room.admin_id) for item in reversed(history)]})
        while True:
            data = await websocket.receive_json()
            room = db.query(models.room).filter_by(id=room_id).populate_existing().first()
            if not room:
                await websocket.close(code=4404, reason="Room deleted")
                return
            if room.end_message:
                await websocket.send_json({"type": "game_ended", "message": room.end_message})
                await websocket.close(code=4410)
                return
            if not db.query(models.room_member).filter_by(room_id=room_id, user_id=user.id).first():
                await websocket.close(code=4403, reason="Room membership required")
                return
            if room.admin_id != user.id and not player_can_act(room, user.id):
                await websocket.send_json({"type":"error", "detail":"Wait until the admin gives you the turn before sending chat messages"})
                continue
            if "image" in data:
                content = chat_image_content(data["image"]) if room.admin_id == user.id else None
                if not content:
                    await websocket.send_json({"type":"error", "detail":"يمكن للأدمن فقط إرسال صورة PNG أو JPEG أو WebP بحجم لا يتجاوز 2 MB"})
                    continue
            else:
                content = str(data.get("content", "")).strip()[:1000]
                if not content or content.startswith(IMAGE_PREFIX):
                    continue
            item = models.chat_message(room_id=room_id, user_id=user.id,
                                       username=user.username, content=content)
            db.add(item); db.commit(); db.refresh(item)
            await chat.broadcast(room_id, {"type": "message", **message_data(item, room.admin_id)})
    except WebSocketDisconnect:
        pass
    finally:
        went_offline = chat.disconnect(room_id, user.username, websocket) if connected else False
        if went_offline:
            await chat.broadcast(room_id, {"type":"presence", "username":user.username, "online":False})
        db.close()

@app.get("/")
def root():
    return {"message": "hello world !!"}


if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=8100, reload=True)
