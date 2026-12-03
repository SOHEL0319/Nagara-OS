from pathlib import Path
import sqlite3

db_path = Path(r"C:\CivicFix_AI\storage\civicfix.db")
uploads_dir = Path(r"C:\CivicFix_AI\storage\uploads")
annotated_dir = Path(r"C:\CivicFix_AI\storage\annotated")

print(f"DB exists: {db_path.exists()} | Size: {db_path.stat().st_size} bytes")
print(f"Uploads dir exists: {uploads_dir.exists()} | Files: {len(list(uploads_dir.glob('*.*')))}")
print(f"Annotated dir exists: {annotated_dir.exists()} | Files: {len(list(annotated_dir.glob('*.*')))}")

conn = sqlite3.connect(str(db_path))
cursor = conn.cursor()
cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = [row[0] for row in cursor.fetchall()]
print(f"Tables in SQLite DB: {tables}")
assert 'reports' in tables and 'status_history' in tables and 'user_feedback' in tables
cursor.execute("SELECT COUNT(*) FROM reports")
print(f"Total existing reports in DB: {cursor.fetchone()[0]}")
cursor.execute("SELECT COUNT(*) FROM user_feedback")
print(f"Total user feedback in DB: {cursor.fetchone()[0]}")
print("STEP 9 VERIFIED: Database and storage directories are healthy and intact.")
