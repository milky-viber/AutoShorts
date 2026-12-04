"""Configuration and settings for YouTube uploader with multi-account support."""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent.parent

# Storage paths
STORAGE_DIR = BASE_DIR / "storage"
ACCOUNTS_DIR = STORAGE_DIR / "accounts"
UPLOADS_DIR = STORAGE_DIR / "uploads"
DATABASE_FILE = STORAGE_DIR / "app_data.json"

for folder in [STORAGE_DIR, ACCOUNTS_DIR, UPLOADS_DIR]:
    folder.mkdir(parents=True, exist_ok=True)

# OAuth Scopes: YouTube upload + read channel profile
YOUTUBE_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]
YOUTUBE_UPLOAD_SCOPE = YOUTUBE_SCOPES

# Client Secrets File
CLIENT_SECRET_FILE = Path(os.getenv("YOUTUBE_CLIENT_SECRET_FILE", "client_secret.json"))
DEFAULT_CLIENT_SECRET_FILE = str(CLIENT_SECRET_FILE)
DEFAULT_TOKEN_FILE = str(STORAGE_DIR / "token.json")

# Server settings
SERVER_HOST = os.getenv("HOST", "127.0.0.1")
SERVER_PORT = int(os.getenv("PORT", "8000"))

# Default video upload parameters
VALID_PRIVACY_STATUSES = ["private", "unlisted", "public"]
DEFAULT_PRIVACY_STATUS = os.getenv("DEFAULT_PRIVACY_STATUS", "private")

# Chunk size for resumable uploads: 5MB
CHUNK_SIZE = 5 * 1024 * 1024

# Popular YouTube Category IDs
YOUTUBE_CATEGORIES = {
    "20": "Gaming (Игры)",
    "22": "People & Blogs (Люди и блоги)",
    "24": "Entertainment (Развлечения)",
    "1": "Film & Animation (Фильмы и анимация)",
    "2": "Autos & Vehicles (Авто и транспорт)",
    "10": "Music (Музыка)",
    "15": "Pets & Animals (Животные)",
    "17": "Sports (Спорт)",
    "19": "Travel & Events (Путешествия)",
    "23": "Comedy (Юмор)",
    "25": "News & Politics (Новости и политика)",
    "26": "Howto & Style (Хобби и стиль)",
    "27": "Education (Образование)",
    "28": "Science & Technology (Наука и технологии)",
}
# Default category ID set to 20 (Gaming / Игры)
DEFAULT_CATEGORY_ID = os.getenv("DEFAULT_CATEGORY_ID", "20")
