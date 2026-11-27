from pathlib import Path
import sys
import tempfile
import json
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'helpers'))
import gpu_runtime
import render_gpu
import encode_social
import transcribe


class GPUContracts(unittest.TestCase):
    def test_codec_listing_does_not_enable_a_broken_driver(self):
        gpu_runtime.has_nvenc.cache_clear()
        class Result:
            returncode = 1
            stdout = b'h264_nvenc'
        with patch('gpu_runtime.probe_run', return_value=Result()):
            self.assertFalse(gpu_runtime.has_nvenc())
        gpu_runtime.has_nvenc.cache_clear()

    def test_nvenc_failure_preserves_cpu_fallback(self):
        with patch('gpu_runtime.has_nvenc', return_value=False):
            self.assertIn('libx264', gpu_runtime.encoder_args('final'))

    def test_newer_remotion_version_is_not_downgraded(self):
        self.assertGreater(render_gpu.version('4.0.600'), render_gpu.MIN_NVENC_VERSION)

    def test_export_never_overwrites_master_or_existing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'master.mp4'
            dest = Path(tmp) / 'social.mp4'
            src.write_bytes(b'original'); dest.write_bytes(b'keep')
            with self.assertRaises(ValueError): encode_social.encode(src, src)
            with self.assertRaises(FileExistsError): encode_social.encode(src, dest)
            self.assertEqual(src.read_bytes(), b'original')
            self.assertEqual(dest.read_bytes(), b'keep')

    def test_hdr_is_not_relabelled_as_sdr_by_social_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch('encode_social.probe_field', return_value='bt2020'):
                with self.assertRaisesRegex(ValueError, 'Rec.709'):
                    encode_social.encode(Path(tmp)/'hdr.mp4', Path(tmp)/'social.mp4')

    def test_migration_preserves_user_graphics_and_backs_up_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            manifest={'dependencies':{'remotion':'4.0.482','@remotion/cli':'4.0.482','react':'19.0.0'}}
            (root/'package.json').write_text(json.dumps(manifest),encoding='utf-8')
            (root/'CustomGraphics.tsx').write_text('USER_GRAPHICS_KEEP',encoding='utf-8')
            (root/'remotion.config.ts').write_text("import {Config} from '@remotion/cli/config';\n// keep my config",encoding='utf-8')
            with patch('render_gpu.npm_command'):
                render_gpu.prepare(root)
            saved=next(root.glob('.edvid-gpu-backup-*'))
            self.assertEqual(json.loads((saved/'package.json').read_text())['dependencies']['remotion'],'4.0.482')
            self.assertEqual((root/'CustomGraphics.tsx').read_text(),'USER_GRAPHICS_KEEP')
            data=json.loads((root/'package.json').read_text())
            self.assertEqual(data['dependencies']['react'],'19.0.0')
            self.assertEqual(data['dependencies']['remotion'],data['dependencies']['@remotion/cli'])

    def test_whisper_memory_pressure_reduces_batch_without_switching_to_cpu(self):
        calls=[]
        result={'language':'en','segments':[{'text':'test','words':[{'word':'test','start':0,'end':.4}]}]}
        class Model:
            def transcribe(self,audio,batch_size,language):
                calls.append(batch_size)
                if batch_size==8: raise RuntimeError('CUDA out of memory')
                return result
        wx=types.SimpleNamespace(load_audio=lambda x:None,load_model=lambda *a,**k:Model(),
            load_align_model=lambda **k:(None,None),align=lambda *a,**k:result)
        torch=types.SimpleNamespace(cuda=types.SimpleNamespace(empty_cache=lambda:None))
        with patch.dict(sys.modules,{'whisperx':wx,'torch':torch}),patch('transcribe._whisperx_device',return_value=('cuda','float16')):
            output=transcribe.call_whisperx(Path('fixture.wav'),language='en')
        self.assertEqual(calls,[8,4])
        self.assertTrue(output['_aligned'])


if __name__ == '__main__': unittest.main()
