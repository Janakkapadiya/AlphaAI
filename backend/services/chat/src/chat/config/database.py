from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from chat.config.settings import settings

client: AsyncMongoClient | None = None
db: AsyncDatabase | None = None


# mongoose.connect(process.env.MONGO_URI)
async def connect_db() -> None:
    global client, db
    # tz_aware: datetimes come back in UTC, same as the auth service
    client = AsyncMongoClient(settings.mongo_uri, tz_aware=True)
    db = client[settings.mongo_db_name]
    await client.admin.command("ping")  # fails fast if the URI/credentials are wrong
    # Indexes for the lookups chat will do (not in the team's Mongoose code,
    # but cheap, and they keep these queries fast as data grows):
    #   a user's conversations, newest first / a conversation's messages, in order
    await db["conversations"].create_index([("user_id", 1), ("updated_at", -1)])
    await db["messages"].create_index([("conversation_id", 1), ("created_at", 1)])
    print(f"connected to MongoDB: {settings.mongo_db_name}")


async def close_db() -> None:
    if client is not None:
        await client.close()


def get_db() -> AsyncDatabase:
    if db is None:
        raise RuntimeError("Database not connected")
    return db
