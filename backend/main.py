from fastapi import FastAPI, HTTPException, Depends, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from dotenv import load_dotenv
import os
from pydantic import BaseModel, Field, field_validator
from typing import List, Optional, Annotated
import sqlite3
import json
from datetime import datetime, timedelta
import asyncio
from contextlib import asynccontextmanager
import hashlib
import secrets
from pathlib import Path
import re
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR.parent / ".env")
ADMIN_SESSIONS: dict[str, datetime] = {}
ROOT_ADMIN_USERNAME = "admin"
ROOT_ADMIN_PASSWORD = "120609"

SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USERNAME = os.getenv("SMTP_USERNAME", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM_NAME = os.getenv("SMTP_FROM_NAME", "WoT Team")
SMTP_FROM_EMAIL = os.getenv("SMTP_FROM_EMAIL", "")
SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "true").lower() == "true"


async def send_email(to_email: str, subject: str, html_body: str, settings: Optional[dict] = None) -> bool:
    if settings:
        host = settings.get("smtp_host", "")
        port = settings.get("smtp_port", 587)
        username = settings.get("smtp_username", "")
        password = settings.get("smtp_password", "")
        from_name = settings.get("smtp_from_name", "WoT Team")
        from_email = settings.get("smtp_from_email", "")
        use_tls = settings.get("smtp_use_tls", True)
    else:
        host, port, username, password = SMTP_HOST, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD
        from_name, from_email, use_tls = SMTP_FROM_NAME, SMTP_FROM_EMAIL, SMTP_USE_TLS

    if not username or not password or not from_email:
        logger.warning("SMTP not configured. Email not sent: %s", subject)
        return False
    try:
        import smtplib
        from email.mime.text import MIMEText
        from email.mime.multipart import MIMEMultipart
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = f"{from_name} <{from_email}>"
        msg["To"] = to_email
        msg.attach(MIMEText(html_body, "html", "utf-8"))
        if use_tls:
            server = smtplib.SMTP(host, port)
            server.starttls()
        else:
            server = smtplib.SMTP_SSL(host, port)
        server.login(username, password)
        server.sendmail(from_email, [to_email], msg.as_string())
        server.quit()
        logger.info("Email sent: %s — %s", to_email, subject)
        return True
    except Exception as e:
        logger.error("Email error: %s", e)
        return False


_bot_process = None


async def _restart_bot():
    global _bot_process
    if _bot_process:
        try:
            _bot_process.kill()
            await _bot_process.wait()
        except Exception:
            pass
        _bot_process = None
    settings = _get_notify_settings()
    if settings.get("tg_bot_token") and settings.get("tg_admin_ids"):
        _bot_process = await _start_bot(settings)


async def _start_bot(settings: dict):
    bot_file = BASE_DIR / "bot.py"
    if not bot_file.exists():
        logger.warning("bot.py not found")
        return None
    token = settings.get("tg_bot_token", "")
    admin_ids = settings.get("tg_admin_ids", "")
    if not token or not admin_ids:
        return None
    env = os.environ.copy()
    env["TG_BOT_TOKEN"] = token
    env["TG_ADMIN_IDS"] = admin_ids
    proc = await asyncio.create_subprocess_exec(
        "python", str(bot_file), env=env,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    logger.info("Telegram bot started (PID: %s)", proc.pid)
    return proc


async def notify_admins_about_submission(submission_id: int, name: str, phone: str):
    settings = _get_notify_settings()
    admin_ids_str = settings.get("tg_admin_ids", "").strip()
    if not admin_ids_str:
        return
    token = settings.get("tg_bot_token", "").strip()
    if not token:
        return
    ids = [x.strip() for x in admin_ids_str.split(",") if x.strip()]
    message = (
        f"\U0001F514 <b>New application #{submission_id}</b>\n\n"
        f"\U0001F464 Name: {name}\n"
        f"\U0001F4DE Phone: {phone}\n\n"
        f"<a href='http://localhost:1488/admin'>Open admin panel</a>"
    )
    import aiohttp
    for chat_id in ids:
        try:
            url = f"https://api.telegram.org/bot{token}/sendMessage"
            async with aiohttp.ClientSession() as session:
                await session.post(url, json={"chat_id": chat_id, "text": message, "parse_mode": "HTML"})
            logger.info("Telegram notification sent to %s", chat_id)
        except Exception as e:
            logger.error("Telegram notification error to %s: %s", chat_id, e)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    print("\n" + "=" * 60)
    print("WOT TEAM SERVER STARTED")
    print("http://localhost:1488")
    print("=" * 60 + "\n")
    settings = _get_notify_settings()
    if settings.get("tg_bot_token") and settings.get("tg_admin_ids"):
        await _start_bot(settings)
    yield
    global _bot_process
    if _bot_process:
        try:
            _bot_process.kill()
            await _bot_process.wait()
        except Exception:
            pass


app = FastAPI(title="WoT Team", version="2.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

security = HTTPBearer()
security_optional = HTTPBearer(auto_error=False)
admin_security = HTTPBearer()


class UserRegister(BaseModel):
    username: str
    email: str
    password: str
    phone: Optional[str] = None

    @field_validator('username')
    @classmethod
    def validate_username(cls, v):
        if len(v) < 3:
            raise ValueError('Minimum 3 characters')
        return v

    @field_validator('email')
    @classmethod
    def validate_email(cls, v):
        if not re.match(r'^[^\s@]+@([^\s@]+\.)?(mail\.ru|yandex\.ru|gmail\.com|inbox\.ru|bk\.ru|list\.ru)$', v, re.I):
            raise ValueError('Invalid email')
        return v

    @field_validator('password')
    @classmethod
    def validate_password(cls, v):
        if len(v) < 6:
            raise ValueError('Minimum 6 characters')
        return v


class UserLogin(BaseModel):
    username: str
    password: str


class PasswordChangeBody(BaseModel):
    current_password: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, v):
        if len(v) < 6:
            raise ValueError('Minimum 6 characters')
        return v


class QuizSubmission(BaseModel):
    room_type: Optional[str] = None
    zones: List[str] = []
    area: Optional[float] = None
    style: Optional[str] = None
    budget: Optional[str] = None
    name: Optional[str] = None
    phone: str
    email: Optional[str] = None
    comment: Optional[str] = None
    page_url: Optional[str] = None
    utm_source: Optional[str] = None
    utm_medium: Optional[str] = None
    utm_campaign: Optional[str] = None
    utm_term: Optional[str] = None
    utm_content: Optional[str] = None
    timestamp: Optional[str] = None
    consent: bool = Field(...)
    user_id: Optional[int] = None

    @field_validator('phone')
    @classmethod
    def validate_phone(cls, v):
        if not v or len(re.sub(r'\D', '', v)) < 10:
            raise ValueError('Minimum 10 digits')
        return v

    @field_validator('consent')
    @classmethod
    def validate_consent(cls, v):
        if not v:
            raise ValueError('Consent required')
        return v

    @field_validator('area')
    @classmethod
    def validate_area(cls, v):
        if v is not None and (v < 20 or v > 300):
            raise ValueError('Area must be 20-300')
        return v


DB_PATH = BASE_DIR.parent / "quiz_submissions.db"


def _migrate_users_role(cursor):
    cursor.execute("PRAGMA table_info(users)")
    cols = [row[1] for row in cursor.fetchall()]
    if cols and "role" not in cols:
        cursor.execute("ALTER TABLE users ADD COLUMN role TEXT DEFAULT 'user'")


def _migrate_password_resets(cursor):
    cursor.execute("PRAGMA table_info(password_reset_tokens)")
    if not cursor.fetchall():
        cursor.execute('''CREATE TABLE IF NOT EXISTS password_reset_tokens (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            token TEXT UNIQUE NOT NULL, expires_at TIMESTAMP NOT NULL,
            used INTEGER DEFAULT 0, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id))''')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_reset_token ON password_reset_tokens(token)')


def init_db():
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute('''CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, phone TEXT,
            token TEXT, token_expires TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
        _migrate_users_role(cursor)
        _migrate_password_resets(cursor)
        cursor.execute('''CREATE TABLE IF NOT EXISTS submissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER,
            room_type TEXT, zones TEXT, area REAL, style TEXT, budget TEXT,
            name TEXT, phone TEXT, email TEXT, comment TEXT, page_url TEXT,
            utm_source TEXT, utm_medium TEXT, utm_campaign TEXT, utm_term TEXT,
            utm_content TEXT, timestamp TEXT, status TEXT DEFAULT 'pending',
            status_comment TEXT, admin_comment TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id))''')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_token ON users(token)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_user_id ON submissions(user_id)')
        cursor.execute("SELECT id FROM users WHERE username = ?", (ROOT_ADMIN_USERNAME,))
        if not cursor.fetchone():
            cursor.execute(
                "INSERT INTO users (username, email, password_hash, phone, role, token, token_expires) VALUES (?, ?, ?, ?, ?, NULL, NULL)",
                (ROOT_ADMIN_USERNAME, f"{ROOT_ADMIN_USERNAME}@local.root", hash_password(ROOT_ADMIN_PASSWORD), None, "admin"))
            print(f"Root admin created: {ROOT_ADMIN_USERNAME}")
        conn.commit()
        conn.close()
        print("Database initialized")
        return True
    except Exception as e:
        print(f"DB init error: {e}")
        return False


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()


def verify_password(password: str, hash_value: str) -> bool:
    return hash_password(password) == hash_value


def generate_token() -> str:
    return secrets.token_urlsafe(32)


def create_user_token(user_id: int):
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        token = generate_token()
        expires = datetime.now() + timedelta(days=30)
        cursor.execute('UPDATE users SET token = ?, token_expires = ? WHERE id = ?', (token, expires.isoformat(), user_id))
        conn.commit()
        conn.close()
        return token
    except Exception as e:
        print(f"Token error: {e}")
        return None


def get_user_by_token(token: str):
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT id, username, email, phone, role, token_expires FROM users WHERE token = ?", (token,))
        user = cursor.fetchone()
        conn.close()
        if user and user[5]:
            expires = datetime.fromisoformat(user[5])
            if datetime.now() < expires:
                role = user[4] if user[4] else "user"
                return {"id": user[0], "username": user[1], "email": user[2], "phone": user[3], "role": role,
                        "role_label": "Admin" if role == "admin" else "User"}
        return None
    except Exception:
        return None


def _purge_expired_admin_sessions():
    now = datetime.now()
    for t in [t for t, exp in ADMIN_SESSIONS.items() if now > exp]:
        ADMIN_SESSIONS.pop(t, None)


async def verify_admin(credentials: Annotated[HTTPAuthorizationCredentials, Depends(admin_security)]) -> str:
    _purge_expired_admin_sessions()
    exp = ADMIN_SESSIONS.get(credentials.credentials)
    if not exp or datetime.now() > exp:
        raise HTTPException(status_code=401, detail="Invalid session")
    return credentials.credentials


AdminDep = Annotated[str, Depends(verify_admin)]


@app.post("/api/admin/login")
async def admin_login(body: UserLogin):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT id, username, password_hash, role FROM users WHERE username = ?", (body.username,))
    db_user = cursor.fetchone()
    conn.close()
    if not db_user or not verify_password(body.password, db_user[2]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    if (db_user[3] or "user") != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    tok = secrets.token_urlsafe(32)
    ADMIN_SESSIONS[tok] = datetime.now() + timedelta(hours=24)
    return {"success": True, "token": tok}


@app.post("/api/register")
async def register(user: UserRegister):
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute('SELECT id FROM users WHERE username = ? OR email = ?', (user.username, user.email))
        if cursor.fetchone():
            conn.close()
            raise HTTPException(status_code=400, detail="User already exists")
        cursor.execute("INSERT INTO users (username, email, password_hash, phone, role) VALUES (?, ?, ?, ?, ?)",
                       (user.username, user.email, hash_password(user.password), user.phone, "user"))
        conn.commit()
        user_id = cursor.lastrowid
        token = create_user_token(user_id)
        conn.close()
        return {"success": True, "token": token, "user": {"id": user_id, "username": user.username, "role": "user", "role_label": "User"}}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/login")
async def login(user: UserLogin):
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT id, username, email, password_hash, role FROM users WHERE username = ?", (user.username,))
        db_user = cursor.fetchone()
        conn.close()
        if not db_user or not verify_password(user.password, db_user[3]):
            raise HTTPException(status_code=401, detail="Invalid credentials")
        role = db_user[4] if len(db_user) > 4 and db_user[4] else "user"
        token = create_user_token(db_user[0])
        return {"success": True, "token": token, "user": {"id": db_user[0], "username": db_user[1], "role": role,
                "role_label": "Admin" if role == "admin" else "User"}}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/me")
async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    user = get_user_by_token(credentials.credentials)
    if not user:
        raise HTTPException(status_code=401, detail="Unauthorized")
    return user


@app.put("/api/me/password")
async def change_password(body: PasswordChangeBody, credentials: HTTPAuthorizationCredentials = Depends(security)):
    user = get_user_by_token(credentials.credentials)
    if not user:
        raise HTTPException(status_code=401, detail="Unauthorized")
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT password_hash FROM users WHERE id = ?", (user["id"],))
    row = cursor.fetchone()
    if not row or not verify_password(body.current_password, row[0]):
        conn.close()
        raise HTTPException(status_code=400, detail="Wrong password")
    cursor.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(body.new_password), user["id"]))
    conn.commit()
    conn.close()
    return {"success": True, "message": "Password updated"}


class PasswordResetRequest(BaseModel):
    email: str


class PasswordResetConfirm(BaseModel):
    token: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, v):
        if len(v) < 6:
            raise ValueError('Minimum 6 characters')
        return v


@app.post("/api/auth/request-password-reset")
async def request_password_reset(body: PasswordResetRequest):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT id, username, email FROM users WHERE email = ?", (body.email,))
    user = cursor.fetchone()
    conn.close()
    if not user:
        return {"success": True, "message": "If the email exists, a reset link has been sent"}
    user_id, username = user[0], user[1]
    reset_token = secrets.token_urlsafe(32)
    expires = datetime.now() + timedelta(hours=1)
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    _migrate_password_resets(cursor)
    cursor.execute("DELETE FROM password_reset_tokens WHERE user_id = ? AND used = 0", (user_id,))
    cursor.execute("INSERT INTO password_reset_tokens (user_id, token, expires_at) VALUES (?, ?, ?)",
                   (user_id, reset_token, expires.isoformat()))
    conn.commit()
    conn.close()
    await send_email(to_email=body.email, subject="Password reset",
                     html_body=f"<h2>Password reset</h2><p>Hello {username}!</p><p><a href='/profile?reset={reset_token}'>Reset password</a></p>")
    return {"success": True, "message": "If the email exists, a reset link has been sent"}


@app.post("/api/auth/reset-password")
async def reset_password(body: PasswordResetConfirm):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    _migrate_password_resets(cursor)
    cursor.execute("SELECT id, user_id, expires_at, used FROM password_reset_tokens WHERE token = ?", (body.token,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=400, detail="Invalid token")
    token_id, user_id, expires_at, used = row
    if used:
        conn.close()
        raise HTTPException(status_code=400, detail="Token already used")
    if datetime.now() > datetime.fromisoformat(expires_at):
        conn.close()
        raise HTTPException(status_code=400, detail="Token expired")
    cursor.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(body.new_password), user_id))
    cursor.execute("UPDATE password_reset_tokens SET used = 1 WHERE id = ?", (token_id,))
    conn.commit()
    conn.close()
    return {"success": True, "message": "Password reset successful"}


class AdminPasswordChange(BaseModel):
    new_password: str

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, v):
        if len(v) < 6:
            raise ValueError('Minimum 6 characters')
        return v


class TgAdminIdsBody(BaseModel):
    admin_ids: str


class TgBotTokenBody(BaseModel):
    bot_token: str


class SmtpSettingsBody(BaseModel):
    host: str
    port: int = 587
    username: str
    password: str
    from_name: str
    from_email: str
    use_tls: bool = True


class SmtpTestBody(BaseModel):
    to_email: str


@app.put("/api/admin/users/{user_id}/password")
async def admin_change_user_password(user_id: int, body: AdminPasswordChange, _: AdminDep):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT id, username, role FROM users WHERE id = ?", (user_id,))
    user = cursor.fetchone()
    if not user:
        conn.close()
        raise HTTPException(status_code=404, detail="User not found")
    cursor.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(body.new_password), user_id))
    conn.commit()
    conn.close()
    return {"success": True, "message": f"Password for {user[1]} changed"}


NOTIFY_DB_KEY = "notifications"


def _get_notify_settings() -> dict:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(app_settings)")
    if not cursor.fetchall():
        cursor.execute("CREATE TABLE IF NOT EXISTS app_settings (key TEXT PRIMARY KEY, value TEXT)")
        conn.commit()
    cursor.execute("SELECT value FROM app_settings WHERE key = ?", (NOTIFY_DB_KEY,))
    row = cursor.fetchone()
    conn.close()
    if row and row[0]:
        try:
            return json.loads(row[0])
        except Exception:
            pass
    return {"tg_admin_ids": "", "tg_bot_token": "", "smtp_host": SMTP_HOST, "smtp_port": SMTP_PORT,
            "smtp_username": SMTP_USERNAME, "smtp_password": SMTP_PASSWORD,
            "smtp_from_name": SMTP_FROM_NAME, "smtp_from_email": SMTP_FROM_EMAIL, "smtp_use_tls": SMTP_USE_TLS}


def _save_notify_settings(settings: dict):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(app_settings)")
    if not cursor.fetchall():
        cursor.execute("CREATE TABLE IF NOT EXISTS app_settings (key TEXT PRIMARY KEY, value TEXT)")
    cursor.execute("INSERT OR REPLACE INTO app_settings (key, value) VALUES (?, ?)",
                   (NOTIFY_DB_KEY, json.dumps(settings, ensure_ascii=False)))
    conn.commit()
    conn.close()


@app.get("/api/admin/notifications/settings")
async def get_notification_settings(_: AdminDep):
    s = _get_notify_settings()
    return {"tg_admin_ids": s.get("tg_admin_ids", ""), "tg_bot_token": s.get("tg_bot_token", ""),
            "tg_bot_configured": bool(s.get("tg_bot_token")), "smtp_host": s.get("smtp_host", ""),
            "smtp_port": s.get("smtp_port", 587), "smtp_username": s.get("smtp_username", ""),
            "smtp_from_name": s.get("smtp_from_name", ""), "smtp_from_email": s.get("smtp_from_email", ""),
            "smtp_use_tls": s.get("smtp_use_tls", True)}


@app.put("/api/admin/notifications/tg-admin-ids")
async def save_tg_admin_ids(body: TgAdminIdsBody, _: AdminDep):
    s = _get_notify_settings()
    s["tg_admin_ids"] = body.admin_ids
    _save_notify_settings(s)
    await _restart_bot()
    return {"success": True, "message": "Admin IDs saved"}


@app.put("/api/admin/notifications/tg-bot-token")
async def save_tg_bot_token(body: TgBotTokenBody, _: AdminDep):
    s = _get_notify_settings()
    s["tg_bot_token"] = body.bot_token
    _save_notify_settings(s)
    await _restart_bot()
    return {"success": True, "message": "Bot token saved"}


@app.put("/api/admin/notifications/smtp")
async def save_smtp_settings(body: SmtpSettingsBody, _: AdminDep):
    s = _get_notify_settings()
    s["smtp_host"] = body.host
    s["smtp_port"] = body.port
    s["smtp_username"] = body.username
    if body.password:
        s["smtp_password"] = body.password
    s["smtp_from_name"] = body.from_name
    s["smtp_from_email"] = body.from_email
    s["smtp_use_tls"] = body.use_tls
    _save_notify_settings(s)
    return {"success": True, "message": "SMTP settings saved"}


@app.post("/api/admin/notifications/smtp/test")
async def test_smtp_send(body: SmtpTestBody, _: AdminDep):
    s = _get_notify_settings()
    if not s.get("smtp_username") or not s.get("smtp_password"):
        raise HTTPException(status_code=400, detail="SMTP credentials not set")
    ok = await send_email(to_email=body.to_email, subject="Test email",
                          html_body="<h2>SMTP Test</h2><p>Working!</p>", settings=s)
    if not ok:
        raise HTTPException(status_code=500, detail="Failed to send")
    return {"success": True}


@app.get("/api/admin/users")
async def admin_list_users(_: AdminDep, search: str = Query(None)):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    if search:
        p = f"%{search}%"
        cursor.execute("SELECT id, username, email, phone, role, created_at FROM users WHERE id LIKE ? OR username LIKE ? OR phone LIKE ? ORDER BY id ASC", (p, p, p))
    else:
        cursor.execute("SELECT id, username, email, phone, role, created_at FROM users ORDER BY id ASC")
    rows = cursor.fetchall()
    conn.close()
    return [{"id": r[0], "username": r[1], "email": r[2], "phone": r[3], "role": r[4] or "user",
             "role_label": "Admin" if r[4] == "admin" else "User", "created_at": r[5]} for r in rows]


@app.put("/api/admin/users/{user_id}/role")
async def update_user_role(user_id: int, body: dict, _: AdminDep):
    role = body.get("role")
    if role not in ("admin", "user"):
        raise HTTPException(status_code=400, detail="Role must be 'admin' or 'user'")
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET role = ? WHERE id = ?", (role, user_id))
    if cursor.rowcount == 0:
        conn.close()
        raise HTTPException(status_code=404, detail="User not found")
    conn.commit()
    conn.close()
    return {"success": True, "role": role}


@app.get("/api/submissions")
async def get_all_submissions(_: AdminDep):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('SELECT s.*, u.username FROM submissions s LEFT JOIN users u ON s.user_id = u.id ORDER BY s.created_at DESC')
    rows = cursor.fetchall()
    conn.close()
    result = []
    for row in rows:
        result.append({'id': row[0], 'room_type': row[2], 'zones': json.loads(row[3]) if row[3] else [],
            'area': row[4], 'style': row[5], 'budget': row[6], 'name': row[7], 'phone': row[8],
            'email': row[9], 'comment': row[10], 'page_url': row[11], 'utm_source': row[12],
            'utm_medium': row[13], 'utm_campaign': row[14], 'utm_term': row[15], 'utm_content': row[16],
            'status': row[18], 'admin_comment': row[20], 'created_at': row[21],
            'username': row[22] if len(row) > 22 else None})
    return result


def _aggregate_stats_from_rows(rows: list) -> dict:
    from collections import Counter
    room_c, style_c, budget_c, zone_c, areas = Counter(), Counter(), Counter(), Counter(), []
    for row in rows:
        try:
            if row[2]: room_c[row[2]] += 1
        except (IndexError, TypeError): pass
        try:
            if row[5]: style_c[row[5]] += 1
        except (IndexError, TypeError): pass
        try:
            if row[6]: budget_c[row[6]] += 1
        except (IndexError, TypeError): pass
        try:
            for z in (json.loads(row[3]) if row[3] else []): zone_c[z] += 1
        except (json.JSONDecodeError, IndexError, TypeError): pass
        try:
            if row[4] is not None: areas.append(float(row[4]))
        except (IndexError, TypeError, ValueError): pass
    area_answers = {"min": min(areas), "max": max(areas), "avg": round(sum(areas)/len(areas), 1), "count": len(areas)} if areas else {}
    return {"generated_at": datetime.now().isoformat(), "total_submissions": len(rows),
            "question_answer_stats": [
                {"question": "Room type", "answers": dict(room_c)},
                {"question": "Zones", "answers": dict(zone_c)},
                {"question": "Area (m2)", "answers": area_answers},
                {"question": "Style", "answers": dict(style_c)},
                {"question": "Budget", "answers": dict(budget_c)}]}


@app.get("/api/admin/stats-aggregate")
async def stats_aggregate(_: AdminDep):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT room_type, zones, area, style, budget FROM submissions")
    rows = cursor.fetchall()
    conn.close()
    return _aggregate_stats_from_rows(rows)


@app.get("/api/admin/export-all-submissions")
async def export_all_submissions(_: AdminDep, export_format: str = Query("json")):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM submissions ORDER BY id ASC')
    rows = cursor.fetchall()
    col_names = [d[0] for d in cursor.description]
    conn.close()
    if export_format.lower() == "csv":
        import csv
        from io import StringIO
        buf = StringIO()
        w = csv.writer(buf)
        w.writerow(col_names)
        for row in rows:
            vals = list(row)
            if vals[3]:
                try: vals[3] = ', '.join(json.loads(vals[3]))
                except Exception: pass
            w.writerow(vals)
        fname = f"wot_all_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        return PlainTextResponse(content=buf.getvalue(), media_type="text/csv; charset=utf-8",
                                 headers={"Content-Disposition": f'attachment; filename="{fname}"'})
    subs = []
    for row in rows:
        sub = dict(zip(col_names, row))
        if sub.get('zones'):
            try: sub['zones'] = json.loads(sub['zones'])
            except Exception: pass
        subs.append(sub)
    fname = f"wot_all_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    return Response(content=json.dumps(subs, ensure_ascii=False, indent=2), media_type="application/json; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@app.put("/api/admin/submissions/{submission_id}/status")
async def update_submission_status(submission_id: int, status_update: dict, _: AdminDep):
    new_status = status_update.get('status')
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Получаем текущий статус и email пользователя
    cursor.execute('SELECT user_id, email, status FROM submissions WHERE id = ?', (submission_id,))
    row = cursor.fetchone()
    
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Not found")
    
    user_id, user_email, old_status = row
    
    # Обновляем статус
    cursor.execute('UPDATE submissions SET status = ? WHERE id = ?', (new_status, submission_id))
    conn.commit()
    conn.close()
    
    # Отправляем email уведомление пользователю
    status_labels = {
        'pending': 'На рассмотрении',
        'processing': 'В обработке',
        'approved': 'Одобрено',
        'rejected': 'Отклонено'
    }
    
    status_label = status_labels.get(new_status, new_status)
    old_status_label = status_labels.get(old_status, old_status)
    
    # Пытаемся получить email из заявки или из профиля пользователя
    recipient_email = user_email
    if not recipient_email and user_id:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute('SELECT email FROM users WHERE id = ?', (user_id,))
        user_row = cursor.fetchone()
        conn.close()
        if user_row:
            recipient_email = user_row[0]
    
    if recipient_email:
        html_body = f"""
        <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px;">
            <h2 style="color: #0070f3;">Обновление статуса заявки</h2>
            <p>Здравствуйте!</p>
            <p>Статус вашей заявки <strong>#{submission_id}</strong> был изменен.</p>
            <div style="background: #f5f5f5; padding: 15px; border-radius: 8px; margin: 20px 0;">
                <p style="margin: 5px 0;"><strong>Старый статус:</strong> {old_status_label}</p>
                <p style="margin: 5px 0;"><strong>Новый статус:</strong> <span style="color: #0070f3; font-weight: bold;">{status_label}</span></p>
            </div>
            <p style="color: #666; font-size: 14px;">Если у вас есть вопросы, пожалуйста, свяжитесь с нами.</p>
            <p style="color: #999; font-size: 12px; margin-top: 30px;">— Команда WoT Team</p>
        </div>
        """
        try:
            await send_email(
                to_email=recipient_email,
                subject=f"Статус заявки #{submission_id} обновлен",
                html_body=html_body
            )
        except Exception as e:
            logger.error("Status update email error: %s", e)
    
    return {"success": True}


@app.get("/api/admin/submissions/{submission_id}/export-json")
async def export_submission_json(submission_id: int, _: AdminDep):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM submissions WHERE id = ?", (submission_id,))
    row = cursor.fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Not found")
    zones = json.loads(row[3]) if row[3] else []
    payload = {"room_type": row[2], "zones": zones, "area": row[4], "style": row[5], "budget": row[6],
               "name": row[7], "phone": row[8], "email": row[9], "comment": row[10], "page_url": row[11],
               "utm_source": row[12] or "", "utm_medium": row[13] or "", "utm_campaign": row[14] or "",
               "utm_term": row[15] or "", "utm_content": row[16] or ""}
    fname = f"wot_{submission_id}_{datetime.now().strftime('%Y%m%d')}.json"
    return Response(content=json.dumps(payload, ensure_ascii=False, indent=2), media_type="application/json; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@app.get("/api/my-submissions")
async def get_my_submissions(credentials: HTTPAuthorizationCredentials = Depends(security)):
    user = get_user_by_token(credentials.credentials)
    if not user:
        raise HTTPException(status_code=401, detail="Unauthorized")
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM submissions WHERE user_id = ? ORDER BY created_at DESC', (user['id'],))
    rows = cursor.fetchall()
    conn.close()
    result = []
    for row in rows:
        result.append({'id': row[0], 'room_type': row[2], 'zones': json.loads(row[3]) if row[3] else [],
            'area': row[4], 'style': row[5], 'budget': row[6], 'name': row[7], 'phone': row[8],
            'status': row[18], 'admin_comment': row[20], 'created_at': row[21]})
    return result


@app.post("/api/submit-quiz")
async def submit_quiz(submission: QuizSubmission, credentials: Annotated[Optional[HTTPAuthorizationCredentials], Depends(security_optional)]):
    try:
        user_id = None
        if credentials and credentials.credentials:
            user = get_user_by_token(credentials.credentials)
            if user: user_id = user['id']
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        zones_json = json.dumps(submission.zones, ensure_ascii=False)
        cursor.execute('''INSERT INTO submissions (user_id, room_type, zones, area, style, budget, name, phone, email,
            comment, page_url, utm_source, utm_medium, utm_campaign, utm_term, utm_content, timestamp, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
            (user_id, submission.room_type, zones_json, submission.area, submission.style, submission.budget,
             submission.name, submission.phone, submission.email, submission.comment, submission.page_url,
             submission.utm_source, submission.utm_medium, submission.utm_campaign, submission.utm_term,
             submission.utm_content, submission.timestamp or datetime.now().isoformat(), 'pending'))
        submission_id = cursor.lastrowid
        conn.commit()
        conn.close()
        print(f"Submission #{submission_id} saved")
        try:
            await notify_admins_about_submission(submission_id, submission.name or "Anonymous", submission.phone)
        except Exception as e:
            logger.error("Notification error: %s", e)
        return {"success": True, "submission_id": submission_id, "message": "Submitted"}
    except Exception as e:
        print(f"Submit error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/", response_class=HTMLResponse)
async def home():
    p = BASE_DIR.parent / "profile" / "index.html"
    if p.exists():
        return p.read_text(encoding="utf-8")
    return HTMLResponse(status_code=404)


@app.get("/questions/{num}", response_class=HTMLResponse)
async def get_question(num: int):
    p = BASE_DIR.parent / "questions" / f"{num}.html"
    if p.exists():
        return p.read_text(encoding="utf-8")
    return HTMLResponse(status_code=404)


@app.get("/profile", response_class=HTMLResponse)
async def profile():
    p = BASE_DIR.parent / "profile" / "profile.html"
    if p.exists():
        return p.read_text(encoding="utf-8")
    return HTMLResponse(status_code=404)


@app.get("/admin", response_class=HTMLResponse)
async def admin_page():
    p = BASE_DIR.parent / "profile" / "admin.html"
    if p.exists():
        return p.read_text(encoding="utf-8")
    return HTMLResponse(status_code=404)


@app.get("/agree", response_class=HTMLResponse)
async def agree_page():
    p = BASE_DIR.parent / "profile" / "agree.html"
    if p.exists():
        return p.read_text(encoding="utf-8")
    return HTMLResponse(status_code=404)


static_dir = BASE_DIR.parent / "static"
static_dir.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=80)
