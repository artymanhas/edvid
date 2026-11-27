import sys,unittest,tempfile,json,math
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'helpers'))
from apply_visual_style import apply,save,PREMIUM,TRANSITIONS,HIGHLIGHTS

class StyleTests(unittest.TestCase):
    def setUp(self):
        self.data={'durationSec':12.3,'fps':30,'inserts':[{'src':'original.png','start':2,'end':3}], 'camera':{'enabled':True},'captions':{'style':'karaoke','maxWords':4},'motion':{'at':[2,5]}}
    def test_all_caption_styles(self):
        for name in PREMIUM:
            with self.subTest(name=name):self.assertEqual(apply(self.data,{'captions':name})['captions']['style'],name)
    def test_all_transition_styles(self):
        for name in TRANSITIONS:
            with self.subTest(name=name):self.assertEqual(apply(self.data,{'motion':{'transition':name}})['motion']['transition'],name)
    def test_all_highlights(self):
        for name in HIGHLIGHTS:
            with self.subTest(name=name):self.assertEqual(apply(self.data,{'highlight':{'style':name}})['captions']['highlight']['style'],name)
    def test_never_retimes_or_changes_approved_media(self):
        before=json.dumps(self.data,sort_keys=True)
        result=apply(self.data,{'captions':'premium-bold','motion':{'transition':'slide'}})
        self.assertEqual(result['durationSec'],12.3);self.assertEqual(result['fps'],30)
        self.assertEqual(result['inserts'],self.data['inserts']);self.assertEqual(result['camera'],self.data['camera'])
        self.assertEqual(result['motion']['at'],[2,5]);self.assertEqual(json.dumps(self.data,sort_keys=True),before)
    def test_invalid_settings_rejected(self):
        invalid=[{'captions':'unknown'},{'motion':{'transition':'unknown'}},{'highlight':{'style':'unknown'}},{'accent':'javascript:x'},{'motion':{'durationSec':-1}},{'motion':{'durationSec':math.nan}},{'motion':{'intensity':True}},{'typography':{'scale':10}},{'highlight':{'words':'not a list'}}]
        for style in invalid:
            with self.subTest(style=style),self.assertRaises(ValueError):apply(self.data,style)
    def test_none_disables_captions(self):
        self.assertFalse(apply(self.data,{'captions':'none'})['captions']['enabled'])
    def test_backup_and_idempotent_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'data.json';path.write_text('{"old":true}',encoding='utf-8')
            self.assertTrue(save(path,{'new':True}))
            self.assertEqual(json.loads(next((Path(tmp)/'style-versions').iterdir()).read_text()),{'old':True})
            self.assertFalse(save(path,{'new':True}))
            self.assertEqual(len(list((Path(tmp)/'style-versions').iterdir())),1)

if __name__=='__main__':unittest.main()
