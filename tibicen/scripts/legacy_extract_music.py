"""
Musical performance extraction pipeline for Latin corpora.

Extracts candidate passages containing musical vocabulary from the Tesserae
Latin corpus and the Accented Latin Vulgate. Outputs a JSON dataset of
candidate passages with context windows.

IMPORTANT: This produces *candidate passages*, not verified musical mentions.
No measured false-positive rate is available for this extraction.
"""

import re
import os
import json

# Musical stems based on the formal lexicon (Musical_Lexicon.md).
# Organized by category for traceability.
MUSICAL_STEMS = [
    # Aerophones (trumpets, horns, pipes)
    'tuba', 'tubis', 'tubas', 'tubæ', 'tubae',
    'buccin',
    # All cornu* forms (cornua, cornib, cornic) are polysemous — bow tips, eyebrows,
    # military wings, animal horns. They are handled by the co-occurrence guard below.
    'lituu',                                      # lituus (curved trumpet)
    'tibia', 'tibic', 'tibiae', 'tibias',
    'fistul',
    # Chordophones (strings)
    'cithar',
    'lyra', 'lyre', 'lyris', 'lyrae',
    'psalter',
    'sambuc',
    'testudo',                                    # tortoise-shell lyre (poetic)
    # Percussion / idiophones
    'tympan',
    'cymbal',
    'sistr',
    'tintinnabul',
    'campana',                                    # bell (medieval; geog. filter below)
    # Keyboard / organ
    'organo ', 'organum', 'organi ', 'organis',   # spaces prevent 'organic*' matches
    # Performers
    'cantor', 'cantrix', 'tibicen', 'tibicin',
    'tubicen', 'tubicin',
    'citharoed', 'citharist',
    'histrio', 'histron', 'mimum', 'mimus',
    'psaltr',
    # Action verbs (singing, playing, dancing)
    'cantavit', 'cantans', 'cantare', 'cantabit',
    'canticis', 'canticum', 'canticorum',
    'cecinit', 'cecinerunt', 'cinebat',
    'psallere', 'psallam', 'psallite', 'psallimus',
    'modulat', 'modulans', 'modulari',
    'jubilat', 'jubilate', 'jubilavit',
    'conciner', 'concinunt', 'concinit',         # sing together (NOT concinnare = arrange)
    'resonat', 'resonare', 'resonabunt',
    'sonabat', 'sonare', 'sonabit',
    'pulsabat', 'pulsare', 'pulsavit',
    # Embodied performance
    'saltav', 'saltabat', 'saltare', 'saltatio',
    'chorea', 'choris', 'choros',
    'tripudi',
    'gesticul',
]

# Words to explicitly exclude (false positives known to pass stem matching).
# Key classes:
#   - 'litus/litoris': shore/coast (vs lituus: curved trumpet)
#   - 'campania*': region of Campania (vs campana: bell)
#   - 'canis/canum': dog (vs canere: to sing/play)
#   - 'tibi': dative 'to you' (vs tibia: pipe)
#   - 'tubálcain': proper noun in Genesis 4:22
EXCLUDE_WORDS = {
    'clam', 'tibi',
    'tubálcain', 'tubalcain',
    'canis', 'canum', 'canibus',
    'litus', 'litoris', 'litore', 'litora',
    'campania', 'campaniae', 'campaniam', 'campanis', 'campano', 'campaniae',
    # concinnare (to arrange/prepare) is distinct from concinere (to sing together)
    'concinnanda', 'concinnandas', 'concinnare', 'concinnaret',
    'concinnandis', 'concinnatum',
}

# Bare 'cornu' stem matches many non-musical animal-horn contexts.
# We prefer the more restricted stems above but keep this fallback for
# passages where it appears alongside other musical terms (handled in scene detection).
CORNU_BARE_STEMS = ['cornu ']   # space-terminated to catch nominative/acc. singular


def classify_mention(word):
    """Return the instrument category for a matched word, or 'other'."""
    w = word.lower()
    if any(s in w for s in ['tuba', 'buccin', 'cornu', 'lituu', 'tubicen']):
        return 'trumpet/horn'
    if any(s in w for s in ['cithar', 'lyr', 'psalter', 'organ', 'sambuc', 'testudo', 'psaltr']):
        return 'lyre/string'
    if any(s in w for s in ['fistul', 'tibia', 'tibic']):
        return 'pipe/flute'
    if any(s in w for s in ['tympan', 'cymbal', 'sistr', 'tintinnabul', 'campana']):
        return 'percussion'
    if any(s in w for s in ['cant', 'caner', 'cecin', 'psall', 'modul', 'jubil',
                              'concin', 'resona', 'sona', 'pulsa',
                              'cantor', 'cantrix', 'histrio', 'mimus']):
        return 'vocal/performance'
    if any(s in w for s in ['saltar', 'saltatio', 'chorea', 'choros', 'tripudi', 'gesticul']):
        return 'dance/gesture'
    return 'other'


def extract_mentions(file_path, stems):
    results = []
    pattern = re.compile(
        r'\b(' + '|'.join(re.escape(s.strip()) for s in stems) + r')[a-záéíóúýæœí]*\b',
        re.IGNORECASE
    )
    # All cornu* forms are guarded by co-occurrence: only added when another
    # musical term already appears on the same line.
    cornu_pattern = re.compile(r'\bcornu[a-z]*\b', re.IGNORECASE)

    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
    except (UnicodeDecodeError, OSError):
        return results

    for i, line in enumerate(lines):
        found_mentions = []

        for match in pattern.finditer(line):
            word = match.group(0).lower().strip()
            word_clean = re.sub(r'[^\wáéíóúýæœí]', '', word)

            if word_clean in EXCLUDE_WORDS:
                continue
            # Filter geographical campana forms
            if 'campan' in word_clean and any(x in word_clean for x in ['ia', 'ii', 'io', 'ae']):
                continue

            found_mentions.append(word_clean)

        # Add bare cornu only when the line also contains other musical content,
        # reducing the zoological false-positive rate.
        for match in cornu_pattern.finditer(line):
            word = match.group(0).lower()
            if found_mentions:  # co-occurrence guard
                found_mentions.append(word)

        if found_mentions:
            start = max(0, i - 1)
            end = min(len(lines), i + 2)
            context = ' '.join(l.strip() for l in lines[start:end])

            results.append({
                'file': file_path,
                'line': i + 1,
                'text': line.strip(),
                'context': context,
                'mentions': list(set(found_mentions)),
                'categories': list({classify_mention(m) for m in found_mentions})
            })

    return results


def main():
    all_results = []

    vulgate_path = 'vulgate-master/vulgate_with_accents.txt'
    if os.path.exists(vulgate_path):
        print(f'Processing {vulgate_path}...')
        all_results.extend(extract_mentions(vulgate_path, MUSICAL_STEMS))

    tesserae_dir = 'lat_text_tesserae-master/texts'
    if os.path.exists(tesserae_dir):
        files = sorted(os.listdir(tesserae_dir))
        print(f'Processing {len(files)} files in {tesserae_dir}...')
        for filename in files:
            if filename.endswith('.tess'):
                all_results.extend(extract_mentions(
                    os.path.join(tesserae_dir, filename), MUSICAL_STEMS
                ))

    output_file = 'musical_mentions.json'
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(all_results, f, indent=2, ensure_ascii=False)

    print(f'Found {len(all_results)} candidate passages. Saved to {output_file}.')
    print('Candidate extraction only; precision and recall have not been measured.')


if __name__ == '__main__':
    main()
