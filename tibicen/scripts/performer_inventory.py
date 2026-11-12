"""Explicit form inventory inside existing candidate bodies, not a corpus census.

Occurrences retain token positions and source hashes, never sentence payloads.
The dictionary supplies candidate lemmas; no contextual POS or sense is inferred.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re

from catalogue import DATASET, digest, dump, fold, source_lines, strip_locator, write_csv


def noun(lemma, family, forms, note='Contextual function and reference are unvalidated.'):
    return dict(lemma=lemma, family=family, forms=sorted(set(forms)), caveat=note)


def first(base):
    return [base + x for x in ('a', 'ae', 'am', 'as', 'arum', 'is')]


def second(base):
    return [base + x for x in ('us', 'e', 'i', 'o', 'um', 'orum', 'is', 'os')]


def third(nominative, stem):
    return [nominative] + [stem + x for x in ('is', 'i', 'em', 'e', 'es', 'um', 'ibus')]


def lexicon():
    entries = []
    for lemma, stem in [('tibicen', 'tibicin'), ('tubicen', 'tubicin'),
                        ('cornicen', 'cornicin'), ('fidicen', 'fidicin'), ('liticen', 'liticin')]:
        forms = third(lemma, stem)
        entries.append(noun(lemma, '-cen', forms))
    for lemma in ('citharoedus', 'comoedus', 'tragoedus'):
        entries.append(noun(lemma, '-oedus', second(lemma[:-2]),
                            'Some forms may be adjectival; a form match does not establish a person.'))
    for lemma in ('cantor', 'cantator', 'saltator', 'modulator', 'bucinator', 'pulsator'):
        forms = third(lemma, lemma)
        if lemma == 'bucinator':
            forms += third('buccinator', 'buccinator')
        entries.append(noun(lemma, '-tor', forms,
                            'Agent formation alone does not establish musical action or a profession.'))
    for lemma, stem in [('cantrix', 'cantric'), ('cantatrix', 'cantatric'),
                        ('saltatrix', 'saltatric'), ('psaltrix', 'psaltric')]:
        entries.append(noun(lemma, '-trix', third(lemma, stem)))
    for lemma in ('tibicina', 'psaltria', 'citharistria', 'sambucistria', 'mima'):
        entries.append(noun(lemma, 'other', first(lemma[:-1])))
    entries += [noun('citharista', 'other', first('citharist')),
                noun('histrio', 'other', third('histrio', 'histrion')),
                noun('mimus', 'other', second('mim'), 'May denote a mime genre or a performer.'),
                noun('psaltes', 'other', ['psaltes', 'psalta', 'psaltae', 'psalten', 'psaltam', 'psaltas', 'psaltarum', 'psaltis'],
                     'Greek/Latin variants; psaltes is syncretic. Context remains necessary.')]
    return entries


LEXICON = lexicon()
FORMS = defaultdict(list)
for entry in LEXICON:
    for form in entry['forms']:
        FORMS[form].append(entry)


def lookup(surface):
    normal = fold(surface)
    if normal in FORMS:
        return FORMS[normal], normal, ''
    for ending in ('que', 've', 'ne'):
        if normal.endswith(ending) and normal[:-len(ending)] in FORMS:
            return FORMS[normal[:-len(ending)]], normal[:-len(ending)], ending
    return None


def summarize(hits, rows):
    summary = []
    by_id = {r['record_id']: r for r in rows}
    for entry in LEXICON:
        subset = [h for h in hits if h['lemma'] == entry['lemma']]
        ids = set(h['record_id'] for h in subset)
        summary.append(dict(lemma=entry['lemma'], family=entry['family'],
                            token_occurrences=len(subset), candidate_rows=len(ids),
                            source_files=len({by_id[i]['source_file'] for i in ids}),
                            distinct_surface_forms=len({h['surface_form'] for h in subset}),
                            already_in_retrieval=sum(h['retrieval_form_exact'] for h in subset),
                            ambiguous_possible_occurrences=sum(entry['lemma'] in h['lemma_candidates'] and len(h['lemma_candidates']) > 1 for h in hits)))
    return summary


def build(project, output=DATASET):
    rows = json.loads((output / 'data/candidates.json').read_text())
    by_file = defaultdict(list)
    for row in rows:
        by_file[row['source_file']].append(row)
    hits, excluded = [], Counter()
    for filename, records in sorted(by_file.items()):
        data = (project / filename).read_bytes()
        assert all(digest(data) == r['source_sha256'] for r in records)
        lines = source_lines(data)
        for row in records:
            _, body, _ = strip_locator(lines[row['source_line'] - 1].strip(), row['source_lane'])
            assert digest(body.encode()) == row['body_sha256']
            tokens = list(re.finditer(r'[^\W\d_]+', body, re.UNICODE))
            assert len(tokens) == row['body_token_count']
            for index, token in enumerate(tokens):
                result = lookup(token.group())
                if not result:
                    if any(fold(token.group()).startswith(p) for p in ('tibicin', 'histrion', 'citharoed', 'modulator', 'saltat')):
                        excluded[token.group()] += 1
                    continue
                entries, normalized, enclitic = result
                lemmas = sorted(e['lemma'] for e in entries)
                families = sorted({e['family'] for e in entries})
                hits.append(dict(record_id=row['record_id'], legacy_record_id=row['legacy_record_id'],
                                 source_lane=row['source_lane'], source_url=row['source_url'],
                                 source_locator=row['source_locator'], body_sha256=row['body_sha256'],
                                 token_index=index + 1, char_start=token.start(), char_end=token.end(),
                                 surface_form=token.group(), normalized_form=normalized,
                                 lemma=lemmas[0] if len(lemmas) == 1 else 'ambiguous:' + '|'.join(lemmas),
                                 lemma_candidates=lemmas,
                                 family=families[0] if len(families) == 1 else 'ambiguous',
                                 family_candidates=families, enclitic=enclitic,
                                 retrieval_form_exact=token.group().lower() in row['matched_forms'],
                                 contextual_validation_status='unvalidated_form_match'))
    dump(output / 'data/performer_lexicon.json', {
        'version': '1.2', 'scope': 'explicit_closed_inventory_of_27_candidate_performer_lemmas',
        'corrections': ['liticen replaces the erroneous lituicen lemma and its unsupported forms; observed source tokens are unchanged', "2026-10-24: psalmoedus removed at the author's request; no corroborating attestation established in this revision and no released occurrences. This is not a claim of universal non-attestation."],
        'lexical_reference': 'See provenance/lexical_evidence.csv: revision-time headword checks, not the original selection log or a validation of every inflection.',
        'normalization': 'Unicode accent removal and ae/oe ligatures; no u/v conflation or OCR repair',
        'enclitics': ['que', 've', 'ne'], 'enclitic_rule': 'strip only if remaining token is in dictionary; full form takes priority',
        'word_formation': 'lexeme-level families, not a productive suffix classifier or contextual POS tagger',
        'not_in_scope': ['all occupational nouns', 'all named persons', 'Musa and prophetis', 'all musical agents in Latin'],
        'entries': LEXICON})
    dump(output / 'data/performer_occurrences.json', hits)
    write_csv(output / 'data/performer_occurrences.csv', hits)
    summary = summarize(hits, rows)
    write_csv(output / 'tables/08_performer_lemmas.csv', summary)
    write_csv(output / 'tables/09_nearby_excluded_forms.csv',
              [dict(surface_form=k, token_occurrences=v, reason='not_in_closed_noun_form_inventory')
               for k, v in sorted(excluded.items())])
    families = []
    for family in ('-cen', '-oedus', '-tor', '-trix', 'other', 'ambiguous'):
        selected = [h for h in hits if h['family'] == family]
        families.append(dict(family=family, token_occurrences=len(selected),
                             candidate_rows=len({h['record_id'] for h in selected}),
                             observed_lemmas=len({h['lemma'] for h in selected
                                                  if len(h['lemma_candidates']) == 1})))
    write_csv(output / 'tables/10_morphological_families.csv', families)
    distinct_ids = {h['record_id'] for h in hits}
    long_ids = {r['record_id'] for r in rows if r['body_token_count'] > 250}
    form_old = sum(len(r['legacy_categories']) for r in rows)
    form_new = sum(len(r['reconciled_legacy_categories']) for r in rows)
    diffs = Counter(len(r['reconciled_legacy_categories']) - len(r['legacy_categories']) for r in rows)
    metrics = dict(inventory_lemmas=len(LEXICON), observed_lemmas=sum(x['token_occurrences'] > 0 for x in summary),
                   token_occurrences=len(hits), candidate_rows=len(distinct_ids),
                   source_files=len({r['source_file'] for r in rows if r['record_id'] in distinct_ids}),
                   long_unit_occurrences=sum(h['record_id'] in long_ids for h in hits),
                   long_units_with_hits=len(distinct_ids & long_ids),
                   analysis_population=f'bodies_of_{len(rows)}_previously_retrieved_rows_not_all_source_files',
                   contextual_labels='none', families=families,
                   scope_sensitivity=scope_sensitivity(hits),
                   ambiguous_lemma_occurrences=sum(len(h['lemma_candidates']) > 1 for h in hits),
                   arithmetic=dict(legacy_category_row_memberships=form_old,
                                   reconciled_category_row_memberships=form_new,
                                   matched_form_row_memberships=sum(len(r['matched_forms']) for r in rows),
                                   category_count_delta_distribution=dict(sorted(diffs.items()))))
    dump(output / 'provenance/performer_metrics.json', metrics)
    assert len({(h['record_id'], h['token_index']) for h in hits}) == len(hits)
    assert sum(x['token_occurrences'] for x in summary) + metrics['ambiguous_lemma_occurrences'] == len(hits)
    assert set(distinct_ids).issubset({r['record_id'] for r in rows})
    return metrics


def scope_sensitivity(hits):
    """Count exclusions without treating ambiguous family assignments as resolved."""
    without_histrio = [h for h in hits if h['lemma'] != 'histrio']
    named = {'-cen', '-oedus', '-tor', '-trix'}
    assigned = sum(h['family'] in named for h in hits)
    possible = sum(h['family'] not in named and bool(set(h['family_candidates']) & named) for h in hits)
    return dict(total_occurrences=len(hits),
                histrio_occurrences=len(hits) - len(without_histrio),
                without_histrio_occurrences=len(without_histrio),
                without_histrio_rows=len({h['record_id'] for h in without_histrio}),
                assigned_named_family_occurrences=assigned,
                additional_possible_named_family_occurrences=possible,
                named_family_lower_percent=100 * assigned / len(hits),
                named_family_upper_percent=100 * (assigned + possible) / len(hits))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--project', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.project.resolve()), indent=2))
