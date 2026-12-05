import os
import time

import aiosqlite

from config import DB_PATH

_db: aiosqlite.Connection | None = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
    id INTEGER PRIMARY KEY, name TEXT, username TEXT,
    lang TEXT DEFAULT 'ru', created INTEGER,
    referrer INTEGER, balance INTEGER DEFAULT 0, ref_earned INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS admins(id INTEGER PRIMARY KEY);
CREATE TABLE IF NOT EXISTS products(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name_ru TEXT, name_en TEXT, desc_ru TEXT, desc_en TEXT,
    price_stars INTEGER, price_usd REAL, active INTEGER DEFAULT 1, photo TEXT);
CREATE TABLE IF NOT EXISTS banned(id INTEGER PRIMARY KEY, created INTEGER);
CREATE TABLE IF NOT EXISTS passes(user_id INTEGER PRIMARY KEY, created INTEGER);
CREATE TABLE IF NOT EXISTS join_requests(user_id INTEGER PRIMARY KEY, created INTEGER);
CREATE TABLE IF NOT EXISTS pending_ref(user_id INTEGER PRIMARY KEY, referrer INTEGER);

CREATE TABLE IF NOT EXISTS orders(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER, product_id INTEGER, method TEXT, amount TEXT,
    status TEXT DEFAULT 'pending', invoice_id TEXT, charge_id TEXT,
    created INTEGER);
"""


async def init():
    global _db
    d = os.path.dirname(DB_PATH)
    if d:
        os.makedirs(d, exist_ok=True)
    _db = await aiosqlite.connect(DB_PATH)
    _db.row_factory = aiosqlite.Row
    await _db.executescript(SCHEMA)
    cols = [r["name"] for r in await many("PRAGMA table_info(products)")]
    if "photo" not in cols:
        await _db.execute("ALTER TABLE products ADD COLUMN photo TEXT")
    ucols = [r["name"] for r in await many("PRAGMA table_info(users)")]
    for col, ddl in (
        ("referrer", "INTEGER"),
        ("balance", "INTEGER DEFAULT 0"),
        ("ref_earned", "INTEGER DEFAULT 0"),
    ):
        if col not in ucols:
            await _db.execute(f"ALTER TABLE users ADD COLUMN {col} {ddl}")
    await _db.commit()


async def one(q, a=()):
    cur = await _db.execute(q, a)
    r = await cur.fetchone()
    await cur.close()
    return dict(r) if r else None


async def many(q, a=()):
    cur = await _db.execute(q, a)
    rows = await cur.fetchall()
    await cur.close()
    return [dict(r) for r in rows]


async def run(q, a=()):
    cur = await _db.execute(q, a)
    await _db.commit()
    lid, n = cur.lastrowid, cur.rowcount
    await cur.close()
    return lid, n


# ---------- users ----------
async def get_user(uid):
    return await one("SELECT * FROM users WHERE id=?", (uid,))


async def upsert_user(u):
    name = u.full_name or ""
    await run(
        "INSERT INTO users(id,name,username,created) VALUES(?,?,?,?) "
        "ON CONFLICT(id) DO UPDATE SET name=excluded.name, username=excluded.username",
        (u.id, name, u.username or "", int(time.time())),
    )


async def set_lang(uid, lang):
    await run("UPDATE users SET lang=? WHERE id=?", (lang, uid))


async def all_user_ids():
    return [
        r["id"]
        for r in await many("SELECT id FROM users WHERE id NOT IN (SELECT id FROM banned)")
    ]


# ---------- settings ----------
async def get_setting(key, default=""):
    r = await one("SELECT value FROM settings WHERE key=?", (key,))
    return r["value"] if r and r["value"] else default


async def set_setting(key, value):
    await run(
        "INSERT INTO settings(key,value) VALUES(?,?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )


# ---------- admins ----------
async def list_admins():
    return [r["id"] for r in await many("SELECT id FROM admins")]


async def add_admin(uid):
    await run("INSERT OR IGNORE INTO admins(id) VALUES(?)", (uid,))


async def remove_admin(uid):
    await run("DELETE FROM admins WHERE id=?", (uid,))


# ---------- products ----------
async def add_product(name_ru, name_en, desc_ru, desc_en, stars, usd, photo=None):
    lid, _ = await run(
        "INSERT INTO products(name_ru,name_en,desc_ru,desc_en,price_stars,price_usd,photo) "
        "VALUES(?,?,?,?,?,?,?)",
        (name_ru, name_en, desc_ru, desc_en, stars, usd, photo),
    )
    return lid


async def set_product_photo(pid, photo):
    await run("UPDATE products SET photo=? WHERE id=?", (photo, pid))


async def list_products(active_only=True):
    q = "SELECT * FROM products"
    if active_only:
        q += " WHERE active=1"
    return await many(q + " ORDER BY id")


async def get_product(pid):
    return await one("SELECT * FROM products WHERE id=?", (pid,))


async def toggle_product(pid):
    await run("UPDATE products SET active=1-active WHERE id=?", (pid,))


# ---------- orders ----------
async def create_order(uid, pid, method, amount):
    lid, _ = await run(
        "INSERT INTO orders(user_id,product_id,method,amount,created) VALUES(?,?,?,?,?)",
        (uid, pid, method, str(amount), int(time.time())),
    )
    return lid


async def get_order(oid):
    return await one("SELECT * FROM orders WHERE id=?", (oid,))


async def update_order(oid, **fields):
    allowed = {"status", "invoice_id", "charge_id"}
    for k, v in fields.items():
        if k in allowed:
            await run(f"UPDATE orders SET {k}=? WHERE id=?", (v, oid))


async def set_paid(oid) -> bool:
    _, n = await run(
        "UPDATE orders SET status='paid' WHERE id=? AND status IN ('pending','review')",
        (oid,),
    )
    return n > 0


async def user_orders(uid, limit=5):
    return await many(
        "SELECT o.*, p.name_ru, p.name_en FROM orders o "
        "LEFT JOIN products p ON p.id=o.product_id "
        "WHERE o.user_id=? ORDER BY o.id DESC LIMIT ?",
        (uid, limit),
    )


async def user_paid_count(uid):
    r = await one(
        "SELECT COUNT(*) c FROM orders WHERE user_id=? AND status IN ('paid','delivered')",
        (uid,),
    )
    return r["c"]


async def orders_by_status(statuses):
    ph = ",".join("?" * len(statuses))
    return await many(
        f"SELECT o.*, p.name_ru FROM orders o LEFT JOIN products p ON p.id=o.product_id "
        f"WHERE o.status IN ({ph}) ORDER BY o.id DESC LIMIT 30",
        tuple(statuses),
    )


async def stats():
    users = (await one("SELECT COUNT(*) c FROM users"))["c"]
    paid = (await one("SELECT COUNT(*) c FROM orders WHERE status IN ('paid','delivered')"))["c"]
    wait = (await one("SELECT COUNT(*) c FROM orders WHERE status IN ('paid','review')"))["c"]
    stars = (await one(
        "SELECT COALESCE(SUM(CAST(amount AS REAL)),0) s FROM orders "
        "WHERE method='stars' AND status IN ('paid','delivered')"))["s"]
    usd = (await one(
        "SELECT COALESCE(SUM(CAST(amount AS REAL)),0) s FROM orders "
        "WHERE method!='stars' AND status IN ('paid','delivered')"))["s"]
    return dict(users=users, paid=paid, wait=wait, stars=int(stars), usd=usd)


# ---------- бан ----------
async def is_banned(uid) -> bool:
    return await one("SELECT 1 x FROM banned WHERE id=?", (uid,)) is not None


async def ban(uid):
    await run("INSERT OR IGNORE INTO banned(id,created) VALUES(?,?)", (uid, int(time.time())))


async def unban(uid):
    await run("DELETE FROM banned WHERE id=?", (uid,))


async def list_banned():
    return await many(
        "SELECT b.id, u.name FROM banned b LEFT JOIN users u ON u.id=b.id "
        "ORDER BY b.created DESC LIMIT 50"
    )


# ---------- обязательная подписка (заявка в канал) ----------
async def add_pass(uid):
    await run("INSERT OR IGNORE INTO passes(user_id,created) VALUES(?,?)", (uid, int(time.time())))


async def has_pass(uid) -> bool:
    return await one("SELECT 1 x FROM passes WHERE user_id=?", (uid,)) is not None


async def add_join_request(uid):
    await run("INSERT OR IGNORE INTO join_requests(user_id,created) VALUES(?,?)", (uid, int(time.time())))


async def has_join_request(uid) -> bool:
    return await one("SELECT 1 x FROM join_requests WHERE user_id=?", (uid,)) is not None


async def count_join_requests() -> int:
    return (await one("SELECT COUNT(*) c FROM join_requests"))["c"]


async def count_passes() -> int:
    return (await one("SELECT COUNT(*) c FROM passes"))["c"]


# ---------- рефералы ----------
BOUGHT = "EXISTS(SELECT 1 FROM orders o WHERE o.user_id=u.id AND o.status IN ('paid','delivered'))"


async def save_pending_ref(uid, ref):
    await run("INSERT OR REPLACE INTO pending_ref(user_id,referrer) VALUES(?,?)", (uid, ref))


async def pop_pending_ref(uid):
    r = await one("SELECT referrer FROM pending_ref WHERE user_id=?", (uid,))
    if r:
        await run("DELETE FROM pending_ref WHERE user_id=?", (uid,))
        return r["referrer"]
    return None


async def bind_referrer(uid, ref) -> bool:
    if not ref or ref == uid:
        return False
    if not await one("SELECT id FROM users WHERE id=?", (ref,)):
        return False
    _, n = await run("UPDATE users SET referrer=? WHERE id=? AND referrer IS NULL", (ref, uid))
    return n > 0


async def ref_count(uid) -> int:
    return (await one("SELECT COUNT(*) c FROM users WHERE referrer=?", (uid,)))["c"]


async def ref_buyers(uid) -> int:
    r = await one(f"SELECT COUNT(*) c FROM users u WHERE u.referrer=? AND {BOUGHT}", (uid,))
    return r["c"]


async def ref_list(uid, limit, offset):
    """Рефералы пользователя; bought=1, если уже есть оплаченная покупка."""
    return await many(
        f"SELECT u.id, u.name, u.username, {BOUGHT} AS bought FROM users u "
        f"WHERE u.referrer=? ORDER BY u.created DESC, u.id DESC LIMIT ? OFFSET ?",
        (uid, limit, offset),
    )


async def referrers_count() -> int:
    r = await one("SELECT COUNT(DISTINCT referrer) c FROM users WHERE referrer IS NOT NULL")
    return r["c"]


async def top_referrers(limit, offset):
    return await many(
        f"SELECT r.id, r.name, r.username, COUNT(u.id) AS cnt, "
        f"SUM(CASE WHEN {BOUGHT} THEN 1 ELSE 0 END) AS buyers "
        f"FROM users u JOIN users r ON r.id=u.referrer "
        f"GROUP BY r.id ORDER BY cnt DESC, r.id LIMIT ? OFFSET ?",
        (limit, offset),
    )


async def refs_totals():
    r = await one(
        f"SELECT COUNT(*) total, COALESCE(SUM(CASE WHEN {BOUGHT} THEN 1 ELSE 0 END),0) buyers "
        f"FROM users u WHERE u.referrer IS NOT NULL"
    )
    return r["total"], r["buyers"]
