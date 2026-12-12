import hashlib
import hmac
import secrets
import unicodedata
from datetime import datetime, timedelta, timezone
from http.cookies import SimpleCookie
from uuid import uuid4

from .db import connection, rows

COOKIE = "procureiq.session"


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    key = hashlib.scrypt(unicodedata.normalize("NFKC", password).encode(), salt=salt.encode(),
                         n=16384, r=16, p=1, dklen=64, maxmem=128 * 1024 * 1024)
    return salt + ":" + key.hex()


def verify_password(password, encoded):
    try:
        salt, _ = encoded.split(":")
        return hmac.compare_digest(hash_password(password, salt), encoded)
    except (ValueError, TypeError):
        return False


def member(user_id, conn=None):
    found = rows("SELECT m.*,o.demo FROM member m JOIN organization o ON o.id=m.org WHERE m.id=%s", (user_id,), conn)
    return found[0] if found else None


def token_from_cookie(cookie):
    parsed = SimpleCookie()
    try:
        parsed.load(cookie or "")
        return parsed[COOKIE].value if COOKIE in parsed else ""
    except Exception:
        return ""


def actor(cookie):
    token = token_from_cookie(cookie)
    if not token:
        return None
    found = rows('SELECT "userId" FROM session WHERE token=%s AND "expiresAt">now()', (token,))
    return member(found[0]["userId"]) if found else None


def authorize(a, *roles):
    if not a or a["role"] not in roles:
        raise PermissionError("This account does not have access.")


def create_user(name, email, password, conn):
    user_id = str(uuid4())
    conn.execute('INSERT INTO "user"(id,name,email,"createdAt","updatedAt") VALUES(%s,%s,%s,now(),now())', (user_id, name, email.lower()))
    conn.execute('INSERT INTO account(id,"userId","accountId","providerId",password,"createdAt","updatedAt") VALUES(%s,%s,%s,\'credential\',%s,now(),now())',
                 (str(uuid4()), user_id, user_id, hash_password(password)))
    return {"id": user_id, "name": name, "email": email}


def signin(email, password, portal):
    found = rows('SELECT u.id,a.password FROM "user" u JOIN account a ON a."userId"=u.id WHERE u.email=%s AND a."providerId"=\'credential\'', (email.lower(),))
    # Do the expensive hash even for unknown emails.
    valid = verify_password(password, found[0]["password"] if found else "0" * 32 + ":" + "0" * 128)
    a = member(found[0]["id"]) if found and valid else None
    if not a or (a["role"] == "vendor") != (portal == "vendor"):
        raise PermissionError("Invalid ID.")
    token = secrets.token_urlsafe(32)
    rows('INSERT INTO session(id,"userId",token,"expiresAt","createdAt","updatedAt") VALUES(%s,%s,%s,%s,now(),now()) RETURNING id',
         (str(uuid4()), a["id"], token, datetime.now(timezone.utc) + timedelta(days=7)))
    return token


def signout(cookie):
    rows('DELETE FROM session WHERE token=%s RETURNING id', (token_from_cookie(cookie),))
