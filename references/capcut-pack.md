# Pacote "capcut" (25/11/2026)

Ritmo de CapCut dentro do edvid: cor por look, 31 transições, zoom de ênfase, palavra gigante e sons reais, tudo na batida.
Pedido do Eduardo para a Blackout ("cara de CapCut"). Nada muda em projeto antigo: só vale quando os campos abaixo existem.

## 1. Cor (Fase 1, campo `grade` do EDL) — `helpers/looks.py`
- `"grade": "match+lut:rose-editorial@0.7"` → iguala os takes (balanço medido só em áreas neutras) e aplica o look a 70%.
- Looks: neutro-claro (base aprovada), rose-editorial, moda-punch, quente-suave, frio-clean, filme-suave, pb-moda (use @1.0).
  Pele protegida (o look só mexe na luz dela). Nenhum look clareia o meio (iPhone já vem claro). "dourado forte" segue recusado.
- Folha pra escolher: `uv run python helpers/looks.py --sheet <video ou png> -o looks.png --at 3.0 --intensity 0.8`
- Tokens combináveis com `+`: auto, match, lut:NOME@k, presets do grade.py.

## 2. Fase 2 — template `assets/shortform` (copiar o ATUAL pra projeto novo)
- `MotionTransitions.tsx`: 31 transições. `motion.cuts=[{at,transition,durationSec,intensity}]` = uma por corte.
  Vitrine numerada: `02 Blackout Store/conteudo/Novembro 2026/teste-edvid-capcut/vitrine_transicoes.mp4`.
- `punches=[{at,dur,scale,shake}]` (Main.tsx/DynamicVideo): soco de zoom em volta do centro, nunca mostra borda.
- `BigWords.tsx`: `bigWords=[{text,start,end,anim:slam|pop|letters|rise|stamp,font:poppins|serif|script,color:white|gold|accent|#hex,y,size}]`.
- `soundtrack.startFrom` (s): começa a música num ponto (o drop cair onde você quer).
- Sons `public/sfx/capcut/` (WOW reais, escolhidos com earshot; `helpers/build_capcut_sfx.py` recria). Volume NÃO é atenuado pelo soundDesign.

## 3. Preset automático — `helpers/capcut_style.py`
```
uv run python helpers/capcut_style.py plan --edit-dir <remotion> --nivel leve|medio|forte \
   [--palavras "NOVIDADES@0.4,R$ 39,90@6.2"] [--drop-em 1.3] [--paleta whip-left,flash,zoom-in] [--sem-zoom] [--dry-run]
uv run python helpers/capcut_style.py mix --edit-dir <remotion> --video sem_sfx.mp4 -o final.mp4 --loudnorm   # quem mixa fora do Remotion
uv run python helpers/capcut_style.py beats <musica>
```
Faz backup do edit-data. Sem `--palavras`, pega preço/"chegou"/"promo" da legenda. Desliga `soundDesign.transitions` (os whooshes vêm do capcut).
Depois: render normal (`helpers/render_gpu.py`). Conferir quadros em volta dos cortes + loudnorm -14.

## Limites conhecidos
- Transições usam a imagem real do lado que se move e congelam a outra metade (não há "sobra" de take).
- Desfoque forte sobre tecido esconde a peça: na Blackout preferir nível leve/medio e transições curtas (0,22–0,30s).
- Projeto Blackout com node_modules junction no remotion-base (4.0.482): os componentes novos funcionam nessa versão (trimBefore existe), mas o teste foi feito em 4.0.539.
