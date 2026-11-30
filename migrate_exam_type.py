"""
One-off migration: add exam_type column to the exam table.
Safe to run multiple times (checks if column already exists).
"""
import sqlite3, os

DB_PATH = os.path.join(os.path.dirname(__file__), "proctoring.db")

def migrate():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    # Check if column already exists
    cur.execute("PRAGMA table_info(exam)")
    cols = [row[1] for row in cur.fetchall()]
    if "exam_type" not in cols:
        cur.execute("ALTER TABLE exam ADD COLUMN exam_type VARCHAR(50) DEFAULT 'Internal Assessment'")
        conn.commit()
        print("[OK] exam_type column added to exam table.")
    else:
        print("[SKIP] exam_type column already exists.")
    conn.close()

if __name__ == "__main__":
    migrate()
