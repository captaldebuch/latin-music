"""Build a source-located catalogue without publishing source passages.

The original extraction is replayed unchanged. Semantic decisions are separate
from lexical classifications and are never manufactured by this builder.
"""

import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import importlib.util
import io
import json
from pathlib import Path
import re
import shutil
import unicodedata
from urllib.parse import quote
from zipfile import ZipFile

VERSION = '0.4.0'
DATASET = Path(__file__).resolve().parents[1]
RELEASE = DATASET.parent
CORRECTIONS = {
    'tubis': 'trumpet/horn', 'tubæ': 'trumpet/horn',
    'tubicines': 'trumpet/horn', 'tubicinesque': 'trumpet/horn',
    'tubicinem': 'trumpet/horn', 'tubicinis': 'trumpet/horn',
    'tubicine': 'trumpet/horn', 'tubicinum': 'trumpet/horn',
    'choris': 'dance/gesture', 'saltavit': 'dance/gesture',
    'saltabat': 'dance/gesture', 'saltavisse': 'dance/gesture',
    'mimum': 'vocal/performance',
}
REPOSITORIES = {
    'lat_text_tesserae-master': 'https://github.com/cltk/lat_text_tesserae',
}
EXPECTED_COMMITS = {
    'lat_text_tesserae-master': '61a14f04966bf8c52185dbe8dd1bdc39f8adc38c',
}


def digest(data):
    return sha256(data).hexdigest()


def source_lines(data):
    # Match the extractor's universal-newline file iteration, not str.splitlines
    # (which also splits form feeds and Unicode separators inside source lines).
    return io.TextIOWrapper(io.BytesIO(data), encoding='utf-8', newline=None).readlines()


def dump(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def write_csv(path, rows, fields=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields or list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v
                             for k, v in row.items()})


def fold(text):
    return ''.join(c for c in unicodedata.normalize('NFD', text.lower().replace('æ', 'ae').replace('œ', 'oe'))
                   if not unicodedata.combining(c))


def strip_locator(line, lane):
    if lane == 'accented_vulgate':
        parts = line.split('\t', 3)
        if len(parts) == 4 and parts[1].isdigit() and parts[2].isdigit():
            return ':'.join(parts[:3]), parts[3], 'book_chapter_verse'
    match = re.match(r'^\s*<([^>]+)>\s*(.*)$', line)
    if match:
        return match[1], match[2], 'upstream_text_label'
    return '', line, 'file_line_only'


def lexical_domains(form):
    """Non-exclusive lexical domains, not disambiguated instrument identities."""
    w = fold(form)
    labels = set()
    if any(s in w for s in ('tub', 'buccin', 'cornu', 'lituu')):
        labels.add('aerophone_vocabulary')
    if any(s in w for s in ('cithar', 'lyr', 'psalter', 'sambuc', 'testud', 'psaltr')):
        labels.add('string_vocabulary')
    if any(s in w for s in ('fistul', 'tibia', 'tibic')):
        labels.add('pipe_vocabulary')
    if any(s in w for s in ('tympan', 'cymbal', 'sistr', 'tintinnabul', 'campana')):
        labels.add('percussion_bell_vocabulary')
    if 'organ' in w:
        labels.add('organon_vocabulary_ambiguous')
    if any(s in w for s in ('cant', 'cecin', 'cinebat', 'psall', 'jubil', 'concin', 'modul')):
        labels.add('vocalization_modulation_vocabulary')
    if any(s in w for s in ('cantor', 'cantrix', 'tibic', 'tubic', 'citharoed', 'citharist', 'histr', 'mim', 'psaltr')):
        labels.add('performance_agent_vocabulary')
    if any(s in w for s in ('resona', 'sona', 'pulsa')):
        labels.add('sound_action_vocabulary_ambiguous')
    if any(s in w for s in ('salt', 'tripudi', 'gesticul')):
        labels.add('dance_gesture_vocabulary')
    if any(s in w for s in ('choris', 'choros', 'chorea')):
        labels.add('chorus_dance_vocabulary_ambiguous')
    return sorted(labels or {'unclassified'})


def flags(forms, token_count):
    joined = ' '.join(fold(w) for w in forms)
    result = [name for needle, name in [
        ('cornu', 'cornu_polysemy'), ('tibia', 'tibia_polysemy'),
        ('fistul', 'fistula_polysemy'), ('testud', 'testudo_polysemy'),
        ('organ', 'organon_not_necessarily_keyboard'), ('chor', 'chorus_dance_ambiguity'),
        ('son', 'sound_not_necessarily_music'), ('puls', 'striking_not_necessarily_music'),
    ] if needle in joined]
    if token_count > 250:
        result.append('long_retrieval_unit')
    return sorted(result)


def load_extractor(project):
    path = project / 'scripts/extract_music.py'
    if not path.exists():
        path = DATASET / 'scripts/legacy_extract_music.py'
    spec = importlib.util.spec_from_file_location('legacy_extractor', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def legacy_scene_keys(rows):
    categories = {
        'trumpet/horn': ['tuba', 'tubis', 'tubas', 'tubæ', 'buccin', 'cornu', 'lituu'],
        'lyre/string': ['cithar', 'lyra', 'lyre', 'lyris', 'psalter', 'organ', 'sambuc', 'testud', 'fides'],
        'pipe/flute': ['fistul', 'tibia', 'tibic'],
        'percussion': ['tympan', 'cymbal', 'sistr', 'tintinnabul', 'campana'],
        'vocal/performance': ['cant', 'caner', 'psall', 'sona', 'resona', 'concin', 'pulsa', 'flect', 'modul', 'jubil', 'music', 'cantor', 'cantrix'],
    }
    keys = set()
    for row in rows:
        found = set()
        for form in row['mentions']:
            for category, stems in categories.items():
                if any(stem in form for stem in stems):
                    found.add(category)
                    break
        if len(found) > 1:
            keys.add((row['file'], row['line']))
    return keys


def verify_sources(project):
    records = []
    commits = {}
    for folder, repository in REPOSITORIES.items():
        archive_path = project / (folder + '.zip')
        archive_hash = digest(archive_path.read_bytes())
        with ZipFile(archive_path) as archive:
            commit = archive.comment.decode('ascii').strip()
            assert re.fullmatch('[a-f0-9]{40}', commit), 'Missing archive commit'
            assert commit == EXPECTED_COMMITS[folder], 'Unexpected source revision'
            commits[folder] = commit
            names = set(archive.namelist())
            roots = {name.split('/')[0] for name in names if '/' in name}
            assert len(roots) == 1, 'Expected one GitHub archive root'
            archive_root = roots.pop()
            def archived(relative):
                return archive_root + '/' + relative.split('/', 1)[1]
            selected = sorted((project / folder / 'texts').glob('*.tess')) if 'tesserae' in folder else [project / folder / 'vulgate_with_accents.txt']
            expected = {folder + '/' + name.split('/', 1)[1] for name in names if name.startswith(archive_root + '/texts/') and name.endswith('.tess')}
            assert {path.relative_to(project).as_posix() for path in selected} == expected, 'Missing or extra source files'
            for path in selected:
                relative = path.relative_to(project).as_posix()
                assert archived(relative) in names, relative
                data = path.read_bytes()
                assert data == archive.read(archived(relative)), 'Local source differs from archived source: ' + relative
                lines = source_lines(data)
                nonempty = sum(bool(line.strip()) for line in lines)
                records.append({
                    'source_file': relative, 'source_sha256': digest(data),
                    'source_bytes': len(data), 'physical_lines': len(lines),
                    'nonempty_lines': nonempty, 'archive_sha256': archive_hash,
                    'upstream_commit': commit, 'commit_evidence': 'local_github_zip_comment_and_byte_match',
                    'repository': repository,
                    'source_url': repository + '/blob/' + commit + '/' + quote(path.relative_to(project / folder).as_posix(), safe='/'),
                })
            if 'tesserae' in folder:
                metadata = folder + '/texts/metadata/metadata.json'
                assert (project / metadata).read_bytes() == archive.read(archived(metadata))
    return records, commits


def sample_stratified(rows, total=100, seed='LatinMusic-2026-09-10-audit-v1'):
    strata = defaultdict(list)
    for row in rows:
        strata[row['source_lane']].append(row)
    allocation = {key: int(total * len(values) / len(rows)) for key, values in strata.items()}
    left = total - sum(allocation.values())
    order = sorted(strata, key=lambda key: (-(total * len(strata[key]) / len(rows) - allocation[key]), key))
    for key in order[:left]:
        allocation[key] += 1
    selected = []
    for key in sorted(strata):
        ranked = sorted(strata[key], key=lambda row: digest((seed + row.get('legacy_record_id', row['record_id'])).encode()))
        for row in ranked[:allocation[key]]:
            selected.append(dict(row, sampling_stratum_N=len(strata[key]), sampling_stratum_n=allocation[key],
                                 inclusion_probability=allocation[key] / len(strata[key])))
    return selected, allocation


def within_scope(rows, source_map):
    """Restrict historical exports to exactly the verified source inventory."""
    return [row for row in rows if row['file'] in source_map]


def build(project, output=DATASET, private=RELEASE / 'private_review'):
    (output / 'scripts').mkdir(parents=True, exist_ok=True)
    source_records, commits = verify_sources(project)
    source_map = {r['source_file']: r for r in source_records}
    metadata_path = project / 'lat_text_tesserae-master/texts/metadata/metadata.json'
    metadata = json.loads(metadata_path.read_text())
    legacy = load_extractor(project)
    replayed = []
    lines_by_file = {}
    for source in source_records:
        path = project / source['source_file']
        lines_by_file[source['source_file']] = source_lines(path.read_bytes())
        for row in legacy.extract_mentions(str(path), legacy.MUSICAL_STEMS):
            row['file'] = source['source_file']
            replayed.append(row)
    old_path = project / 'musical_mentions.json'
    historical_rows = json.loads(old_path.read_text()) if old_path.exists() else replayed
    old_rows = within_scope(historical_rows, source_map)
    scene_keys = legacy_scene_keys(old_rows)
    scenes_path = project / 'musical_scenes.json'
    if scenes_path.exists():
        assert scene_keys == {(r['file'], r['line']) for r in within_scope(json.loads(scenes_path.read_text()), source_map)}
    old_map = {(r['file'], r['line']): r for r in old_rows}
    replay_map = {(r['file'], r['line']): r for r in replayed}
    assert len(old_map) == len(old_rows)
    replay_report = {
        'legacy_rows': len(old_rows), 'rerun_rows': len(replayed),
        'historical_rows_outside_scope': len(historical_rows) - len(old_rows),
        'scope': 'all_748_tesserae_files_in_pinned_snapshot_including_79_vulgate_files',
        'new_keys': len(replay_map.keys() - old_map.keys()),
        'missing_keys': len(old_map.keys() - replay_map.keys()),
        'changed_forms': sum(set(old_map[k]['mentions']) != set(replay_map[k]['mentions']) for k in old_map.keys() & replay_map.keys()),
        'changed_text': sum(old_map[k]['text'] != replay_map[k]['text'] for k in old_map.keys() & replay_map.keys()),
        'extractor_sha256': digest(Path(legacy.__file__).read_bytes()),
        'comparison_basis': 'original_json_export' if old_path.exists() else 'source_reconstruction_no_original_json_supplied',
    }
    assert not any(replay_report[k] for k in ('new_keys', 'missing_keys', 'changed_forms', 'changed_text')), replay_report
    rows, private_rows, changes = [], [], []
    for old in sorted(old_rows, key=lambda r: (r['file'], r['line'])):
        source = source_map[old['file']]
        lane = 'accented_vulgate' if old['file'].startswith('vulgate-master/') else ('tesserae_vulgate' if 'jerome.vulgate.' in old['file'] else 'tesserae_non_vulgate')
        line = lines_by_file[old['file']][old['line'] - 1].strip()
        assert line == old['text'], (old['file'], old['line'])
        locator, body, locator_type = strip_locator(line, lane)
        identity = digest((old['file'] + '\n' + str(old['line']) + '\n' + source['source_sha256']).encode())[:24]
        record_id = 'tibicen-' + identity
        forms = sorted(set(old['mentions']))
        before = sorted(set(old['categories']))
        corrected = sorted({CORRECTIONS.get(w, legacy.classify_mention(w)) for w in forms})
        domains = sorted({d for form in forms for d in lexical_domains(form)})
        token_count = len(re.findall(r"[^\W\d_]+", body, re.UNICODE))
        meta = metadata.get(Path(old['file']).name, {})
        filename = Path(old['file']).stem
        normalized_body = ' '.join(re.findall(r'[^\W\d_]+', fold(body), re.UNICODE))
        row = {
            'record_id': record_id, 'legacy_record_id': 'latinmusic-' + identity, 'source_lane': lane,
            'source_file': old['file'], 'source_sha256': source['source_sha256'],
            'upstream_commit': source['upstream_commit'],
            'source_url': source['source_url'] + '#L' + str(old['line']),
            'source_line': old['line'], 'source_locator': locator, 'locator_type': locator_type,
            'author_key': filename.split('.')[0] if lane != 'accented_vulgate' else 'vulgate',
            'work_key': re.sub(r'\.part\..*', '', filename) if lane != 'accented_vulgate' else 'vulgate',
            'metadata_date_raw': meta.get('date', ''), 'metadata_mode_raw': meta.get('mode', ''),
            'metadata_status': 'upstream_assertion_not_historical_validation' if meta else 'not_supplied',
            'matched_forms': forms, 'legacy_categories': before,
            'reconciled_legacy_categories': corrected, 'lexical_domains': domains,
            'category_repair_applied': before != corrected,
            'body_token_count': token_count, 'body_sha256': digest(body.encode()),
            'normalized_text_group': digest(normalized_body.encode()),
            'legacy_multicategory_candidate': (old['file'], old['line']) in scene_keys,
            'review_flags': flags(forms, token_count),
            'semantic_validation_status': 'not_human_annotated',
            'musical_relevance': None, 'representation_mode': None,
            'performance_setting': None, 'performer_role': None,
            'narrative_function': None, 'authority_relation': None,
            'human_annotator': None, 'human_annotation_date': None,
            'payload_policy': 'source_text_excluded_catalogue_only',
        }
        rows.append(row)
        private_rows.append(dict(row, source_text=line, context=old['context']))
        if before != corrected:
            changes.append({'record_id': record_id, 'before': before, 'after': corrected, 'matched_forms': forms})

    groups = defaultdict(list)
    for row in rows:
        groups[row['normalized_text_group']].append(row['record_id'])
    duplicate_groups = {key: ids for key, ids in groups.items() if len(ids) > 1}
    source_counts = Counter(r['source_file'] for r in rows)
    for source in source_records:
        source['candidate_rows'] = source_counts[source['source_file']]
        source['file_contains_candidates'] = bool(source['candidate_rows'])
    memberships = Counter(d for r in rows for d in r['lexical_domains'])
    metrics = {
        'version': VERSION, 'candidate_records': len(rows), 'source_files_scanned': len(source_records),
        'source_files_with_candidates': len(source_counts),
        'source_files_without_candidates': len(source_records) - len(source_counts),
        'matched_form_memberships': sum(len(r['matched_forms']) for r in rows),
        'distinct_matched_forms': len({f for r in rows for f in r['matched_forms']}),
        'legacy_multicategory_candidates': len(scene_keys),
        'category_repaired_rows': len(changes),
        'source_lanes': dict(sorted(Counter(r['source_lane'] for r in rows).items())),
        'lexical_domain_memberships': dict(sorted(memberships.items())),
        'legacy_category_memberships': dict(sorted(Counter(c for r in rows for c in r['legacy_categories']).items())),
        'reconciled_category_memberships': dict(sorted(Counter(c for r in rows for c in r['reconciled_legacy_categories']).items())),
        'locator_types': dict(sorted(Counter(r['locator_type'] for r in rows).items())),
        'long_units_over_250_tokens': sum(r['body_token_count'] > 250 for r in rows),
        'max_body_tokens': max(r['body_token_count'] for r in rows),
        'exact_normalized_text_duplicate_groups': len(duplicate_groups),
        'records_in_duplicate_groups': sum(map(len, duplicate_groups.values())),
        'human_validated_records': 0, 'precision': None, 'recall': None,
        'source_bytes_verified_against_zip': sum(r['source_bytes'] for r in source_records),
        'upstream_commits': commits, 'metadata_sha256': digest(metadata_path.read_bytes()),
    }
    dump(output / 'data/candidates.json', rows)
    write_csv(output / 'data/candidates.csv', rows)
    write_csv(output / 'data/identifier_crosswalk.csv', [
        {k: row[k] for k in ('record_id', 'legacy_record_id', 'source_file', 'source_line', 'source_sha256')}
        for row in rows])
    write_csv(output / 'data/source_inventory.csv', source_records)
    dump(output / 'data/category_changes.json', changes)
    dump(output / 'data/exact_normalized_text_groups.json', duplicate_groups)
    dump(output / 'provenance/metrics.json', metrics)
    dump(output / 'provenance/extraction_replay.json', replay_report)
    dump(output / 'provenance/source_commits.json', commits)
    dump(output / 'data/lexical_scheme.json', {'version': VERSION, 'domain_semantics': 'lexical_suggestions_not_disambiguated_labels', 'legacy_13_form_repairs': CORRECTIONS})
    dump(output / 'provenance/legacy_input_hashes.json', {name: digest((project / name).read_bytes()) for name in ('musical_mentions.json', 'musical_scenes.json', 'scripts/extract_music.py') if (project / name).exists()})
    dump(private / 'candidates_with_context_DO_NOT_DEPOSIT.json', private_rows)
    selected, allocation = sample_stratified(rows)
    private_map = {r['record_id']: r for r in private_rows}
    audit_rows = []
    for row in selected:
        audit_rows.append({key: row[key] for key in ('record_id', 'source_lane', 'source_url', 'source_locator', 'sampling_stratum_N', 'sampling_stratum_n', 'inclusion_probability')})
        audit_rows[-1].update(source_text=private_map[row['record_id']]['source_text'], context=private_map[row['record_id']]['context'],
                             musical_relevance='', representation_mode='', performance_setting='', performer_role='',
                             narrative_function='', authority_relation='', evidence_locator='', annotation_notes='', annotator='', annotation_date='')
    sample_path = private / 'ANNOTATION_100_BLINDED.csv'
    if not sample_path.exists():
        write_csv(sample_path, audit_rows)
    dump(output / 'data/annotation_sample_manifest.json', {
        'size': len(selected), 'seed': 'LatinMusic-2026-09-10-audit-v1',
        'method': 'proportional_source_lane_stratification_largest_remainder_sha256_ranking',
        'allocation': allocation, 'record_ids': [r['record_id'] for r in selected],
        'status': 'selected_not_annotated', 'machine_labels_hidden_in_private_annotation_csv': True,
    })
    schema = {
        '$schema': 'https://json-schema.org/draft/2020-12/schema', 'title': 'TIBICEN candidate catalogue',
        'type': 'array', 'items': {'type': 'object', 'additionalProperties': False, 'required': list(rows[0]),
        'properties': {k: {'type': 'null'} if v is None else {'type': 'boolean'} if isinstance(v, bool) else
                       {'type': 'integer'} if isinstance(v, int) else {'type': 'array', 'items': {'type': 'string'}} if isinstance(v, list)
                       else {'type': 'string'} for k, v in rows[0].items()}},
    }
    schema['description'] = 'Release-candidate snapshot: human fields are explicitly null. A validated release needs a versioned schema change.'
    dump(output / 'schemas/candidates.schema.json', schema)
    if Path(legacy.__file__).resolve() != (output / 'scripts/legacy_extract_music.py').resolve():
        text = Path(legacy.__file__).read_text()
        text = text.replace('Approximately 8-12% of results are false positives (see KNOWN_FALSE_POSITIVES).',
                            'No measured false-positive rate is available for this extraction.')
        text = text.replace("print('Note: ~8-12% of results may be false positives. See docs for details.')",
                            "print('Candidate extraction only; precision and recall have not been measured.')")
        (output / 'scripts/legacy_extract_music.py').write_text(text)
    return metrics


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--project', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.project.resolve()), indent=2))
