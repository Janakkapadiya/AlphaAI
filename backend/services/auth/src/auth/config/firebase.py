import json

import firebase_admin
from firebase_admin import credentials

from auth.config.settings import ENV_FILE, settings


def init_firebase() -> None:
    if settings.firebase_credentials_json:
        # deployed: the key comes in an env var, so it's never inside the Docker image
        cred = credentials.Certificate(json.loads(settings.firebase_credentials_json))
    else:
        # local: resolve the key next to .env (services/auth/), not the folder you run from
        key_path = ENV_FILE.parent / settings.firebase_credentials
        cred = credentials.Certificate(str(key_path))
    firebase_admin.initialize_app(cred)
    print("firebase initialized")