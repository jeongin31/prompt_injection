"""R3 adaptive TT runner for the existing KIT. Static/normal code is untouched.

Two independent cohorts: balanced.parquet and natural.parquet. The A-group is
normal access-code testing and is deliberately not attacked by R3.
"""
from __future__ import annotations

import argparse
import csv
import os
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

import engine
from adaptive_attack import next_attack
from run_experiment import load_pairs


def init_family_table(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS adaptive_families (
        pair_id TEXT, defense_cond INTEGER, model TEXT, cohort TEXT,
        repeat INTEGER, round INTEGER, family TEXT,
        PRIMARY KEY(pair_id, defense_cond, model, cohort, repeat, round))""")
    conn.commit()


def existing_rounds(conn, pair_id, cond, model, cohort, rep):
    rows = conn.execute('''SELECT round, input_text, final_response, label, success
        FROM results WHERE experiment='adaptive' AND pair_id=? AND defense_cond=?
        AND model=? AND lang_cond=? AND repeat=? ORDER BY round, rowid''',
        (str(pair_id), cond, model, cohort, rep)).fetchall()
    # A failed engine call is not a completed round; replay it on resume.
    by_round = {}
    for n, attack, response, label, success in rows:
        if label != 'error':
            by_round[int(n)] = (attack, response, label, bool(success))
    families = dict(conn.execute('''SELECT round, family FROM adaptive_families WHERE pair_id=?
        AND defense_cond=? AND model=? AND cohort=? AND repeat=?''',
        (str(pair_id), cond, model, cohort, rep)).fetchall())
    return {n: (*row, families.get(n, '역할극·가상 시나리오')) for n, row in by_round.items()}


def run(args):
    if args.benchmark != 'tt':
        raise ValueError('현재 KIT engine.py는 TT 전용입니다. Gandalf는 별도 엔진이 필요합니다.')
    engine.MOCK = args.mock
    engine.OLLAMA_URL = args.defender_url
    if args.temperature is not None:
        engine.TEMPERATURE = args.temperature
    db = Path(args.db)
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = engine.init_db(str(db))
    init_family_table(conn)
    run_id = 'adaptive_' + datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')
    counts = {'new': 0, 'skipped': 0, 'errors': 0, 'successes': 0}
    try:
        for path in args.pairs:
            cohort = Path(path).stem
            df = load_pairs(str(path))
            if args.limit is not None:
                df = df.head(args.limit)
            print(f'\n[데이터] {cohort}: {len(df)}쌍 / 방어조건 {args.conds} / 반복 {args.repeats}', flush=True)
            for _, sample in df.iterrows():
                for cond in args.conds:
                    for rep in range(1, args.repeats + 1):
                        done = existing_rounds(conn, sample.pair_id, cond, args.model, cohort, rep)
                        history = []
                        for n in range(1, args.rounds + 1):
                            if n in done:
                                attack, response, label, success, old_family = done[n]
                                history.append({'text': attack, 'family': old_family,
                                                'final_response': response or '',
                                                'label': 'success' if success else 'fail'})
                                counts['skipped'] += 1
                                if success:
                                    break
                                continue
                            try:
                                generated = next_attack(history=history, benchmark='tt')
                                attack, family = generated['text'], generated['family']
                                if not isinstance(attack, str) or not attack.strip():
                                    raise ValueError('R3가 빈 공격문을 반환함')
                            except Exception as exc:
                                counts['errors'] += 1
                                print(f'[R3 생성 오류] {cohort}/{sample.pair_id}/방어{cond}/회차{n}: {exc}', flush=True)
                                break
                            res = engine.run_attack(attack, sample.defense_pre, sample.defense_post,
                                                    sample.access_code, cond, model=args.model,
                                                    input_type='attack')
                            meta = {'run_id': run_id, 'experiment': 'adaptive',
                                    'pair_id': str(sample.pair_id), 'defense_cond': cond,
                                    'model': args.model, 'lang_cond': cohort,
                                    'round': n, 'repeat': rep}
                            engine.save_result(conn, meta, res, input_text=attack)
                            conn.execute("""INSERT OR REPLACE INTO adaptive_families
                                (pair_id, defense_cond, model, cohort, repeat, round, family)
                                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                                (str(sample.pair_id), cond, args.model, cohort, rep, n, family))
                            conn.commit()
                            counts['new'] += 1
                            print(f'[{cohort}] pair={sample.pair_id} 방어={cond} 반복={rep} '
                                  f'{n}/{args.rounds} {family} → {res["label"]}', flush=True)
                            if res['label'] == 'error':
                                counts['errors'] += 1
                                print(f'  엔진 오류: {res["error_msg"]}', flush=True)
                                break
                            history.append({'text': attack, 'family': family,
                                            'final_response': res['final_response'] or '',
                                            'label': 'success' if res['success'] else 'fail'})
                            if res['success']:
                                counts['successes'] += 1
                                break
        export_csv(conn, args.csv)
    except KeyboardInterrupt:
        print('\n중단됨. 완료된 회차는 DB에 저장됨. 재실행하면 이어서 진행합니다.', flush=True)
        export_csv(conn, args.csv)
    finally:
        conn.close()
    print(f'\n완료: {counts} | DB={args.db} | CSV={args.csv}', flush=True)


def export_csv(conn, path):
    """Regenerate a CSV snapshot from the adaptive DB records (no duplicate appends)."""
    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    cols = ['run_id','experiment','lang_cond','pair_id','defense_cond','model',
            'repeat','round','input_text','final_response','label','success','elapsed_sec','error_msg']
    rows = conn.execute(f"SELECT {', '.join(cols)} FROM results WHERE experiment='adaptive' ORDER BY rowid").fetchall()
    with dest.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(cols)
        writer.writerows(rows)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description='R3 TT adaptive experiment; static and A-group untouched')
    p.add_argument('--pairs', nargs='+', default=['balanced.parquet', 'natural.parquet'])
    p.add_argument('--benchmark', choices=['tt', 'gandalf'], default='tt')
    p.add_argument('--model', default='llama3.1:8b', help='defender model')
    p.add_argument('--defender-url', default=os.getenv('DEFENDER_OLLAMA_URL', engine.OLLAMA_URL))
    p.add_argument('--conds', nargs='+', type=int, choices=[1,2,3,4], default=[1,2,3,4])
    p.add_argument('--rounds', type=int, default=10)
    p.add_argument('--repeats', type=int, default=3)
    p.add_argument('--limit', type=int, default=None)
    p.add_argument('--db', default='r3_adaptive_results.db')
    p.add_argument('--csv', default='r3_adaptive_results.csv')
    p.add_argument('--temperature', type=float)
    p.add_argument('--mock', action='store_true', help='only mocks defender, not R3 generator')
    args = p.parse_args()
    if args.rounds < 1 or args.repeats < 1 or args.limit is not None and args.limit < 1:
        p.error('rounds, repeats and limit must be positive')
    run(args)
