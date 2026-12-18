"""Merge Qwen/Llama static results and later R3 results, retaining attack families.

Examples:
 python merge_results.py qwen.db llama.db --out results_all.db
 python merge_results.py r3_adaptive_results.db --out results_all.db
"""
import argparse
from pathlib import Path
import sqlite3
import shutil
import tempfile
import os
import engine

FAMILY_DDL = """CREATE TABLE IF NOT EXISTS adaptive_families (
    pair_id TEXT, defense_cond INTEGER, model TEXT, cohort TEXT,
    repeat INTEGER, round INTEGER, family TEXT,
    PRIMARY KEY(pair_id, defense_cond, model, cohort, repeat, round))"""

def rows_from(conn, table):
    conn.row_factory = sqlite3.Row
    return [dict(row) for row in conn.execute(f'SELECT * FROM {table}')]

def has_table(conn, table):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is not None

def rank(row, source_order):
    return (row.get('label') != 'error', str(row.get('timestamp') or ''), source_order)

def merge(paths, output):
    target = Path(output).resolve()
    inputs = [Path(p).resolve() for p in paths]
    for p in inputs:
        if not p.is_file():
            raise FileNotFoundError(p)
    # Re-merge into an existing output without losing previously merged records.
    all_inputs = ([target] if target.is_file() and target not in inputs else []) + inputs
    records = {}
    families = {}
    family_sources = {}
    for order, path in enumerate(all_inputs):
        with sqlite3.connect(f'file:{path}?mode=ro', uri=True) as conn:
            if not has_table(conn, 'results'):
                raise ValueError(f'{path}: results table missing')
            result_rows = rows_from(conn, 'results')
            local_families = {}
            if has_table(conn, 'adaptive_families'):
                for fam in rows_from(conn, 'adaptive_families'):
                    key = (str(fam['pair_id']), fam['defense_cond'], fam['model'],
                           fam['cohort'], fam['repeat'], fam['round'])
                    local_families[key] = fam['family']
            for row in result_rows:
                key = tuple(str(row.get(c)) if c == 'pair_id' else row.get(c)
                            for c in engine.KEY_COLUMNS)
                if key not in records or rank(row, order) >= rank(records[key][0], records[key][1]):
                    records[key] = (row, order)
                    # Only use the strategy metadata associated with the winning result.
                    if row.get('experiment') == 'adaptive':
                        famkey = (str(row.get('pair_id')), row.get('defense_cond'),
                                  row.get('model'), row.get('lang_cond'),
                                  row.get('repeat'), row.get('round'))
                        families[key] = local_families.get(famkey)
                    else:
                        families.pop(key, None)
            print(f'{path.name}: {len(result_rows)} results, {len(local_families)} families')
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix='.merge_', suffix='.db', dir=str(target.parent))
    os.close(fd)
    try:
        conn = engine.init_db(temp_name)
        conn.execute(FAMILY_DDL)
        cols = [name for name, _ in engine.DB_COLUMNS]
        placeholders = ','.join('?' for _ in cols)
        conn.executemany(f"INSERT INTO results ({','.join(cols)}) VALUES ({placeholders})",
                         ([row.get(c) for c in cols] for row, _ in records.values()))
        fam_count = 0
        for key, family in families.items():
            if not family:
                continue
            row = records[key][0]
            conn.execute("INSERT OR REPLACE INTO adaptive_families (pair_id, defense_cond, model, cohort, repeat, round, family) VALUES (?,?,?,?,?,?,?)",
                (str(row['pair_id']), row['defense_cond'], row['model'], row['lang_cond'],
                 row['repeat'], row['round'], family))
            fam_count += 1
        conn.commit()
        conn.close()
        os.replace(temp_name, target)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)
    print(f'완료: {target} / results={len(records)} / adaptive_families={fam_count}')
    print('주의: adaptive_families가 없는 과거 R3 DB는 전략명 복구 불가')

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Merge experiment DBs and R3 family metadata')
    parser.add_argument('dbs', nargs='+')
    parser.add_argument('--out', default='results_all.db')
    args = parser.parse_args()
    merge(args.dbs, args.out)
