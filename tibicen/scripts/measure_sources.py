"""Recompute complete-source exposure and verify all candidate/occurrence positions."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
from catalogue import source_lines, strip_locator

ROOT = Path(__file__).resolve().parents[1]
TOKEN = re.compile(r'[^\W\d_]+', re.UNICODE)


def measure(project):
    with (ROOT / 'data/source_inventory.csv').open() as f:
        sources = list(csv.DictReader(f))
    rows = json.loads((ROOT / 'data/candidates.json').read_text())
    hits = json.loads((ROOT / 'data/performer_occurrences.json').read_text())
    selected = defaultdict(list)
    for row in rows:
        selected[row['source_file']].append(row)
    totals, records, bodies = defaultdict(Counter), [], {}
    for source in sources:
        name = source['source_file']
        data = (project / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == source['source_sha256'], name
        lane = ('accented_vulgate' if name.startswith('vulgate-master/') else
                'tesserae_vulgate' if 'jerome.vulgate.' in name else 'tesserae_non_vulgate')
        lines = [strip_locator(line.strip(), lane)[1] for line in source_lines(data)]
        count = sum(len(TOKEN.findall(line)) for line in lines)
        nonempty = sum(bool(line) for line in lines)
        totals[lane].update(files=1, body_alphabetic_tokens=count, nonempty_bodies=nonempty)
        records.append(dict(source_file=name, source_sha256=source['source_sha256'], source_lane=lane,
                            body_alphabetic_tokens=count, nonempty_bodies=nonempty))
        for row in selected[name]:
            body = lines[row['source_line'] - 1]
            assert hashlib.sha256(body.encode()).hexdigest() == row['body_sha256']
            assert len(TOKEN.findall(body)) == row['body_token_count']
            bodies[row['record_id']] = body
    for hit in hits:
        body = bodies[hit['record_id']]
        assert body[hit['char_start']:hit['char_end']] == hit['surface_form']
        assert TOKEN.findall(body)[hit['token_index'] - 1] == hit['surface_form']
    with (ROOT / 'provenance/source_exposure.csv').open() as f:
        expected = list(csv.DictReader(f))
    assert [{k: str(v) for k, v in r.items()} for r in records] == expected
    result = {'total_body_alphabetic_tokens': sum(x['body_alphabetic_tokens'] for x in totals.values()),
              'by_source_lane': {k: dict(v) for k, v in sorted(totals.items())},
              'source_hashes_verified': len(sources), 'candidate_bodies_verified': len(bodies),
              'occurrence_positions_verified': len(hits)}
    frozen = json.loads((ROOT / 'provenance/source_exposure_summary.json').read_text())
    assert all(frozen[k] == v for k, v in result.items())
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--project', type=Path, required=True)
    print(json.dumps(measure(parser.parse_args().project), indent=2))
