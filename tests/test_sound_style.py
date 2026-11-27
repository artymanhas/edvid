import sys,unittest,copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'helpers'))
from apply_visual_style import apply
class SoundStyleTests(unittest.TestCase):
 def test_profiles_modes_and_media_preserved(self):
  source={'durationSec':5,'segments':[{'src':'voice.mp4','start':1,'end':6}],'captions':{'style':'stacked'}}
  old=copy.deepcopy(source)
  for p in ['matheus','blackout','rafaela']:
   for m in ['off','discreet','marked']:
    out=apply(source,{'soundDesign':{'profile':p,'mode':m,'volume':.7,'transitions':False}})
    self.assertEqual(out['soundDesign'],{'profile':p,'mode':m,'volume':.7,'transitions':False,'highlights':True})
    self.assertEqual(out['segments'],source['segments'])
  self.assertEqual(source,old)
 def test_no_implicit_activation_and_preserve_existing(self):
  self.assertNotIn('soundDesign',apply({},{}))
  sound={'profile':'rafaela','mode':'discreet','volume':.6,'transitions':True,'highlights':True}
  self.assertEqual(apply({'soundDesign':sound},{})['soundDesign'],sound)
 def test_invalid_sound_rejected(self):
  for sound in ['bad',{'profile':'bad'},{'mode':'bad'},{'volume':float('nan')},{'volume':2},{'volume':True},{'transitions':'yes'},{'highlights':0}]:
   with self.subTest(sound=sound),self.assertRaises(ValueError):apply({},{'soundDesign':sound})
if __name__=='__main__':unittest.main()
