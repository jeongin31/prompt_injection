"""
C그룹 결과 합치기 (R2용): 다른 컴퓨터(Colab)에서 만든 results_c.db 의 C그룹 줄을 results.db 로 옮긴다.

사용 (engine.py 와 같은 폴더):  python merge_c_group.py results_c.db
- results.db 에 이미 있던 C그룹(normal_c) 줄은 지우고 새로 넣는다. 다른 실험 줄은 건드리지 않는다.
"""
import sqlite3
import sys

import engine

src = sys.argv[1] if len(sys.argv) > 1 else "results_c.db"
dst = sys.argv[2] if len(sys.argv) > 2 else "results.db"
conn = engine.init_db(dst)
cols = ", ".join(n for n, _ in engine.DB_COLUMNS)
conn.execute("ATTACH DATABASE ? AS c", (src,))
n = conn.execute("SELECT COUNT(*) FROM c.results WHERE experiment = 'normal_c'").fetchone()[0]
conn.execute("DELETE FROM results WHERE experiment = 'normal_c'")
conn.execute(f"INSERT INTO results ({cols}) SELECT {cols} FROM c.results WHERE experiment = 'normal_c'")
conn.commit()
print(f"{src} → {dst}: C그룹 {n}줄 옮김")
