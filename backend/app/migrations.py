"""轻量表结构迁移。

SQLite 的 create_all 不会给已存在的表加列；M2 起模型新增列后，
用这里幂等的 ALTER TABLE 语句补齐，保证老数据库平滑升级。
"""
from sqlalchemy import text

from .database import engine

# 表名 -> {列名: DDL}
MISSING_COLUMNS = {
    "media": {
        "process_status": "ALTER TABLE media ADD COLUMN process_status VARCHAR(20) DEFAULT 'ready'",
        "process_error": "ALTER TABLE media ADD COLUMN process_error TEXT",
        "pair_key": "ALTER TABLE media ADD COLUMN pair_key VARCHAR(40)",
        "original_filename": "ALTER TABLE media ADD COLUMN original_filename VARCHAR(200)",
    },
}


def run() -> None:
    with engine.connect() as conn:
        for table, columns in MISSING_COLUMNS.items():
            existing = {row[1] for row in conn.execute(text(f"PRAGMA table_info({table})"))}
            if not existing:
                continue  # 表尚未创建（首次运行由 create_all 建全）
            for name, ddl in columns.items():
                if name not in existing:
                    conn.execute(text(ddl))
        conn.commit()
