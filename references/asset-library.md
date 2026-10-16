# Asset library — sourced music & SFX

Files Eduardo downloaded himself (Pixabay, Mixkit, YouTube Audio Library, a
client's own folder, etc.) — **not** code-generated, so each row must carry
where it came from and under what license, unlike `generate_sfx.py`'s pack
(which needs none of that, see `shortform.md`'s SFX table).

**Read this file before generating a new SFX or asking to search Freesound —
something already sourced here that fits the mood may save the trip.**

Registered via `helpers/register_asset.py` (measures duration + peak dB,
copies the file into the right folder, appends the row below — never hand-edit
the numbers, they come from ffmpeg).

Folders:
- `assets/shortform/public/music/` — background tracks
- `assets/shortform/public/sfx_sourced/` — one-off downloaded SFX (real/complex
  sounds a DSP synth can't fake well — see `generate_sfx.py`'s docstring for
  the line on why the generated pack stays code-only)

## Music

| File | Duração | Pico | Clima / uso | Fonte | Licença |
|---|---|---|---|---|---|
| upbeat-pop-fashion-store-575759.mp3 | 38.40s | -0.6 dB | animado, pop instrumental leve, loja de moda, promo/oferta -- fonte original 38.4s, cortar/fade por video | https://freesound.org/people/code_box/sounds/575759/ | CC0 |
| Corporate Harmonics_0.43.mp3 | 43.47s | 0.0 dB | corporativo, institucional, elegante, calmo, curto | Motion Array (item source_772) | Motion Array License (assinatura ativa) |
| Corporate Harmonics_0.58.mp3 | 58.17s | 0.0 dB | corporativo, institucional, elegante, calmo, medio | Motion Array (item source_772) | Motion Array License (assinatura ativa) |
| Corporate Harmonics_1.49.mp3 | 109.90s | 0.0 dB | corporativo, institucional, elegante, calmo, longo | Motion Array (item source_772) | Motion Array License (assinatura ativa) |
| MA_Awesomemusic_ModernInterior.mp3 | 100.00s | 0.0 dB | moderno, interior design, ambiente sofisticado, calmo, minimalista | Motion Array (item source_1144839, MA_Awesomemusic) | Motion Array License (assinatura ativa) |
| Dream Big.mp3 | 119.03s | 0.0 dB | motivacional, energetico, pop instrumental 123bpm, sem voz, drop forte em 15.5s (usar a partir de ~13.5s), reels de curso/chamada de turma | Pasta Sons do Eduardo (Musicas sem direitos) | Sem direitos autorais (biblioteca do Eduardo) — confirmar origem |

## SFX

| File | Duração | Pico | Quando usar | Fonte | Licença |
|---|---|---|---|---|---|
| whoosh-transition-1-fs427823.mp3 | 0.80s | -5.0 dB | whoosh curto, bom pra transicao de corte ou entrada de card | https://freesound.org/people/Kinoton/sounds/427823/ | CC0 |
| applause-fixed.mp3 | 2.85s | 0.0 dB | aplauso curto (2.85s, 44.1kHz mono), reveal/payoff de boa noticia -- USAR VIA mix_sfx.py (ffmpeg), nao via sfxCues do Remotion: nesse projeto o sfxCue silenciosamente nao tocou numa composicao densa (trilha+transicoes+legenda empilhada) | https://freesound.org/people/Sadiquecat/sounds/789030/ (reencoded to 44.1kHz mono) | CC0 |
| cash-register-2-fs794903.mp3 | 1.41s | -0.4 dB | dinheiro, caixa registradora, reveal de preco/oferta | https://freesound.org/people/modusmogulus/sounds/794903/ | CC0 |
| Whoosh 7.mp3 | 0.94s | -0.0 dB | whoosh com subida (~170ms ate o pico), entrada de etiqueta/card; pico alto, usar volume ~0.35 | Pasta Sons do Eduardo (efeitos sonoros) | Biblioteca do Eduardo — confirmar origem |
