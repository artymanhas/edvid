import json
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'helpers'))
import caption_qa
import caption_style
import encode_social

class LocalExtensions(unittest.TestCase):
    def test_default_has_no_agency_substitutions(self):
        ws = [{'text': 'DGD', 'start': 0, 'end': .2}]
        self.assertEqual(caption_qa.apply_replacements(ws, caption_qa.load_glossary(None)['replacements']), [])

    def test_dry_run_preserves_source_and_write_backs_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            tr = Path(tmp) / 'cut.json'
            caps = Path(tmp) / 'caps.json'
            raw = json.dumps({'words': [{'text': 'MarcaX', 'start': 0, 'end': .2}, {'text': 'chegou', 'start': .3, 'end': .6}]})
            tr.write_text(raw, encoding='utf-8')
            glossary = {'replacements': [{'from': 'MarcaX', 'to': 'Marca Y'}]}
            caption_qa.run(tr, caps, glossary, [], None, False)
            self.assertEqual(tr.read_text(encoding='utf-8'), raw)
            self.assertFalse(caps.exists())
            caption_qa.run(tr, caps, glossary, [], None, True)
            self.assertEqual(next(Path(tmp).glob('*.backup-*')).read_text(encoding='utf-8'), raw)
            self.assertEqual(json.loads(tr.read_text(encoding='utf-8'))['text'], 'Marca Y chegou')
            self.assertEqual(json.loads(caps.read_text(encoding='utf-8'))[1]['startMs'], 300)

    def test_highlight_never_starts_on_connective(self):
        lines = [[{'text':'um'}, {'text':'dinheiro'}], [{'text':'produto'}], [{'text':'especial'}]]
        self.assertNotEqual(caption_style.line_styles(lines, 0)[0][0], 2)

    def test_glossary_priority_and_exclusion(self):
        old_emph, old_stop = set(caption_style.EMPH), set(caption_style.STOP)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                p = Path(tmp) / 'glossary.json'
                p.write_text(json.dumps({'emph':['exclusivoXYZ', 'evitarXYZ'], 'never_highlight':['evitarXYZ']}), encoding='utf-8')
                caption_style.load_glossary_emph(p)
                self.assertIn('exclusivoxyz', caption_style.EMPH)
                self.assertNotIn('evitarxyz', caption_style.EMPH)
                self.assertEqual(caption_style.line_styles([[{'text':'exclusivoXYZ'}], [{'text':'outro'}]], 0)[0][0], 2)
        finally:
            caption_style.EMPH.clear(); caption_style.EMPH.update(old_emph)
            caption_style.STOP.clear(); caption_style.STOP.update(old_stop)

    def test_social_never_overwrites_master(self):
        with self.assertRaises(ValueError):
            encode_social.encode(Path('same.mp4'), Path('same.mp4'))

if __name__ == '__main__':
    unittest.main()
