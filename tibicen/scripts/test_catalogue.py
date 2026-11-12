import unittest

from catalogue import fold, lexical_domains, flags, sample_stratified, strip_locator, source_lines


class CatalogueTests(unittest.TestCase):
    def test_line_numbers_follow_file_iteration(self):
        self.assertEqual(source_lines('a\fb\u2028c\nd\r\ne'.encode()), ['a\fb\u2028c\n', 'd\n', 'e'])

    def test_accent_folding(self):
        self.assertEqual(fold('TÝMPANIS'), 'tympanis')
        self.assertEqual(fold('tubæ'), 'tubae')

    def test_organ_not_silently_string(self):
        self.assertEqual(lexical_domains('organum'), ['organon_vocabulary_ambiguous'])

    def test_form_not_semantic_certainty(self):
        self.assertIn('chorus_dance_vocabulary_ambiguous', lexical_domains('choris'))
        self.assertIn('sound_action_vocabulary_ambiguous', lexical_domains('resonat'))
        self.assertIn('tibia_polysemy', flags(['tibias'], 12))

    def test_performer_and_instrument_overlap(self):
        self.assertEqual(lexical_domains('tubicines'), ['aerophone_vocabulary', 'performance_agent_vocabulary'])

    def test_locator_is_not_body(self):
        self.assertEqual(strip_locator('<Vulgate Exodus.15.20> tympanum', 'tesserae_vulgate'),
                         ('Vulgate Exodus.15.20', 'tympanum', 'upstream_text_label'))
        self.assertEqual(strip_locator('Ex\t15\t20\ttympanum', 'accented_vulgate'),
                         ('Ex:15:20', 'tympanum', 'book_chapter_verse'))

    def test_sampling_is_deterministic_and_nonduplicating(self):
        rows = [{'record_id': str(i), 'source_lane': 'a' if i < 70 else 'b'} for i in range(100)]
        a, allocation = sample_stratified(rows, 10)
        b, _ = sample_stratified(list(reversed(rows)), 10)
        self.assertEqual([r['record_id'] for r in a], [r['record_id'] for r in b])
        self.assertEqual(allocation, {'a': 7, 'b': 3})
        self.assertEqual(len({r['record_id'] for r in a}), 10)


if __name__ == '__main__':
    unittest.main()
