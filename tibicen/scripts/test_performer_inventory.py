import unittest
from performer_inventory import lookup, LEXICON, scope_sensitivity
from catalogue import sample_stratified


class InventoryTests(unittest.TestCase):
    def test_retired_psalmoedus_is_not_active(self):
        for surface in ('psalmoedus', 'psalmoedi', 'psalmoedos'):
            self.assertIsNone(lookup(surface))
        self.assertEqual(len(LEXICON), 27)

    def test_cen_inflection(self):
        for surface in ('tibicen', 'tibicinem', 'tibicinibus'):
            self.assertEqual(lookup(surface)[0][0]['lemma'], 'tibicen')

    def test_syncretism_is_preserved(self):
        self.assertEqual({e['lemma'] for e in lookup('tibicinis')[0]}, {'tibicen', 'tibicina'})

    def test_feminine_not_masculine(self):
        self.assertEqual(lookup('tibicinae')[0][0]['lemma'], 'tibicina')
        self.assertEqual(lookup('psaltrice')[0][0]['family'], '-trix')

    def test_accents_enclitics(self):
        self.assertEqual(lookup('cantorésque')[0][0]['lemma'], 'cantor')
        self.assertEqual(lookup('cantorésque')[2], 'que')

    def test_excludes_adjectives_and_verbs(self):
        for form in ('histrionicam', 'citharoedicus', 'saltavit', 'tibicinium', 'modulationem'):
            self.assertIsNone(lookup(form), form)

    def test_ocr_not_silently_repaired(self):
        self.assertIsNone(lookup('modulatorern'))

    def test_spelling_variants_explicit(self):
        self.assertEqual(lookup('buccinatoris')[0][0]['lemma'], 'bucinator')
        self.assertEqual(lookup('liticines')[0][0]['lemma'], 'liticen')

    def test_liticen_correction(self):
        for form in ('liticen', 'liticinis', 'liticinesque'):
            self.assertEqual(lookup(form)[0][0]['lemma'], 'liticen')
        for form in ('lituicen', 'lituicines'):
            self.assertIsNone(lookup(form))
        self.assertEqual(len(LEXICON), 27)

    def test_family_bound_does_not_force_ambiguity(self):
        hits = [dict(lemma='tibicen', family='-cen', family_candidates=['-cen'], record_id='a'),
                dict(lemma='histrio', family='other', family_candidates=['other'], record_id='b'),
                dict(lemma='ambiguous:tibicen|tibicina', family='ambiguous',
                     family_candidates=['-cen', 'other'], record_id='b')]
        result = scope_sensitivity(hits)
        self.assertEqual(result['without_histrio_occurrences'], 2)
        self.assertEqual(result['without_histrio_rows'], 2)
        self.assertEqual(result['assigned_named_family_occurrences'], 1)
        self.assertEqual(result['additional_possible_named_family_occurrences'], 1)

    def test_rename_preserves_sample(self):
        old = [{'record_id': 'latinmusic-' + str(i), 'source_lane': 'x'} for i in range(30)]
        new = [dict(r, legacy_record_id=r['record_id'], record_id=r['record_id'].replace('latinmusic-', 'tibicen-')) for r in old]
        before, _ = sample_stratified(old, 10)
        after, _ = sample_stratified(new, 10)
        self.assertEqual([r['record_id'] for r in before], [r['legacy_record_id'] for r in after])


if __name__ == '__main__':
    unittest.main()
