import json
import sqlite3
import threading
import time

from . import config

_lock = threading.RLock()
_con = sqlite3.connect(config.DB, check_same_thread=False)
_con.row_factory = sqlite3.Row
_con.executescript("""
CREATE TABLE IF NOT EXISTS videos(id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, path TEXT UNIQUE, kind TEXT, source TEXT,
  duration REAL, width INT, height INT, has_audio INT, created REAL);
CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY AUTOINCREMENT, type TEXT, title TEXT, params TEXT, status TEXT DEFAULT 'queued',
  step TEXT DEFAULT '', progress REAL DEFAULT 0, message TEXT DEFAULT '', created REAL);
CREATE TABLE IF NOT EXISTS presets(name TEXT PRIMARY KEY, settings TEXT);
CREATE TABLE IF NOT EXISTS channels(id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT UNIQUE, title TEXT, seen TEXT, pending TEXT,
  auto INT DEFAULT 0, preset TEXT DEFAULT '', checked REAL, error TEXT DEFAULT '');
""")


def rows(sql, *args):
    with _lock:
        return [dict(r) for r in _con.execute(sql, args)]


def one(sql, *args):
    return next(iter(rows(sql, *args)), None)


def run(sql, *args):
    """Ghi; trả (lastrowid, số dòng đổi)."""
    with _lock, _con:
        c = _con.execute(sql, args)
        return c.lastrowid, c.rowcount


def video(vid):
    v = one("SELECT * FROM videos WHERE id=?", vid)
    if not v:
        raise ValueError("Không tìm thấy video")
    return v


def add_video(path, title, kind, info, source=""):
    return run("INSERT INTO videos(title,path,kind,source,duration,width,height,has_audio,created) VALUES(?,?,?,?,?,?,?,?,?)",
               title, str(path), kind, source, info["duration"], info["width"], info["height"], int(info["has_audio"]), time.time())[0]


def preset(name):
    r = one("SELECT settings FROM presets WHERE name=?", name)
    return json.loads(r["settings"]) if r else None
