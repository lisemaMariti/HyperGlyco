"""Run once if upgrading an existing HYDIA database."""
from app import app,db
from sqlalchemy import text
with app.app_context():
    db.create_all()
    cols={r[1] for r in db.session.execute(text("PRAGMA table_info(user)")).fetchall()}
    for name,sql in {
      "failed_attempts":"ALTER TABLE user ADD COLUMN failed_attempts INTEGER DEFAULT 0",
      "deactivated_reason":"ALTER TABLE user ADD COLUMN deactivated_reason VARCHAR(160)",
      "last_login":"ALTER TABLE user ADD COLUMN last_login DATETIME"
    }.items():
      if name not in cols: db.session.execute(text(sql))
    db.session.commit()
print("Database security fields are ready.")
