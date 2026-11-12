# A real record, its occurrences and its source

Run `python scripts/join_examples.py` from the package root. It performs joins with assertions and prints only catalogue fields, not passages.

## Example 1: a form without a compulsory lemma choice

Candidate `tibicen-f9619ff181b20c1d58a8a3b4` points to the source locator `apul.fl. 3`, physical line 3 of `lat_text_tesserae-master/texts/apuleius.florida.tess`. This is a whole source line, not one sentence. The occurrence at `token_index = 7` is `tibicinis`, at character offsets `[42, 51)` in the locator-stripped body. The list `lemma_candidates` contains `tibicen` and `tibicina`.

Join `performer_occurrences.record_id` to `candidates.record_id`, then `candidates.source_file` to `source_inventory.source_file`. The source inventory supplies the entire file hash and the commit-pinned URL; the candidate supplies the line number and body hash. Join the same record ID to `identifier_crosswalk` to recover `latinmusic-f9619ff181b20c1d58a8a3b4`.

To read the passage, obtain the pinned file separately, check its SHA-256, strip the locator using `scripts/catalogue.py`, and check the body SHA-256 before applying character offsets. The source URL is:

https://github.com/cltk/lat_text_tesserae/blob/61a14f04966bf8c52185dbe8dd1bdc39f8adc38c/texts/apuleius.florida.tess#L3

This example demonstrates how to find evidence, not how to settle the passage's meaning. It does not provide a human lemma label or reproduce the companion article's close reading.

## Example 2: the earlier and later classifier

The script selects a real record whose reconciled category list is one entry shorter than its inherited list. It prints the same record ID, its matched forms and both category lists, and verifies that the total number of such records is 12. This deterministic category merger removes no candidate. The separate source-scope change excludes 134 historical rows; it is recorded in `provenance/version_crosswalk.csv`.

## Further experiments

- Contextual lemmatization: compare LatinCy's assignments with the 15 retained multi-entry matches, then have a qualified reader adjudicate disagreements. The form inventory is not a gold standard.
- Source criticism: reconstruct a candidate from its pinned source, verify its file and body hashes, and document the evidence for interpreting a matched form in context.
- Linked data: propose LiLa canonical-form URIs for the 27 active entries; preserve competing links until checked. No URI alignment is asserted by this release.

The complete source collection is needed for recall estimation: the performer pass operates only inside previously retrieved lines.
