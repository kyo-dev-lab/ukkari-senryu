"""句・いいね・設定を SQLite に保存する。"""
import os
import sqlite3
from contextlib import contextmanager

DB_PATH = os.environ.get("DB_PATH", "senryu.db")


@contextmanager
def _conn():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    finally:
        con.close()


def init_db():
    with _conn() as con:
        con.executescript(
            """
            CREATE TABLE IF NOT EXISTS senryu (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                room TEXT NOT NULL,          -- グループID / トークルームID / ユーザーID
                user_id TEXT,
                author TEXT,
                text TEXT NOT NULL,
                detected INTEGER DEFAULT 0,  -- 1なら会話から自動検出された句
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS votes (
                senryu_id INTEGER NOT NULL,
                user_id TEXT NOT NULL,
                PRIMARY KEY (senryu_id, user_id)
            );
            CREATE TABLE IF NOT EXISTS settings (
                room TEXT PRIMARY KEY,
                detect INTEGER DEFAULT 1
            );
            """
        )


def add_senryu(room, user_id, author, text, detected=False):
    with _conn() as con:
        cur = con.execute(
            "INSERT INTO senryu (room, user_id, author, text, detected) VALUES (?,?,?,?,?)",
            (room, user_id, author, text, int(detected)),
        )
        # 表示用の番号はトークごとの通し番号にする
        return con.execute("SELECT COUNT(*) FROM senryu WHERE room=? AND id<=?",
                           (room, cur.lastrowid)).fetchone()[0]


def _id_from_number(con, room, number):
    row = con.execute("SELECT id FROM senryu WHERE room=? ORDER BY id LIMIT 1 OFFSET ?",
                      (room, number - 1)).fetchone()
    return row["id"] if row else None


def vote(room, number, user_id):
    """いいねする。戻り値: (結果, 句の行)  結果は 'ok' / 'dup' / 'self' / 'none'"""
    with _conn() as con:
        sid = _id_from_number(con, room, number) if number >= 1 else None
        if sid is None:
            return "none", None
        row = con.execute("SELECT * FROM senryu WHERE id=?", (sid,)).fetchone()
        if row["user_id"] == user_id:
            return "self", row
        try:
            con.execute("INSERT INTO votes VALUES (?,?)", (sid, user_id))
        except sqlite3.IntegrityError:
            return "dup", row
        return "ok", row


def ranking(room, limit=5):
    with _conn() as con:
        return con.execute(
            """
            SELECT s.*, COUNT(v.user_id) AS likes,
                   (SELECT COUNT(*) FROM senryu t WHERE t.room=s.room AND t.id<=s.id) AS no
            FROM senryu s LEFT JOIN votes v ON v.senryu_id = s.id
            WHERE s.room=? GROUP BY s.id HAVING likes > 0
            ORDER BY likes DESC, s.id DESC LIMIT ?
            """,
            (room, limit),
        ).fetchall()


def recent(room, limit=5):
    with _conn() as con:
        return con.execute(
            """
            SELECT s.*, (SELECT COUNT(*) FROM votes v WHERE v.senryu_id=s.id) AS likes,
                   (SELECT COUNT(*) FROM senryu t WHERE t.room=s.room AND t.id<=s.id) AS no
            FROM senryu s WHERE s.room=? ORDER BY s.id DESC LIMIT ?
            """,
            (room, limit),
        ).fetchall()


def detect_enabled(room):
    with _conn() as con:
        row = con.execute("SELECT detect FROM settings WHERE room=?", (room,)).fetchone()
        return True if row is None else bool(row["detect"])


def set_detect(room, on):
    with _conn() as con:
        con.execute("INSERT INTO settings (room, detect) VALUES (?,?) "
                    "ON CONFLICT(room) DO UPDATE SET detect=excluded.detect", (room, int(on)))
