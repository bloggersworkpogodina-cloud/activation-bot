import sqlite3
from pathlib import Path
from typing import Optional, Dict, Any, List


class Database:
    def __init__(self, path: str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA journal_mode = WAL")
        self.conn.execute("PRAGMA synchronous = NORMAL")
        self.init()

    def init(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS players (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                full_name TEXT NOT NULL,
                thread_id INTEGER UNIQUE,
                points INTEGER NOT NULL DEFAULT 0,
                level TEXT NOT NULL DEFAULT 'Start',
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                day_number INTEGER,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                points INTEGER NOT NULL DEFAULT 0,
                task_type TEXT NOT NULL DEFAULT 'daily',
                is_active INTEGER NOT NULL DEFAULT 1,
                deadline_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS submissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                task_id INTEGER,
                content_type TEXT,
                content_text TEXT,
                telegram_message_id INTEGER,
                status TEXT NOT NULL DEFAULT 'pending',
                awarded_points INTEGER NOT NULL DEFAULT 0,
                admin_comment TEXT,
                submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                reviewed_at TIMESTAMP,
                FOREIGN KEY(user_id) REFERENCES players(user_id) ON DELETE CASCADE,
                FOREIGN KEY(task_id) REFERENCES tasks(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS point_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                delta INTEGER NOT NULL,
                reason TEXT,
                source_type TEXT NOT NULL DEFAULT 'manual',
                source_id INTEGER,
                total_after INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(user_id) REFERENCES players(user_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS secret_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                points INTEGER NOT NULL,
                text TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'sent',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                completed_at TIMESTAMP,
                FOREIGN KEY(user_id) REFERENCES players(user_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS achievements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                description TEXT,
                image_key TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS player_achievements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                achievement_id INTEGER NOT NULL,
                awarded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, achievement_id),
                FOREIGN KEY(user_id) REFERENCES players(user_id) ON DELETE CASCADE,
                FOREIGN KEY(achievement_id) REFERENCES achievements(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE INDEX IF NOT EXISTS idx_players_points ON players(points DESC);
            CREATE INDEX IF NOT EXISTS idx_submissions_user ON submissions(user_id);
            CREATE INDEX IF NOT EXISTS idx_point_events_user ON point_events(user_id);
            CREATE INDEX IF NOT EXISTS idx_secret_tasks_user ON secret_tasks(user_id);
            """
        )
        self.conn.commit()

    def get_player(self, user_id: int) -> Optional[Dict[str, Any]]:
        row = self.conn.execute("SELECT * FROM players WHERE user_id=?", (user_id,)).fetchone()
        return dict(row) if row else None

    def get_player_by_thread(self, thread_id: int) -> Optional[Dict[str, Any]]:
        row = self.conn.execute("SELECT * FROM players WHERE thread_id=?", (thread_id,)).fetchone()
        return dict(row) if row else None

    def upsert_player(self, user_id: int, username: Optional[str], first_name: Optional[str], full_name: str, thread_id: Optional[int] = None) -> None:
        existing = self.get_player(user_id)
        if existing:
            self.conn.execute(
                """UPDATE players
                   SET username=?, first_name=?, full_name=?,
                       thread_id=COALESCE(?, thread_id), updated_at=CURRENT_TIMESTAMP
                   WHERE user_id=?""",
                (username, first_name, full_name, thread_id, user_id),
            )
        else:
            self.conn.execute(
                "INSERT INTO players(user_id, username, first_name, full_name, thread_id) VALUES(?,?,?,?,?)",
                (user_id, username, first_name, full_name, thread_id),
            )
        self.conn.commit()

    def set_thread(self, user_id: int, thread_id: int) -> None:
        self.conn.execute(
            "UPDATE players SET thread_id=?, updated_at=CURRENT_TIMESTAMP WHERE user_id=?",
            (thread_id, user_id),
        )
        self.conn.commit()

    def add_points(self, user_id: int, delta: int, reason: str = "") -> Dict[str, Any]:
        player = self.get_player(user_id)
        if not player:
            raise ValueError("Player not found")
        new_total = max(0, int(player["points"]) + int(delta))
        applied_delta = new_total - int(player["points"])
        new_level = self.level_for_points(new_total)
        self.conn.execute(
            "UPDATE players SET points=?, level=?, updated_at=CURRENT_TIMESTAMP WHERE user_id=?",
            (new_total, new_level, user_id),
        )
        self.conn.execute(
            "INSERT INTO point_events(user_id, delta, reason, total_after) VALUES(?,?,?,?)",
            (user_id, applied_delta, reason, new_total),
        )
        self.conn.commit()
        return self.get_player(user_id)

    def add_secret_task(self, user_id: int, points: int, text: str) -> None:
        self.conn.execute(
            "INSERT INTO secret_tasks(user_id, points, text) VALUES(?,?,?)",
            (user_id, points, text),
        )
        self.conn.commit()

    def top_players(self, limit: int = 10) -> List[Dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM players WHERE is_active=1 ORDER BY points DESC, created_at ASC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]

    def all_players(self) -> List[Dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM players ORDER BY created_at ASC").fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def level_for_points(points: int) -> str:
        if points >= 500:
            return "Activation Leader"
        if points >= 300:
            return "Scale"
        if points >= 150:
            return "Influence"
        if points >= 50:
            return "Visibility"
        return "Start"
