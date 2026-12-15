from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from auth.config.settings import settings

client: AsyncMongoClient | None = None
db: AsyncDatabase | None = None


async def connect_db() -> None:
    global client, db
    # tz_aware: return datetimes with a UTC timezone, so they serialize with
    # "+00:00" and the browser doesn't misread them as local time
    client = AsyncMongoClient(settings.mongo_uri, tz_aware=True)
    db = client[settings.mongo_db_name]
    await client.admin.command("ping")  # fails fast if the URI/credentials are wrong
    # Mongoose `unique: true` on firebaseUid
    await db["users"].create_index("firebase_uid", unique=True)
    print(f"connected to MongoDB: {settings.mongo_db_name}")


async def close_db() -> None:
    if client is not None:
        await client.close()


def get_db() -> AsyncDatabase:
    if db is None:
        raise RuntimeError("Database not connected")
    return db
