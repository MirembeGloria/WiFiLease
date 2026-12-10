import sqlite3
import secrets
import math
from datetime import datetime, timedelta

DATABASE_NAME = "wifilease.db"


def get_connection():
    connection = sqlite3.connect(DATABASE_NAME)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def create_tables():
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Add customer fields to existing databases without deleting old records.
    cursor.execute("PRAGMA table_info(users)")
    user_columns = [column["name"] for column in cursor.fetchall()]

    for column_name in ("full_name", "email", "phone"):
        if column_name not in user_columns:
            cursor.execute(f"ALTER TABLE users ADD COLUMN {column_name} TEXT")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS packages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            package_type TEXT NOT NULL,
            duration_minutes INTEGER,
            data_limit_mb INTEGER,
            price REAL NOT NULL,
            is_active INTEGER DEFAULT 1
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS vouchers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL UNIQUE,
            package_id INTEGER NOT NULL,
            is_used INTEGER DEFAULT 0,
            FOREIGN KEY (package_id) REFERENCES packages(id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            voucher_id INTEGER NOT NULL,
            started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            expires_at TIMESTAMP,
            data_used_mb REAL DEFAULT 0,
            status TEXT DEFAULT 'active',
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (voucher_id) REFERENCES vouchers(id)
        )
    """)

    connection.commit()
    connection.close()


def add_package(name, package_type, duration_minutes, data_limit_mb, price):
    connection = get_connection()
    try:
        connection.execute("""
            INSERT INTO packages (
                name, package_type, duration_minutes, data_limit_mb, price
            )
            VALUES (?, ?, ?, ?, ?)
        """, (name, package_type, duration_minutes, data_limit_mb, price))
        connection.commit()
    finally:
        connection.close()


def get_packages():
    connection = get_connection()
    try:
        return connection.execute("""
            SELECT *
            FROM packages
            ORDER BY id DESC
        """).fetchall()
    finally:
        connection.close()


def generate_voucher(package_id):
    connection = get_connection()
    try:
        package = connection.execute("""
            SELECT id, is_active
            FROM packages
            WHERE id = ?
        """, (package_id,)).fetchone()

        if package is None:
            raise ValueError("The selected package does not exist.")
        if package["is_active"] != 1:
            raise ValueError("This package is not active.")

        # Retry in the extremely unlikely event of a code collision.
        for _ in range(5):
            code = "WIFI-" + secrets.token_hex(3).upper()
            try:
                connection.execute("""
                    INSERT INTO vouchers (code, package_id)
                    VALUES (?, ?)
                """, (code, package_id))
                connection.commit()
                return code
            except sqlite3.IntegrityError:
                connection.rollback()

        raise RuntimeError("Could not create a unique voucher. Please try again.")
    finally:
        connection.close()


def get_vouchers():
    connection = get_connection()
    try:
        return connection.execute("""
            SELECT
                vouchers.id,
                vouchers.code,
                vouchers.is_used,
                packages.name AS package_name,
                packages.price,
                packages.package_type
            FROM vouchers
            JOIN packages ON vouchers.package_id = packages.id
            ORDER BY vouchers.id DESC
        """).fetchall()
    finally:
        connection.close()


def activate_voucher(full_name, username, email, phone, code):
    full_name = str(full_name or "").strip()
    username = str(username or "").strip()
    email = str(email or "").strip()
    phone = str(phone or "").strip()
    code = str(code or "").strip().upper()

    if not all((full_name, username, email, phone, code)):
        return False, "All customer details and the voucher code are required."

    connection = get_connection()
    try:
        # Acquire a write lock before checking and consuming a voucher.
        connection.execute("BEGIN IMMEDIATE")

        voucher = connection.execute("""
            SELECT
                vouchers.id,
                vouchers.is_used,
                packages.package_type,
                packages.duration_minutes,
                packages.is_active
            FROM vouchers
            JOIN packages ON vouchers.package_id = packages.id
            WHERE vouchers.code = ?
        """, (code,)).fetchone()

        if voucher is None:
            connection.rollback()
            return False, "Invalid voucher code."

        if voucher["is_used"] == 1:
            connection.rollback()
            return False, "This voucher has already been used."

        if voucher["is_active"] != 1:
            connection.rollback()
            return False, "This package is no longer available."

        expires_at = None
        if voucher["package_type"] == "time":
            duration = voucher["duration_minutes"]
            if duration is None or duration <= 0:
                connection.rollback()
                return False, "This package has an invalid duration."

            expires_at = (
                datetime.now() + timedelta(minutes=duration)
            ).isoformat(timespec="seconds")

        connection.execute("""
            INSERT INTO users (username, full_name, email, phone)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(username) DO UPDATE SET
                full_name = excluded.full_name,
                email = excluded.email,
                phone = excluded.phone
        """, (username, full_name, email, phone))

        user = connection.execute("""
            SELECT id FROM users WHERE username = ?
        """, (username,)).fetchone()

        connection.execute("""
            UPDATE vouchers
            SET is_used = 1
            WHERE id = ? AND is_used = 0
        """, (voucher["id"],))

        if connection.execute("SELECT changes()").fetchone()[0] != 1:
            connection.rollback()
            return False, "This voucher has already been used."

        connection.execute("""
            INSERT INTO sessions (user_id, voucher_id, expires_at)
            VALUES (?, ?, ?)
        """, (user["id"], voucher["id"], expires_at))

        connection.commit()
        return True, "Voucher activated successfully!"

    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def get_sessions():
    connection = get_connection()
    try:
        return connection.execute("""
            SELECT
                sessions.id,
                users.full_name,
                users.username,
                users.email,
                users.phone,
                vouchers.code,
                packages.name AS package_name,
                packages.package_type,
                packages.duration_minutes,
                packages.data_limit_mb,
                sessions.started_at,
                sessions.expires_at,
                sessions.data_used_mb,
                sessions.status
            FROM sessions
            JOIN users ON sessions.user_id = users.id
            JOIN vouchers ON sessions.voucher_id = vouchers.id
            JOIN packages ON vouchers.package_id = packages.id
            ORDER BY sessions.id DESC
        """).fetchall()
    finally:
        connection.close()


def update_expired_sessions():
    connection = get_connection()
    try:
        now = datetime.now().isoformat(timespec="seconds")
        connection.execute("""
            UPDATE sessions
            SET status = 'expired'
            WHERE status = 'active'
              AND expires_at IS NOT NULL
              AND expires_at <= ?
        """, (now,))
        connection.commit()
    finally:
        connection.close()


def record_data_usage(session_id, amount_mb):
    try:
        amount_mb = float(amount_mb)
    except (TypeError, ValueError):
        return False, "Enter a valid data amount."

    if not math.isfinite(amount_mb) or amount_mb <= 0:
        return False, "Data usage must be greater than zero."

    connection = get_connection()
    try:
        connection.execute("BEGIN IMMEDIATE")

        session = connection.execute("""
            SELECT
                sessions.status,
                sessions.data_used_mb,
                packages.package_type,
                packages.data_limit_mb
            FROM sessions
            JOIN vouchers ON sessions.voucher_id = vouchers.id
            JOIN packages ON vouchers.package_id = packages.id
            WHERE sessions.id = ?
        """, (session_id,)).fetchone()

        if session is None:
            connection.rollback()
            return False, "Session not found."

        if session["status"] != "active":
            connection.rollback()
            return False, "This session is not active."

        if session["package_type"] != "data":
            connection.rollback()
            return False, "This is not a data-based package."

        limit_mb = session["data_limit_mb"]
        if limit_mb is None or limit_mb <= 0:
            connection.rollback()
            return False, "This package has an invalid data limit."

        current_mb = session["data_used_mb"] or 0
        updated_mb = min(current_mb + amount_mb, limit_mb)
        new_status = "expired" if updated_mb >= limit_mb else "active"

        connection.execute("""
            UPDATE sessions
            SET data_used_mb = ?, status = ?
            WHERE id = ?
        """, (updated_mb, new_status, session_id))

        connection.commit()

        if new_status == "expired":
            return True, "Data limit reached. Session expired."
        return True, "Data usage recorded successfully."

    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def get_dashboard_stats():
    connection = get_connection()
    try:
        customers = connection.execute(
            "SELECT COUNT(*) FROM users"
        ).fetchone()[0]

        packages = connection.execute(
            "SELECT COUNT(*) FROM packages WHERE is_active = 1"
        ).fetchone()[0]

        available_vouchers = connection.execute(
            "SELECT COUNT(*) FROM vouchers WHERE is_used = 0"
        ).fetchone()[0]

        active_sessions = connection.execute(
            "SELECT COUNT(*) FROM sessions WHERE status = 'active'"
        ).fetchone()[0]

        return {
            "customers": customers,
            "packages": packages,
            "available_vouchers": available_vouchers,
            "active_sessions": active_sessions,
        }
    finally:
        connection.close()
