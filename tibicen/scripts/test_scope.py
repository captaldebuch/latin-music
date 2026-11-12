"""Regression checks for the explicit Tesserae-only boundary."""
import json
from pathlib import Path
import unittest
from catalogue import REPOSITORIES, within_scope, sample_stratified

ROOT = Path(__file__).resolve().parents[1]


class ScopeTests(unittest.TestCase):
    def test_only_tesserae_is_acquired(self):
        self.assertEqual(set(REPOSITORIES), {'lat_text_tesserae-master'})

    def test_history_is_filtered_by_verified_inventory(self):
        rows = [{'file': 'tess'}, {'file': 'brroman'}, {'file': 'unknown'}]
        self.assertEqual(within_scope(rows, {'tess': {}}), [rows[0]])

    def test_new_sample_is_reproduced_without_annotations(self):
        rows = json.loads((ROOT / 'data/candidates.json').read_text())
        selected, allocation = sample_stratified(rows)
        sample = json.loads((ROOT / 'data/annotation_sample_manifest.json').read_text())
        self.assertEqual([r['record_id'] for r in selected], sample['record_ids'])
        self.assertEqual(allocation, {'tesserae_non_vulgate': 84, 'tesserae_vulgate': 16})
        self.assertTrue(all(r['musical_relevance'] is None for r in rows))


if __name__ == '__main__':
    unittest.main()
