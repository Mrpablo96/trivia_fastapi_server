from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker
#------------------create the engine-------------------
engine = create_engine('sqlite:///data.db',echo=True,connect_args={'check_same_thread': False})

#------------------define the base-------------------
base = declarative_base()

#-----------------create the session local----------
session_local = sessionmaker(bind=engine, autoflush=False, autocommit=False)

def migrate_schema():
    """Keep existing SQLite user records while applying the current schema."""
    inspector = inspect(engine)
    if "user" in inspector.get_table_names():
        columns = {column["name"] for column in inspector.get_columns("user")}
        with engine.begin() as connection:
            for obsolete_column in ("name", "phone_number"):
                if obsolete_column in columns:
                    connection.execute(text(f'ALTER TABLE "user" DROP COLUMN "{obsolete_column}"'))
            connection.execute(text('DROP TABLE IF EXISTS "products"'))
    else:
        with engine.begin() as connection:
            connection.execute(text('DROP TABLE IF EXISTS "products"'))
    inspector = inspect(engine)
    if "room_member" in inspector.get_table_names():
        columns = {column["name"] for column in inspector.get_columns("room_member")}
        if "points" not in columns:
            with engine.begin() as connection:
                connection.execute(text('ALTER TABLE "room_member" ADD COLUMN points INTEGER NOT NULL DEFAULT 0'))
    inspector = inspect(engine)
    if "room" in inspector.get_table_names():
        columns = {column["name"] for column in inspector.get_columns("room")}
        if "active_player_id" not in columns:
            with engine.begin() as connection:
                connection.execute(text('ALTER TABLE "room" ADD COLUMN active_player_id INTEGER NULL'))
        if "current_question" not in columns:
            with engine.begin() as connection:
                connection.execute(text('ALTER TABLE "room" ADD COLUMN current_question VARCHAR NULL'))
        if "question_deadline" not in columns:
            with engine.begin() as connection:
                connection.execute(text('ALTER TABLE "room" ADD COLUMN question_deadline FLOAT NULL'))
        if "selected_option" not in columns:
            with engine.begin() as connection:
                connection.execute(text('ALTER TABLE "room" ADD COLUMN selected_option VARCHAR NULL'))
        if "question_results" not in columns:
            with engine.begin() as connection:
                connection.execute(text('ALTER TABLE "room" ADD COLUMN question_results TEXT NULL'))
        if "wrong_attempts" not in columns:
            with engine.begin() as connection:
                connection.execute(text('ALTER TABLE "room" ADD COLUMN wrong_attempts TEXT NULL'))
        if "steal_counts" not in columns:
            with engine.begin() as connection:
                connection.execute(text('ALTER TABLE "room" ADD COLUMN steal_counts TEXT NULL'))
    inspector = inspect(engine)
    if "chat_message" in inspector.get_table_names():
        columns = {column["name"] for column in inspector.get_columns("chat_message")}
        if "is_system" not in columns:
            with engine.begin() as connection:
                connection.execute(text('ALTER TABLE "chat_message" ADD COLUMN is_system BOOLEAN NOT NULL DEFAULT 0'))

#-----------------create get_db function-----------
def get_db():
    db = session_local()
    try:
        yield db
    finally:
        db.close()
