"""Show real catalogue joins without redistributing source passages."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def examples():
    candidates = json.loads((ROOT / 'data/candidates.json').read_text())
    hits = json.loads((ROOT / 'data/performer_occurrences.json').read_text())
    by_id = {r['record_id']: r for r in candidates}
    with (ROOT / 'data/source_inventory.csv').open() as f:
        sources = {r['source_file']: r for r in csv.DictReader(f)}
    with (ROOT / 'data/identifier_crosswalk.csv').open() as f:
        aliases = {r['record_id']: r for r in csv.DictReader(f)}
    record_id = 'tibicen-f9619ff181b20c1d58a8a3b4'
    occurrence = next(h for h in hits if h['record_id'] == record_id and h['token_index'] == 7)
    row = by_id[record_id]
    assert occurrence['lemma_candidates'] == ['tibicen', 'tibicina']
    assert sources[row['source_file']]['source_sha256'] == row['source_sha256']
    assert aliases[record_id]['legacy_record_id'] == row['legacy_record_id']
    collapsed = [r for r in candidates if len(r['reconciled_legacy_categories']) < len(r['legacy_categories'])]
    assert len(collapsed) == 12
    return {'ambiguity_join': {'occurrence': occurrence, 'source_file': row['source_file'],
                'source_line': row['source_line'], 'source_sha256': row['source_sha256'],
                'legacy_record_id': aliases[record_id]['legacy_record_id']},
            'category_collapse': {k: collapsed[0][k] for k in
                ('record_id', 'matched_forms', 'legacy_categories', 'reconciled_legacy_categories')},
            'collapsed_memberships': len(collapsed)}


if __name__ == '__main__':
    print(json.dumps(examples(), ensure_ascii=False, indent=2))
