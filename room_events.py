import models
import base64
import binascii
import time

def question_expired(room):
    return (room.current_question is not None and room.selected_option is None
            and room.question_deadline is not None and time.time() >= room.question_deadline)

def player_can_act(room, user_id):
    return room.active_player_id == user_id and not question_expired(room)

def room_chat_public(room):
    return room.active_player_id is None or question_expired(room)

def player_can_chat(room, user_id):
    return (not room.end_message and
            (room.admin_id == user_id or room_chat_public(room) or player_can_act(room, user_id)))

IMAGE_PREFIX = "__TRIVIA_IMAGE__:"

def chat_image_content(value):
    if not isinstance(value, str) or len(value) > 2_800_000:
        return None
    header, separator, encoded = value.partition(",")
    if not separator or header not in ("data:image/png;base64", "data:image/jpeg;base64", "data:image/webp;base64"):
        return None
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error):
        return None
    if len(raw) > 2 * 1024 * 1024:
        return None
    matches = {
        "data:image/png;base64": raw.startswith(b"\x89PNG\r\n\x1a\n"),
        "data:image/jpeg;base64": raw.startswith(b"\xff\xd8\xff"),
        "data:image/webp;base64": raw.startswith(b"RIFF") and raw[8:12] == b"WEBP",
    }
    return IMAGE_PREFIX + value if matches[header] else None


class RoomChat:
    def __init__(self):
        self.connections = {}
        self.users = {}

    async def connect(self, room_id, username, websocket):
        await websocket.accept()
        self.connections.setdefault(room_id, set()).add(websocket)
        users = self.users.setdefault(room_id, {})
        users[username] = users.get(username, 0) + 1
        return list(users)

    def disconnect(self, room_id, username, websocket):
        sockets = self.connections.get(room_id)
        if sockets:
            sockets.discard(websocket)
            if not sockets:
                self.connections.pop(room_id, None)
        users = self.users.get(room_id, {})
        if username in users:
            users[username] -= 1
            if users[username] <= 0:
                users.pop(username)
                if not users:
                    self.users.pop(room_id, None)
                return True
        return False

    async def broadcast(self, room_id, message):
        for socket in list(self.connections.get(room_id, set())):
            try:
                await socket.send_json(message)
            except Exception:
                self.connections.get(room_id, set()).discard(socket)


chat = RoomChat()

async def play_room_sound(room_id, sound):
    await chat.broadcast(room_id, {"type": "game_sound", "sound": sound})


def message_data(item, admin_id):
    image = (item.content[len(IMAGE_PREFIX):] if item.user_id == admin_id and not item.is_system
             and item.content.startswith(IMAGE_PREFIX) else None)
    return {"username": item.username, "content": "" if image else item.content, "image": image,
            "is_admin": item.user_id == admin_id and not item.is_system,
            "is_system": bool(item.is_system), "created_at": item.created_at.isoformat()}


def add_announcement(db, room_id, actor_id, content):
    item = models.chat_message(room_id=room_id, user_id=actor_id, username="نظام الروم",
                               content=content, is_system=True)
    db.add(item)
    return item


async def publish_announcement(db, item, admin_id):
    db.refresh(item)
    await chat.broadcast(item.room_id, {"type": "message", **message_data(item, admin_id)})
