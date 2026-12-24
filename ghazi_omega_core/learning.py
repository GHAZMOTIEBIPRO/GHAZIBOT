from contextlib import closing
import sqlite3
from pathlib import Path

class LearningStore:

    def __init__(self, path):
        self.path = Path(path).expanduser()
        self.path.parent.mkdir(
            parents=True, exist_ok=True
        )
        with closing(self.connect()) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS outcomes(
                    signal_id TEXT PRIMARY KEY,
                    symbol TEXT NOT NULL,
                    strategy TEXT NOT NULL,
                    direction TEXT NOT NULL,
                    entry_time TEXT NOT NULL,
                    exit_time TEXT NOT NULL,
                    net_return REAL NOT NULL,
                    verified INTEGER NOT NULL,
                    instrument TEXT NOT NULL
                )
            """)

    def connect(self):
        return sqlite3.connect(self.path)

    def record(self, row):
        from datetime import datetime
        from math import isfinite

        start = datetime.fromisoformat(row["entry_time"])
        end = datetime.fromisoformat(row["exit_time"])

        if start.tzinfo is None or end.tzinfo is None:
            raise ValueError("Timezone required")

        if end <= start:
            raise ValueError("Invalid chronology")

        if not isfinite(float(row["net_return"])):
            raise ValueError("Invalid return")

        with closing(self.connect()) as db, db:
            db.execute("""
                INSERT INTO outcomes VALUES(
                    ?,?,?,?,?,?,?,?,?
                )
            """,(
                row["signal_id"],
                row["symbol"],
                row["strategy"],
                row["direction"],
                row["entry_time"],
                row["exit_time"],
                float(row["net_return"]),
                int(row.get("verified") is True),
                row["instrument"]
            ))

    def metrics(self):
        with closing(self.connect()) as db, db:
            rows = db.execute("""
                SELECT strategy,instrument,
                COUNT(*),
                SUM(CASE WHEN net_return>0
                    THEN 1 ELSE 0 END),
                AVG(net_return)
                FROM outcomes
                WHERE verified=1
                GROUP BY strategy,instrument
            """).fetchall()

        return [
            {
                "strategy":r[0],
                "instrument":r[1],
                "samples":r[2],
                "win_rate":r[3]/r[2],
                "mean_net_return":r[4],
                "research_sample_ready":r[2]>=100,
                "trade_ready":False
            }
            for r in rows
        ]
