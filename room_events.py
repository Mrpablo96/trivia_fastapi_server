import models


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


def message_data(item, admin_id):
    return {"username": item.username, "content": item.content,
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
