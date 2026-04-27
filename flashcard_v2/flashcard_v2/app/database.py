"""
database.py — Flashcard Study App v2 — Full database layer
"""
import sqlite3, os, csv, zipfile
from datetime import datetime, timedelta

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "flashcards.db")


def get_connection():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_connection()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS decks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            description TEXT DEFAULT '',
            tags TEXT DEFAULT '',
            color TEXT DEFAULT '#58a6ff',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS cards (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            deck_id INTEGER NOT NULL,
            question TEXT NOT NULL,
            answer TEXT NOT NULL,
            hint TEXT DEFAULT '',
            image_path TEXT DEFAULT '',
            tags TEXT DEFAULT '',
            easiness REAL DEFAULT 2.5,
            interval INTEGER DEFAULT 1,
            repetitions INTEGER DEFAULT 0,
            times_correct INTEGER DEFAULT 0,
            times_wrong INTEGER DEFAULT 0,
            next_review TEXT DEFAULT CURRENT_TIMESTAMP,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (deck_id) REFERENCES decks(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS study_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            deck_id INTEGER NOT NULL,
            mode TEXT DEFAULT 'due',
            started_at TEXT DEFAULT CURRENT_TIMESTAMP,
            ended_at TEXT,
            cards_studied INTEGER DEFAULT 0,
            correct INTEGER DEFAULT 0,
            FOREIGN KEY (deck_id) REFERENCES decks(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS card_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER NOT NULL,
            card_id INTEGER NOT NULL,
            quality INTEGER NOT NULL,
            time_spent_sec REAL DEFAULT 0,
            answered_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (session_id) REFERENCES study_sessions(id) ON DELETE CASCADE,
            FOREIGN KEY (card_id) REFERENCES cards(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS streak (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            last_study_date TEXT DEFAULT '',
            current_streak INTEGER DEFAULT 0,
            longest_streak INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS daily_progress (
            date TEXT PRIMARY KEY,
            cards_studied INTEGER DEFAULT 0
        );
        INSERT OR IGNORE INTO streak (id) VALUES (1);
    """)
    conn.commit()
    conn.close()


# ── Streak & Daily Progress ───────────────────────────────────────────────────

def update_streak():
    conn = get_connection()
    row = dict(conn.execute("SELECT * FROM streak WHERE id=1").fetchone())
    today = datetime.now().strftime("%Y-%m-%d")
    yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    last, streak, longest = row["last_study_date"], row["current_streak"], row["longest_streak"]
    if last == today:
        conn.close(); return streak
    streak = (streak + 1) if last == yesterday else 1
    longest = max(longest, streak)
    conn.execute("UPDATE streak SET last_study_date=?,current_streak=?,longest_streak=? WHERE id=1",
                 (today, streak, longest))
    conn.commit(); conn.close()
    return streak


def get_streak():
    conn = get_connection()
    row = dict(conn.execute("SELECT * FROM streak WHERE id=1").fetchone())
    conn.close(); return row


def log_daily_progress(count):
    today = datetime.now().strftime("%Y-%m-%d")
    conn = get_connection()
    conn.execute("""INSERT INTO daily_progress (date, cards_studied) VALUES (?,?)
                    ON CONFLICT(date) DO UPDATE SET cards_studied=cards_studied+?""",
                 (today, count, count))
    conn.commit(); conn.close()


def get_daily_progress():
    today = datetime.now().strftime("%Y-%m-%d")
    conn = get_connection()
    row = conn.execute("SELECT cards_studied FROM daily_progress WHERE date=?", (today,)).fetchone()
    conn.close()
    return row["cards_studied"] if row else 0


def get_heatmap_data(days=365):
    conn = get_connection()
    rows = conn.execute(
        "SELECT date, cards_studied FROM daily_progress WHERE date >= date('now', ?) ORDER BY date",
        (f"-{days} days",)
    ).fetchall()
    conn.close()
    return {r["date"]: r["cards_studied"] for r in rows}


def get_forecast(days=14):
    conn = get_connection()
    result = []
    for i in range(days):
        d = (datetime.now() + timedelta(days=i)).strftime("%Y-%m-%d")
        count = conn.execute(
            "SELECT COUNT(*) FROM cards WHERE DATE(next_review) <= ?", (d,)
        ).fetchone()[0]
        result.append((d, count))
    conn.close()
    return result


# ── Decks ─────────────────────────────────────────────────────────────────────

DECK_COLORS = ["#58a6ff","#3fb950","#bc8cff","#ffa657","#f85149","#d29922","#53d8fb","#ff7b72"]


def create_deck(name, description="", tags="", color=None):
    import random
    conn = get_connection()
    try:
        c = color or random.choice(DECK_COLORS)
        conn.execute("INSERT INTO decks (name,description,tags,color) VALUES (?,?,?,?)",
                     (name, description, tags, c))
        conn.commit(); return True, "Deck created."
    except sqlite3.IntegrityError:
        return False, "A deck with that name already exists."
    finally:
        conn.close()


def get_all_decks():
    conn = get_connection()
    rows = conn.execute("""
        SELECT d.*, COUNT(c.id) as card_count
        FROM decks d LEFT JOIN cards c ON c.deck_id=d.id
        GROUP BY d.id ORDER BY d.name
    """).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def delete_deck(deck_id):
    conn = get_connection()
    conn.execute("DELETE FROM decks WHERE id=?", (deck_id,))
    conn.commit(); conn.close()


def rename_deck(deck_id, new_name):
    conn = get_connection()
    try:
        conn.execute("UPDATE decks SET name=? WHERE id=?", (new_name, deck_id))
        conn.commit(); return True, "Renamed."
    except sqlite3.IntegrityError:
        return False, "Name taken."
    finally:
        conn.close()


def update_deck_color(deck_id, color):
    conn = get_connection()
    conn.execute("UPDATE decks SET color=? WHERE id=?", (color, deck_id))
    conn.commit(); conn.close()


def duplicate_deck(deck_id):
    conn = get_connection()
    deck = dict(conn.execute("SELECT * FROM decks WHERE id=?", (deck_id,)).fetchone())
    new_name = deck["name"] + " (copy)"
    i = 1
    while conn.execute("SELECT id FROM decks WHERE name=?", (new_name,)).fetchone():
        new_name = f"{deck['name']} (copy {i})"; i += 1
    conn.execute("INSERT INTO decks (name,description,tags,color) VALUES (?,?,?,?)",
                 (new_name, deck["description"], deck["tags"], deck["color"]))
    new_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    for card in conn.execute("SELECT * FROM cards WHERE deck_id=?", (deck_id,)).fetchall():
        conn.execute("INSERT INTO cards (deck_id,question,answer,hint,image_path,tags) VALUES (?,?,?,?,?,?)",
                     (new_id, card["question"], card["answer"], card["hint"], card["image_path"], card["tags"]))
    conn.commit(); conn.close()
    return new_id


# ── Cards ─────────────────────────────────────────────────────────────────────

def add_card(deck_id, question, answer, hint="", image_path="", tags=""):
    conn = get_connection()
    conn.execute("INSERT INTO cards (deck_id,question,answer,hint,image_path,tags) VALUES (?,?,?,?,?,?)",
                 (deck_id, question, answer, hint, image_path, tags))
    conn.commit(); conn.close()


def get_cards(deck_id, tag_filter=None):
    conn = get_connection()
    if tag_filter:
        rows = conn.execute(
            "SELECT * FROM cards WHERE deck_id=? AND (tags LIKE ? OR tags LIKE ? OR tags=? OR tags LIKE ?) ORDER BY id",
            (deck_id, f"{tag_filter},%", f"%,{tag_filter}", tag_filter, f"%,{tag_filter},%")
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM cards WHERE deck_id=? ORDER BY id", (deck_id,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_due_cards(deck_id, tag_filter=None):
    today = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_connection()
    if tag_filter:
        rows = conn.execute(
            "SELECT * FROM cards WHERE deck_id=? AND next_review<=? AND (tags LIKE ? OR tags LIKE ? OR tags=?) ORDER BY next_review",
            (deck_id, today, f"{tag_filter},%", f"%,{tag_filter}", tag_filter)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM cards WHERE deck_id=? AND next_review<=? ORDER BY next_review",
            (deck_id, today)
        ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_hardest_cards(deck_id, limit=5):
    conn = get_connection()
    rows = conn.execute("""
        SELECT *, (times_wrong*1.0/MAX(times_correct+times_wrong,1)) as wrong_rate
        FROM cards WHERE deck_id=? AND (times_correct+times_wrong)>0
        ORDER BY wrong_rate DESC LIMIT ?
    """, (deck_id, limit)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def search_cards(query):
    conn = get_connection()
    q = f"%{query}%"
    rows = conn.execute("""
        SELECT c.*, d.name as deck_name, d.color as deck_color FROM cards c
        JOIN decks d ON d.id=c.deck_id
        WHERE c.question LIKE ? OR c.answer LIKE ? OR c.tags LIKE ?
        ORDER BY d.name, c.id
    """, (q, q, q)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_deck_tags(deck_id):
    conn = get_connection()
    rows = conn.execute("SELECT tags FROM cards WHERE deck_id=?", (deck_id,)).fetchall()
    conn.close()
    tags = set()
    for r in rows:
        for t in r["tags"].split(","):
            t = t.strip()
            if t: tags.add(t)
    return sorted(tags)


def update_card(card_id, question, answer, hint="", image_path="", tags=""):
    conn = get_connection()
    conn.execute("UPDATE cards SET question=?,answer=?,hint=?,image_path=?,tags=? WHERE id=?",
                 (question, answer, hint, image_path, tags, card_id))
    conn.commit(); conn.close()


def delete_card(card_id):
    conn = get_connection()
    conn.execute("DELETE FROM cards WHERE id=?", (card_id,))
    conn.commit(); conn.close()


def update_card_sm2(card_id, quality):
    conn = get_connection()
    card = dict(conn.execute("SELECT * FROM cards WHERE id=?", (card_id,)).fetchone())
    ef, n, interval = card["easiness"], card["repetitions"], card["interval"]
    if quality >= 3:
        interval = 1 if n == 0 else 6 if n == 1 else round(interval * ef)
        n += 1
    else:
        n, interval = 0, 1
    ef = max(1.3, ef + 0.1 - (5-quality)*(0.08+(5-quality)*0.02))
    next_review = (datetime.now() + timedelta(days=interval)).strftime("%Y-%m-%d %H:%M:%S")
    conn.execute("""UPDATE cards SET easiness=?,interval=?,repetitions=?,next_review=?,
                 times_correct=times_correct+?,times_wrong=times_wrong+? WHERE id=?""",
                 (ef, interval, n, next_review,
                  1 if quality >= 3 else 0, 0 if quality >= 3 else 1, card_id))
    conn.commit(); conn.close()


# ── Sessions ──────────────────────────────────────────────────────────────────

def start_session(deck_id, mode="due"):
    conn = get_connection()
    c = conn.cursor()
    c.execute("INSERT INTO study_sessions (deck_id,mode) VALUES (?,?)", (deck_id, mode))
    sid = c.lastrowid
    conn.commit(); conn.close()
    return sid


def end_session(session_id, cards_studied, correct):
    conn = get_connection()
    conn.execute("""UPDATE study_sessions SET ended_at=CURRENT_TIMESTAMP,
                 cards_studied=?,correct=? WHERE id=?""", (cards_studied, correct, session_id))
    conn.commit(); conn.close()


def log_card_result(session_id, card_id, quality, time_spent=0):
    conn = get_connection()
    conn.execute("INSERT INTO card_results (session_id,card_id,quality,time_spent_sec) VALUES (?,?,?,?)",
                 (session_id, card_id, quality, time_spent))
    conn.commit(); conn.close()


# ── Stats ─────────────────────────────────────────────────────────────────────

def get_deck_stats(deck_id):
    conn = get_connection()
    total_cards = conn.execute("SELECT COUNT(*) FROM cards WHERE deck_id=?", (deck_id,)).fetchone()[0]
    today = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    due_today = conn.execute(
        "SELECT COUNT(*) FROM cards WHERE deck_id=? AND next_review<=?", (deck_id, today)
    ).fetchone()[0]
    sessions = conn.execute("""
        SELECT cards_studied,correct,started_at FROM study_sessions
        WHERE deck_id=? AND ended_at IS NOT NULL ORDER BY started_at DESC LIMIT 30
    """, (deck_id,)).fetchall()
    daily = conn.execute("""
        SELECT DATE(cr.answered_at) as day,
               SUM(CASE WHEN cr.quality>=3 THEN 1 ELSE 0 END) as correct,
               COUNT(*) as total,
               AVG(cr.time_spent_sec) as avg_time
        FROM card_results cr
        JOIN study_sessions ss ON ss.id=cr.session_id
        WHERE ss.deck_id=?
        GROUP BY day ORDER BY day DESC LIMIT 30
    """, (deck_id,)).fetchall()
    conn.close()
    return {"total_cards": total_cards, "due_today": due_today,
            "sessions": [dict(s) for s in sessions], "daily": [dict(d) for d in daily]}


def get_global_stats():
    conn = get_connection()
    total_decks    = conn.execute("SELECT COUNT(*) FROM decks").fetchone()[0]
    total_cards    = conn.execute("SELECT COUNT(*) FROM cards").fetchone()[0]
    total_sessions = conn.execute("SELECT COUNT(*) FROM study_sessions WHERE ended_at IS NOT NULL").fetchone()[0]
    total_studied  = conn.execute("SELECT COALESCE(SUM(cards_studied),0) FROM study_sessions WHERE ended_at IS NOT NULL").fetchone()[0]
    total_correct  = conn.execute("SELECT COALESCE(SUM(correct),0) FROM study_sessions WHERE ended_at IS NOT NULL").fetchone()[0]
    conn.close()
    acc = round(total_correct / total_studied * 100) if total_studied else 0
    return {"total_decks": total_decks, "total_cards": total_cards,
            "total_sessions": total_sessions, "total_studied": total_studied, "accuracy": acc}


# ── Export / Import / Backup ──────────────────────────────────────────────────

def export_deck_csv(deck_id, filepath):
    cards = get_cards(deck_id)
    with open(filepath, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["question","answer","hint","tags"])
        w.writeheader()
        for c in cards:
            w.writerow({"question":c["question"],"answer":c["answer"],
                        "hint":c.get("hint",""),"tags":c["tags"]})


def import_deck_csv(deck_id, filepath):
    count = 0
    with open(filepath, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            q = row.get("question","").strip()
            a = row.get("answer","").strip()
            if q and a:
                add_card(deck_id, q, a, row.get("hint","").strip(), tags=row.get("tags","").strip())
                count += 1
    return count


def export_report(deck_id, filepath):
    decks = {d["id"]: d for d in get_all_decks()}
    deck = decks.get(deck_id, {})
    stats = get_deck_stats(deck_id)
    hardest = get_hardest_cards(deck_id, 10)
    lines = [
        f"Study Report — {deck.get('name','Unknown')}",
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        "="*50,
        f"Total cards:  {stats['total_cards']}",
        f"Due today:    {stats['due_today']}",
        f"Sessions:     {len(stats['sessions'])}",
        "", "Recent Sessions:",
    ]
    for s in stats["sessions"][:5]:
        acc = round(s["correct"]/s["cards_studied"]*100) if s["cards_studied"] else 0
        lines.append(f"  {s['started_at'][:10]} — {s['cards_studied']} cards, {acc}% accuracy")
    lines += ["", "Hardest Cards:"]
    for c in hardest:
        total = c["times_correct"] + c["times_wrong"]
        wr = round(c["times_wrong"]/max(total,1)*100)
        lines.append(f"  [{wr}% wrong] {c['question'][:70]}")
    with open(filepath, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def backup_database(filepath):
    src = os.path.join(os.path.dirname(__file__), "..", "data", "flashcards.db")
    with zipfile.ZipFile(filepath, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(src, "flashcards.db")


def restore_database(filepath):
    dest_dir = os.path.join(os.path.dirname(__file__), "..", "data")
    with zipfile.ZipFile(filepath, "r") as zf:
        zf.extract("flashcards.db", dest_dir)
