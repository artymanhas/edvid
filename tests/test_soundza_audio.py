import contextlib
import io
import json
import math
import os
import shutil
import socket
import struct
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import Mock, patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'helpers'))
from soundza_audio import Client, SoundzaError, attach_soundtrack, load_key, save_key

def reply(status, data=None, headers=None, content=None):
    value = Mock(status_code=status, headers=headers or {})
    value.json.return_value = data or {}
    value.iter_content.return_value = [content] if content else []
    return value

class SoundzaTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
    def tearDown(self):
        self.temp.cleanup()
    def test_key_preserves_other_config_and_is_not_duplicated(self):
        env = self.root / '.env'
        env.write_text('# keep\nOTHER_KEY=existing\nSOUNDZA_API_KEY=old\n', encoding='utf-8')
        save_key('sz_live_test_abcdefgh', self.root)
        save_key('sz_live_test_ijklmnop', self.root)
        self.assertIn('# keep\nOTHER_KEY=existing\n', env.read_text(encoding='utf-8'))
        self.assertEqual(env.read_text().count('SOUNDZA_API_KEY='), 1)
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(load_key(self.root), 'sz_live_test_ijklmnop')
    def test_music_filters_reject_short_samples_loops_and_wrong_type(self):
        client = Client(key='', root=self.root)
        client.json = Mock(return_value={'sounds':[
            {'id':'song','type':'music','duration':100,'form':'TRACK'},
            {'id':'loop','type':'music','duration':120,'form':'loop'},
            {'id':'short','type':'music','duration':2},
            {'id':'effect','type':'sound_effect','duration':75}]})
        self.assertEqual([s['id'] for s in client.search('pop')['sounds']], ['song'])
        self.assertEqual(client.json.call_args.args[1]['form'], 'track')
        self.assertEqual(client.json.call_args.args[1]['vocals'], 'none')
    def test_effect_filters_do_not_select_music_or_long_sounds(self):
        client = Client(key='', root=self.root)
        client.json = Mock(return_value={'sounds':[
            {'id':'whoosh','type':'sound_effect','duration':.5},
            {'id':'song','type':'music','duration':2},
            {'id':'long','type':'sound_effect','duration':12}]})
        self.assertEqual([s['id'] for s in client.search('whoosh','sfx')['sounds']], ['whoosh'])
        self.assertNotIn('form', client.json.call_args.args[1])
    def test_api_key_never_follows_redirect_to_cdn(self):
        client = Client(key='sz_live_test_abcdefgh', root=self.root)
        responses = [reply(302,headers={'Location':'https://cdn.example.com/file.wav'}),reply(200,content=b'RIFF'+bytes(60))]
        addresses = [(socket.AF_INET,socket.SOCK_STREAM,6,'',('8.8.8.8',443))]
        with patch('soundza_audio.socket.getaddrinfo',return_value=addresses), patch('soundza_audio.requests.get',side_effect=responses) as get:
            client.download('sound-id',self.root/'raw.wav')
        self.assertIn('Authorization',get.call_args_list[0].kwargs['headers'])
        self.assertEqual(get.call_args_list[1].kwargs['headers'],{})
    def test_private_download_missing_key_existing_audio_and_quota_are_rejected(self):
        client=Client(key='fake',root=self.root)
        addresses=[(socket.AF_INET,socket.SOCK_STREAM,6,'',('127.0.0.1',443))]
        with patch('soundza_audio.socket.getaddrinfo',return_value=addresses), patch('soundza_audio.requests.get') as get:
            with self.assertRaises(SoundzaError):client.download('sample',self.root/'no.wav')
            get.assert_not_called()
        with self.assertRaises(SoundzaError):Client(key='',root=self.root).fetch('sample',self.root/'no.mp3')
        target=self.root/'song.mp3'; target.write_bytes(b'user-original')
        with self.assertRaises(SoundzaError):client.fetch('sample',target)
        self.assertEqual(target.read_bytes(),b'user-original')
        client.registry=Mock(return_value={'sounds':{str(i):{} for i in range(500)}})
        with self.assertRaises(SoundzaError):client.fetch('new-sound',self.root/'other.mp3')
    def test_attach_preserves_edit_zero_volume_and_backup(self):
        public=self.root/'public'; public.mkdir()
        data={'fps':30,'captions':{'style':'simples'},'segments':[{'src':'voice.mp4'}],'soundtrack':{'enabled':False,'volume':0,'fadeOut':1.5}}
        edit=public/'edit-data.json'; edit.write_text(json.dumps(data),encoding='utf-8')
        audio=public/'song.mp3';audio.write_bytes(b'fixture')
        attach_soundtrack(edit,audio)
        changed=json.loads(edit.read_text(encoding='utf-8'))
        self.assertEqual(changed['captions'],data['captions'])
        self.assertEqual(changed['segments'],data['segments'])
        self.assertEqual(changed['soundtrack'],{'enabled':True,'file':'song.mp3','volume':0,'fadeOut':1.5})
        backup=next(public.glob('edit-data.before-soundza-*.json'))
        self.assertEqual(json.loads(backup.read_text(encoding='utf-8')),data)
        with self.assertRaises(SoundzaError):attach_soundtrack(edit,self.root/'outside.mp3')
    def test_device_auth_waits_for_user_and_does_not_print_secret(self):
        token='sz_live_test_supersecret123';client=Client(key='',root=self.root)
        client.session.post=Mock(side_effect=[
            reply(200,{'device_code':'private-code','user_code':'ABCD','verification_uri_complete':'https://soundza.com/activate?code=ABCD','interval':5,'expires_in':600}),
            reply(400,{'error':'authorization_pending'}),reply(200,{'access_token':token})])
        output=io.StringIO()
        with patch('soundza_audio.time.sleep'),contextlib.redirect_stdout(output):client.connect(no_browser=True)
        self.assertIn('"status": "connected"',output.getvalue())
        self.assertNotIn(token,output.getvalue());self.assertNotIn('private-code',output.getvalue())
        self.assertIn(token,(self.root/'.env').read_text(encoding='utf-8'))
    def test_auth_domain_must_belong_to_soundza(self):
        client=Client(key='',root=self.root)
        client.session.post=Mock(return_value=reply(200,{'device_code':'secret','verification_uri_complete':'https://example.com/activate'}))
        with patch('soundza_audio.webbrowser.open') as browser:
            with self.assertRaises(SoundzaError):client.connect()
            browser.assert_not_called()
        self.assertFalse((self.root/'.env').exists())
    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg required')
    def test_real_encode_probe_metadata_and_edit_attachment_with_synthetic_fixture(self):
        client=Client(key='fake',root=self.root)
        client.json=Mock(return_value={'id':'sample','title':'Synthetic fixture','type':'music','url':'https://soundza.com/sound/sample','license':{'name':'Test fixture'}})
        def download(_id,target,_search_id=None):
            with wave.open(str(target),'wb') as audio:
                audio.setparams((1,2,48000,0,'NONE','not compressed'))
                audio.writeframes(b''.join(struct.pack('<h',int(12000*math.sin(2*math.pi*440*i/48000))) for i in range(48000)))
        client.download=download
        public=self.root/'edit'/'remotion'/'public';public.mkdir(parents=True)
        edit=public/'edit-data.json';edit.write_text('{"fps":30,"captions":{"enabled":false}}',encoding='utf-8')
        audio=public/'trilha.mp3';result=client.fetch('sample',audio,edit_data=edit)
        self.assertAlmostEqual(result['duration'],1,delta=.05)
        self.assertEqual((result['sampleRate'],result['channels']),(48000,2))
        self.assertTrue(result['attached'])
        self.assertEqual(json.loads(edit.read_text(encoding='utf-8'))['soundtrack']['volume'],.0445)
        self.assertEqual(json.loads(Path(str(audio)+'.soundza.json').read_text(encoding='utf-8'))['license']['name'],'Test fixture')
        self.assertEqual(len(client.registry()['sounds']),1)
        self.assertFalse(list(public.glob('*.download')))
if __name__=='__main__':unittest.main()
