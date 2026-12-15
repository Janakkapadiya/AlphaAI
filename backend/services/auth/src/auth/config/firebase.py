import firebase_admin
from firebase_admin import credentials

from auth.config.settings import ENV_FILE, settings


def init_firebase() -> None:
    # resolve the key next to .env (services/auth/), not the folder you run from
    key_path = ENV_FILE.parent / settings.firebase_credentials
    cred = credentials.Certificate(str(key_path))
    firebase_admin.initialize_app(cred)
    print("firebase initialized")