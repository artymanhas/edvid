import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "helpers"))
import qa_final  # noqa: E402


class XcorrTests(unittest.TestCase):
    def test_finds_positive_and_negative_lag(self):
        rng = np.random.default_rng(1)
        x = rng.standard_normal(8000).astype(np.float32)
        delayed = np.concatenate([np.zeros(240, np.float32), x])
        k, c = qa_final._xcorr_lag(x[:4000], delayed, -500, 1000)
        self.assertEqual(k, 240)
        self.assertGreater(c, 0.9)
        k, _ = qa_final._xcorr_lag(delayed[:4000], x, -500, 1000)
        self.assertEqual(k, -240)


class HallucinationTests(unittest.TestCase):
    def test_youtube_credit_phrases(self):
        for t in ["Legenda por Fábio Jr Laboratório Fantasma", "Legendas pela comunidade Amara.org",
                  "Obrigado por assistir!"]:
            self.assertTrue(qa_final.HALLUCINATION.search(t), t)
        self.assertIsNone(qa_final.HALLUCINATION.search("Onix 2020 é correia banhada a óleo"))


if __name__ == "__main__":
    unittest.main()
