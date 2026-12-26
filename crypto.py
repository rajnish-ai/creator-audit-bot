import json, os
from cryptography.fernet import Fernet
from config import FERNET_KEY

fernet = Fernet(FERNET_KEY.encode())

STORE_FILE = "user_keys.json"

def encrypt_key(plain: str) -> str:
    return fernet.encrypt(plain.encode()).decode()

def decrypt_key(token: str) -> str:
    return fernet.decrypt(token.encode()).decode()

def _load():
    if not os.path.exists(STORE_FILE):
        return {}
    with open(STORE_FILE) as f:
        return json.load(f)

def save_user_key(user_id: int, field: str, plain_value: str):
    data = _load()
    data.setdefault(str(user_id), {})[field] = encrypt_key(plain_value)
    with open(STORE_FILE, "w") as f:
        json.dump(data, f, indent=2)

def get_user_key(user_id: int, field: str) -> str | None:
    data = _load()
    enc = data.get(str(user_id), {}).get(field)
    return decrypt_key(enc) if enc else None
