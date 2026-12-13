"""SQLite persistence for local users, talks, slides, rehearsal runs, and legacy sessions."""
import json
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path

from .analyzers.fillers import DEFAULT_FILLERS
from .analyzers.scoring import build_focus_tips
from .config import DB_PATH, PACE_BAND


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _db(path: Path = DB_PATH) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY,
            created_at TEXT,
            report TEXT
        );

        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL DEFAULT '',
            default_fillers_json TEXT NOT NULL,
            default_pace_min INTEGER NOT NULL DEFAULT 130,
            default_pace_max INTEGER NOT NULL DEFAULT 160,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS talks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            lang TEXT NOT NULL DEFAULT 'en',
            target_duration_s INTEGER NOT NULL DEFAULT 420,
            pace_min INTEGER NOT NULL DEFAULT 130,
            pace_max INTEGER NOT NULL DEFAULT 160,
            script_text TEXT NOT NULL DEFAULT '',
            hotwords_json TEXT NOT NULL DEFAULT '[]',
            fillers_json TEXT NOT NULL DEFAULT '[]',
            deck_filename TEXT,
            deck_size_bytes INTEGER,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS slides (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            talk_id INTEGER NOT NULL REFERENCES talks(id) ON DELETE CASCADE,
            slide_index INTEGER NOT NULL,
            title TEXT NOT NULL,
            planned_duration_s INTEGER NOT NULL DEFAULT 30,
            speaker_notes TEXT NOT NULL DEFAULT '',
            extracted_text TEXT NOT NULL DEFAULT '',
            image_path TEXT
        );

        CREATE TABLE IF NOT EXISTS runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            talk_id INTEGER REFERENCES talks(id) ON DELETE CASCADE,
            user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
            run_number INTEGER NOT NULL DEFAULT 1,
            lang TEXT NOT NULL DEFAULT 'en',
            feedback_level TEXT NOT NULL DEFAULT 'full',
            teleprompter_mode TEXT NOT NULL DEFAULT 'off',
            engine_label TEXT NOT NULL DEFAULT 'Nemotron EN on CPU',
            duration_s REAL NOT NULL DEFAULT 0,
            score INTEGER NOT NULL DEFAULT 0,
            avg_wpm INTEGER NOT NULL DEFAULT 0,
            avg_sps REAL NOT NULL DEFAULT 0,
            filler_count INTEGER NOT NULL DEFAULT 0,
            freeze_count INTEGER NOT NULL DEFAULT 0,
            hesitation_count INTEGER NOT NULL DEFAULT 0,
            coverage_pct INTEGER,
            rtf REAL,
            report_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """
    )
    return con


# --- Legacy compatibility helpers -------------------------------------------

def save(report: dict, path: Path = DB_PATH) -> int:
    with _db(path) as con:
        cur = con.execute(
            "INSERT INTO sessions (created_at, report) VALUES (?, ?)",
            (report["created_at"], json.dumps(report)),
        )
        return int(cur.lastrowid)


def load(session_id: int, path: Path = DB_PATH) -> dict | None:
    with _db(path) as con:
        row = con.execute("SELECT report FROM sessions WHERE id = ?", (session_id,)).fetchone()
    return json.loads(row["report"]) if row else None


# --- Users ------------------------------------------------------------------

def _user_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "default_fillers": json.loads(row["default_fillers_json"]),
        "default_pace_band": [row["default_pace_min"], row["default_pace_max"]],
        "created_at": row["created_at"],
    }


def list_users(path: Path = DB_PATH) -> list[dict]:
    with _db(path) as con:
        rows = con.execute("SELECT * FROM users ORDER BY id ASC").fetchall()
    return [_user_dict(r) for r in rows]


def get_user(user_id: int, path: Path = DB_PATH) -> dict | None:
    with _db(path) as con:
        row = con.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return _user_dict(row) if row else None


def get_user_by_name(name: str, path: Path = DB_PATH) -> dict | None:
    with _db(path) as con:
        row = con.execute("SELECT * FROM users WHERE lower(name) = lower(?)", (name.strip(),)).fetchone()
    return _user_dict(row) if row else None


def create_user(name: str, path: Path = DB_PATH) -> dict:
    now = _now_iso()
    internal_key = f"local-{uuid.uuid4().hex}"
    with _db(path) as con:
        cur = con.execute(
            """
            INSERT INTO users (name, email, password_hash, default_fillers_json, default_pace_min, default_pace_max, created_at)
            VALUES (?, ?, '', ?, ?, ?, ?)
            """,
            (name.strip(), internal_key, json.dumps(DEFAULT_FILLERS), PACE_BAND[0], PACE_BAND[1], now),
        )
        uid = int(cur.lastrowid)
        row = con.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    return _user_dict(row)


def delete_user(user_id: int, path: Path = DB_PATH) -> bool:
    with _db(path) as con:
        cur = con.execute("DELETE FROM users WHERE id = ?", (user_id,))
    return cur.rowcount > 0


def update_user(
    user_id: int,
    *,
    name: str | None = None,
    default_fillers: dict | None = None,
    default_pace_band: list[int] | None = None,
    path: Path = DB_PATH,
) -> dict | None:
    with _db(path) as con:
        row = con.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            return None
        new_name = name.strip() if name is not None and name.strip() else row["name"]
        new_fillers = json.dumps(default_fillers) if default_fillers is not None else row["default_fillers_json"]
        pmin = int(default_pace_band[0]) if default_pace_band else row["default_pace_min"]
        pmax = int(default_pace_band[1]) if default_pace_band else row["default_pace_max"]
        con.execute(
            "UPDATE users SET name = ?, default_fillers_json = ?, default_pace_min = ?, default_pace_max = ? WHERE id = ?",
            (new_name, new_fillers, pmin, pmax, user_id),
        )
        updated = con.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return _user_dict(updated)


# --- Talks & Slides ---------------------------------------------------------

def _slide_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "talk_id": row["talk_id"],
        "slide_index": row["slide_index"],
        "title": row["title"],
        "planned_duration_s": row["planned_duration_s"],
        "speaker_notes": row["speaker_notes"],
        "extracted_text": row["extracted_text"],
        "image_path": row["image_path"],
    }


def _talk_dict(row: sqlite3.Row, slides: list[dict], run_count: int = 0) -> dict:
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "title": row["title"],
        "lang": row["lang"],
        "target_duration_s": row["target_duration_s"],
        "pace_band": [row["pace_min"], row["pace_max"]],
        "script_text": row["script_text"],
        "hotwords": json.loads(row["hotwords_json"]),
        "fillers": json.loads(row["fillers_json"]),
        "deck_filename": row["deck_filename"],
        "deck_size_bytes": row["deck_size_bytes"],
        "slides": slides,
        "run_count": run_count,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_talks(user_id: int, path: Path = DB_PATH) -> list[dict]:
    with _db(path) as con:
        rows = con.execute(
            "SELECT * FROM talks WHERE user_id = ? ORDER BY updated_at DESC, id DESC",
            (user_id,),
        ).fetchall()
        out = []
        for r in rows:
            s_rows = con.execute(
                "SELECT * FROM slides WHERE talk_id = ? ORDER BY slide_index ASC",
                (r["id"],),
            ).fetchall()
            rc = con.execute("SELECT COUNT(*) AS n FROM runs WHERE talk_id = ?", (r["id"],)).fetchone()["n"]
            out.append(_talk_dict(r, [_slide_dict(sr) for sr in s_rows], rc))
    return out


def get_talk(talk_id: int, user_id: int | None = None, path: Path = DB_PATH) -> dict | None:
    with _db(path) as con:
        if user_id is not None:
            row = con.execute("SELECT * FROM talks WHERE id = ? AND user_id = ?", (talk_id, user_id)).fetchone()
        else:
            row = con.execute("SELECT * FROM talks WHERE id = ?", (talk_id,)).fetchone()
        if not row:
            return None
        s_rows = con.execute(
            "SELECT * FROM slides WHERE talk_id = ? ORDER BY slide_index ASC",
            (talk_id,),
        ).fetchall()
        rc = con.execute("SELECT COUNT(*) AS n FROM runs WHERE talk_id = ?", (talk_id,)).fetchone()["n"]
    return _talk_dict(row, [_slide_dict(sr) for sr in s_rows], rc)


def create_talk(
    user_id: int,
    title: str = "Untitled rehearsal",
    *,
    lang: str = "en",
    target_duration_s: int = 420,
    pace_band: list[int] | tuple[int, int] = PACE_BAND,
    script_text: str = "",
    hotwords: list[str] | None = None,
    fillers: list[str] | None = None,
    path: Path = DB_PATH,
) -> dict:
    now = _now_iso()
    use_fillers = fillers if fillers is not None else DEFAULT_FILLERS.get(lang, DEFAULT_FILLERS["en"])
    with _db(path) as con:
        cur = con.execute(
            """
            INSERT INTO talks (
                user_id, title, lang, target_duration_s, pace_min, pace_max,
                script_text, hotwords_json, fillers_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                title.strip() or "Untitled rehearsal",
                lang,
                int(target_duration_s),
                int(pace_band[0]),
                int(pace_band[1]),
                script_text,
                json.dumps(hotwords or []),
                json.dumps(use_fillers),
                now,
                now,
            ),
        )
        tid = int(cur.lastrowid)
    return get_talk(tid, user_id, path=path)  # type: ignore[return-value]


def update_talk(talk_id: int, user_id: int, updates: dict, path: Path = DB_PATH) -> dict | None:
    with _db(path) as con:
        row = con.execute("SELECT * FROM talks WHERE id = ? AND user_id = ?", (talk_id, user_id)).fetchone()
        if not row:
            return None

        title = updates.get("title", row["title"])
        lang = updates.get("lang", row["lang"])
        target_duration_s = int(updates.get("target_duration_s", row["target_duration_s"]))
        pb = updates.get("pace_band")
        pace_min = int(pb[0]) if pb else row["pace_min"]
        pace_max = int(pb[1]) if pb else row["pace_max"]
        script_text = updates.get("script_text", row["script_text"])
        hotwords_json = json.dumps(updates["hotwords"]) if "hotwords" in updates else row["hotwords_json"]
        fillers_json = json.dumps(updates["fillers"]) if "fillers" in updates else row["fillers_json"]
        now = _now_iso()

        con.execute(
            """
            UPDATE talks
               SET title = ?, lang = ?, target_duration_s = ?, pace_min = ?, pace_max = ?,
                   script_text = ?, hotwords_json = ?, fillers_json = ?, updated_at = ?
             WHERE id = ? AND user_id = ?
            """,
            (title, lang, target_duration_s, pace_min, pace_max, script_text, hotwords_json, fillers_json, now, talk_id, user_id),
        )

        # Optional per-slide timing / notes updates
        if "slides" in updates and isinstance(updates["slides"], list):
            for s in updates["slides"]:
                con.execute(
                    """
                    UPDATE slides
                       SET planned_duration_s = COALESCE(?, planned_duration_s),
                           speaker_notes = COALESCE(?, speaker_notes)
                     WHERE talk_id = ? AND slide_index = ?
                    """,
                    (s.get("planned_duration_s"), s.get("speaker_notes"), talk_id, int(s["slide_index"])),
                )

    return get_talk(talk_id, user_id, path=path)


def replace_talk_slides(
    talk_id: int,
    user_id: int,
    slides: list[dict],
    *,
    deck_filename: str | None,
    deck_size_bytes: int | None,
    hotwords: list[str] | None = None,
    path: Path = DB_PATH,
) -> dict | None:
    with _db(path) as con:
        row = con.execute("SELECT * FROM talks WHERE id = ? AND user_id = ?", (talk_id, user_id)).fetchone()
        if not row:
            return None
        con.execute("DELETE FROM slides WHERE talk_id = ?", (talk_id,))
        for s in slides:
            con.execute(
                """
                INSERT INTO slides (talk_id, slide_index, title, planned_duration_s, speaker_notes, extracted_text, image_path)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    talk_id,
                    int(s["slide_index"]),
                    s["title"],
                    int(s.get("planned_duration_s", 30)),
                    s.get("speaker_notes", ""),
                    s.get("extracted_text", ""),
                    s.get("image_path"),
                ),
            )
        hw_json = json.dumps(hotwords) if hotwords is not None else row["hotwords_json"]
        con.execute(
            """
            UPDATE talks
               SET deck_filename = ?, deck_size_bytes = ?, hotwords_json = ?, updated_at = ?
             WHERE id = ? AND user_id = ?
            """,
            (deck_filename, deck_size_bytes, hw_json, _now_iso(), talk_id, user_id),
        )
    return get_talk(talk_id, user_id, path=path)


def delete_talk(talk_id: int, user_id: int, path: Path = DB_PATH) -> bool:
    with _db(path) as con:
        cur = con.execute("DELETE FROM talks WHERE id = ? AND user_id = ?", (talk_id, user_id))
    return cur.rowcount > 0


# --- Runs & Progress --------------------------------------------------------

def next_run_number(talk_id: int | None, user_id: int | None, path: Path = DB_PATH) -> int:
    with _db(path) as con:
        if talk_id is not None:
            row = con.execute("SELECT COALESCE(MAX(run_number), 0) AS m FROM runs WHERE talk_id = ?", (talk_id,)).fetchone()
        elif user_id is not None:
            row = con.execute("SELECT COALESCE(MAX(run_number), 0) AS m FROM runs WHERE user_id = ?", (user_id,)).fetchone()
        else:
            return 1
    return int(row["m"]) + 1


def save_run(
    report: dict,
    *,
    talk_id: int | None = None,
    user_id: int | None = None,
    path: Path = DB_PATH,
) -> int:
    run_number = int(report.get("run_number") or next_run_number(talk_id, user_id, path=path))
    report["run_number"] = run_number
    fillers = report.get("fillers", {})
    pauses = report.get("pauses", {}).get("counts", {})
    tele = report.get("teleprompter") or {}
    cov = tele.get("coverage_pct") if tele.get("enabled") else None

    with _db(path) as con:
        cur = con.execute(
            """
            INSERT INTO runs (
                talk_id, user_id, run_number, lang, feedback_level, teleprompter_mode,
                engine_label, duration_s, score, avg_wpm, avg_sps, filler_count,
                freeze_count, hesitation_count, coverage_pct, rtf, report_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                talk_id,
                user_id,
                run_number,
                report.get("lang", "en"),
                report.get("feedback_level", "full"),
                report.get("teleprompter_mode", "off"),
                report.get("engine_label", "Nemotron EN on CPU"),
                float(report.get("duration", 0)),
                int(report.get("score", 0)),
                int(report.get("avg_wpm", 0)),
                float(report.get("avg_sps", 0)),
                int(fillers.get("total", 0)),
                int(pauses.get("freeze", 0)),
                int(report.get("hesitations", 0)),
                cov,
                report.get("rtf"),
                json.dumps(report),
                report.get("created_at", _now_iso()),
            ),
        )
        run_id = int(cur.lastrowid)
        # Also mirror into legacy sessions table so /api/sessions/{id}.md keeps working
        con.execute(
            "INSERT INTO sessions (created_at, report) VALUES (?, ?)",
            (report.get("created_at", _now_iso()), json.dumps({**report, "id": run_id})),
        )
        if talk_id is not None:
            con.execute("UPDATE talks SET updated_at = ? WHERE id = ?", (_now_iso(), talk_id))
    return run_id


def get_run(run_id: int, user_id: int | None = None, path: Path = DB_PATH) -> dict | None:
    with _db(path) as con:
        if user_id is not None:
            row = con.execute(
                "SELECT * FROM runs WHERE id = ? AND (user_id = ? OR user_id IS NULL)",
                (run_id, user_id),
            ).fetchone()
        else:
            row = con.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    if not row:
        return None
    rep = json.loads(row["report_json"])
    rep["id"] = row["id"]
    rep["talk_id"] = row["talk_id"]
    rep["user_id"] = row["user_id"]
    rep["run_number"] = row["run_number"]
    return rep


def list_runs(
    *,
    user_id: int | None = None,
    talk_id: int | None = None,
    path: Path = DB_PATH,
) -> list[dict]:
    clauses, params = [], []
    if user_id is not None:
        clauses.append("user_id = ?")
        params.append(user_id)
    if talk_id is not None:
        clauses.append("talk_id = ?")
        params.append(talk_id)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with _db(path) as con:
        rows = con.execute(
            f"""
            SELECT id, talk_id, user_id, run_number, lang, feedback_level, teleprompter_mode,
                   engine_label, duration_s, score, avg_wpm, avg_sps, filler_count,
                   freeze_count, hesitation_count, coverage_pct, rtf, created_at
              FROM runs {where}
             ORDER BY created_at DESC, id DESC
            """,
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def delete_run(run_id: int, user_id: int, path: Path = DB_PATH) -> bool:
    with _db(path) as con:
        cur = con.execute("DELETE FROM runs WHERE id = ? AND user_id = ?", (run_id, user_id))
    return cur.rowcount > 0


def get_talk_progress(talk_id: int, user_id: int, path: Path = DB_PATH) -> dict | None:
    talk = get_talk(talk_id, user_id, path=path)
    if not talk:
        return None
    runs_desc = list_runs(user_id=user_id, talk_id=talk_id, path=path)
    runs_asc = list(reversed(runs_desc))

    latest_report = get_run(runs_desc[0]["id"], user_id=user_id, path=path) if runs_desc else None
    focus = (latest_report.get("focus_tips") or build_focus_tips(latest_report)) if latest_report else []

    deltas = None
    if len(runs_asc) >= 1:
        first, last = runs_asc[0], runs_asc[-1]
        filler_pct = (
            round(100 * (last["filler_count"] - first["filler_count"]) / first["filler_count"])
            if first["filler_count"] > 0
            else 0
        )
        cov_delta = (
            (last["coverage_pct"] - first["coverage_pct"])
            if (last["coverage_pct"] is not None and first["coverage_pct"] is not None)
            else None
        )
        deltas = {
            "first_run": first["run_number"],
            "latest_run": last["run_number"],
            "score": {"from": first["score"], "to": last["score"], "diff": last["score"] - first["score"]},
            "fillers": {"from": first["filler_count"], "to": last["filler_count"], "pct": filler_pct},
            "avg_wpm": {
                "from": first["avg_wpm"],
                "to": last["avg_wpm"],
                "in_target": talk["pace_band"][0] <= last["avg_wpm"] <= talk["pace_band"][1],
            },
            "freezes": {"from": first["freeze_count"], "to": last["freeze_count"], "diff": last["freeze_count"] - first["freeze_count"]},
            "coverage": {"from": first["coverage_pct"], "to": last["coverage_pct"], "diff": cov_delta},
            "hesitations": {
                "from": first["hesitation_count"],
                "to": last["hesitation_count"],
                "diff": last["hesitation_count"] - first["hesitation_count"],
            },
        }

    trend = [
        {
            "run_id": r["id"],
            "run_number": r["run_number"],
            "created_at": r["created_at"],
            "score": r["score"],
            "fillers": r["filler_count"],
            "pace": r["avg_wpm"],
            "pauses": r["freeze_count"],
            "coverage": r["coverage_pct"],
        }
        for r in runs_asc
    ]

    return {
        "talk": talk,
        "run_count": len(runs_desc),
        "deltas": deltas,
        "trend": trend,
        "focus_for_next_run": focus,
        "runs": runs_desc,
    }
