from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from database import engine, base, migrate_schema
from routers import users, login, rooms
import models
import uvicorn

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

@app.get("/")
def root():
    return {"message": "hello world"}


if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=8100, reload=True)
