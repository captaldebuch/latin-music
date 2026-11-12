"""Check package checksums, schema, CSV/JSON parity and relational integrity."""
import csv
import hashlib
import json
from pathlib import Path
import jsonschema

ROOT = Path(__file__).resolve().parents[1]


def verify():
    sums = json.loads((ROOT / 'SHA256SUMS.json').read_text())
    for name, expected in sums.items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected, name
    rows = json.loads((ROOT / 'data/candidates.json').read_text())
    hits = json.loads((ROOT / 'data/performer_occurrences.json').read_text())
    lex = json.loads((ROOT / 'data/performer_lexicon.json').read_text())
    jsonschema.validate(rows, json.loads((ROOT / 'schemas/candidates.schema.json').read_text()))
    for stem, data in [('candidates', rows), ('performer_occurrences', hits)]:
        with (ROOT / f'data/{stem}.csv').open(newline='') as f:
            table = list(csv.DictReader(f))
        assert len(table) == len(data)
        for original, record in zip(data, table):
            assert set(original) == set(record)
            for key, value in original.items():
                if isinstance(value, list):
                    assert json.loads(record[key]) == value, (stem, key)
                else:
                    assert record[key] == ('' if value is None else str(value)), (stem, key)
    ids = {r['record_id'] for r in rows}
    assert len(ids) == len(rows) == 2755
    assert len(hits) == 556
    assert len({(h['record_id'], h['token_index']) for h in hits}) == 556
    assert {h['record_id'] for h in hits} <= ids
    assert len(lex['entries']) == 27
    assert 'psalmoedus' not in {e['lemma'] for e in lex['entries']}
    assert sum(len(h['lemma_candidates']) > 1 for h in hits) == 15
    with (ROOT / 'data/source_inventory.csv').open() as f:
        sources = {r['source_file']: r for r in csv.DictReader(f)}
    assert len(sources) == 748
    assert all('BrRoman' not in name for name in sources)
    assert all(sources[r['source_file']]['source_sha256'] == r['source_sha256'] for r in rows)
    with (ROOT / 'data/identifier_crosswalk.csv').open() as f:
        aliases = list(csv.DictReader(f))
    assert {r['record_id'] for r in aliases} == ids
    assert len({r['legacy_record_id'] for r in aliases}) == 2755
    with (ROOT / 'provenance/version_crosswalk.csv').open(newline='') as f:
        history = list(csv.DictReader(f))
    assert len(history) == len({r['record_id'] for r in history}) == 2889
    retained = {r['record_id'] for r in history if r['status'] == 'retained'}
    excluded = {r['record_id'] for r in history if r['status'] == 'excluded'}
    assert retained == ids and len(excluded) == 134 and not ids & excluded
    assert retained | excluded == {r['record_id'] for r in history}
    sample = json.loads((ROOT / 'data/annotation_sample_manifest.json').read_text())
    selected = set(sample['record_ids'])
    assert len(sample['record_ids']) == len(selected) == 100 and selected <= ids
    change = json.loads((ROOT / 'provenance/sample_comparison.json').read_text())
    common, removed, added = (set(change[k]) for k in ('retained_ids', 'removed_ids', 'added_ids'))
    assert (len(common), len(removed), len(added)) == (95, 5, 5)
    assert not (common & removed or common & added or removed & added)
    assert common | added == selected
    return {'checksummed_files': len(sums), 'candidates': len(rows), 'occurrences': len(hits),
            'active_entries': len(lex['entries']), 'sources': len(sources),
            'historical_exclusions': len(excluded), 'unannotated_sample': len(selected),
            'all_checks_passed': True}


if __name__ == '__main__':
    print(json.dumps(verify(), indent=2))
