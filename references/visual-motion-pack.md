# Visual motion pack

Original Remotion/JavaScript implementation inspired by the functional catalogue of jub0t/Concat (reviewed commit 1d04d14). No Rust, shader, font, image or preset files from Concat are redistributed. This pack does not install Concat, its native engine or its MCP server.

Shortform templates now offer premium-clean, premium-editorial, premium-fashion, premium-bold, premium-marker and premium-focus, in addition to the existing styles. Highlights: none/color/underline/marker/pop/outline. Font scale .6 to 1.5; bottom position .08 to .65 of height. These extra controls apply only to the six premium styles. Existing styles retain their implementations.

Motion transitions: none/dissolve/fade-black/slide/iris/zoom-blur/glitch/light-leak. Duration .08-.8 seconds, intensity 0-1. They blend the outgoing and incoming cut pictures with edge holds, preserving the approved audio and exact project duration; they do not recover handles from source footage. Put timing in edit-data.motion.at (seconds) for selected cuts; otherwise segment boundaries are used. Keep them optional, particularly on fashion footage, where blur and color effects obscure fabric. They affect the base picture; captions and headline stay above. Other inserts are covered during the transition window.

After scaffold and the saved preview style, run `uv run python helpers/apply_visual_style.py --edit-dir <edit> --dry-run`, then without --dry-run. This writes only captions and motion settings, with version backups; it never retimes the cut. It saves choices in state.json and marks the video as awaiting render. Render Phase 2 and update state.json only after the new video exists. Preview demonstrations are illustrative; the current video does not change until rendered. Do not say choices are applied to the actual film before rendering.

Use --edit-data for nonstandard project paths. Old projects need the new template modules and reviewed Main.tsx integration, never overwrite a client's CustomGraphics.tsx. If both legacy transitions and motion are selected, choose one system per cut; do not stack by default. The previous Claude transitions and SFX remain available.

New selection JSON example:
{"captions":"premium-editorial","accent":"#c79763","motion":{"transition":"dissolve","durationSec":0.3,"intensity":0.6},"highlight":{"style":"underline","words":["novidade"]},"typography":{"scale":1,"position":0.21}}

When building public/caption data, preserve real names and prices. Preview panel: save and reply in the current chat so the agent processes preview_style.json, as in the existing Edvid workflow. No background rendering is implied.

## Refined typography preference

The six premium style IDs now share the compact stacked layout of the original Empilhada. Use Poppins 400-700 with restrained italic and an optional single serif accent, short groups of up to six words on at most three lines, no uppercase conversion, opaque caption cards or heavy strokes. Keep the original stacked style unchanged. Word highlights remain optional, with subtle pulses and translucent markers. User prefers captions that support the footage instead of dominating it.

## Pencil outline accents

Six additional highlight IDs for the refined stacked variants: pencil-orange / pencil-beige (oval), pencil-double-orange / pencil-double-beige (double loop), pencil-box-orange / pencil-box-beige (hand-drawn box). Orange #F07A2B, beige #D9BC94 are fixed per option; the general accent picker does not recolor these pencil presets. Thin animated strokes, no additional SFX. Explicitly selected words keep their contour until the phrase ends; with an empty word list, the contour follows the active word. Original StackedCaptions and its green PencilOutline remain unchanged.

## Fonte da palavra grande nos destaques
Nos estilos premium, `captions.highlight.font: "solo"` desenha as palavras de `highlight.words` com o visual da palavra grande da Empilhada original: Poppins Black (900), degradê branco, sombra projetada e 1,12x o tamanho da linha. Funciona com os contornos a lápis e com cor/sublinhado; o marcador translúcido mantém a fonte normal. Sem o campo, nada muda. `apply_visual_style.py` preserva o valor ao reaplicar o estilo. Pedido do Eduardo em 24/10/2026 (Matheus Reel 02). `captions.highlight.fill: "accent"` pinta essas palavras na cor do destaque (`highlight.color`) em vez do degradê branco — o Matheus Reel 02 usa laranja #EA3401.

Som do destaque por projeto: para trocar o som do lápis/destaque de uma marca só num vídeo, copie o arquivo para `public/sfx/brandpack/` do projeto e aponte `manifest.json` → `<marca>.pencil`/`highlight` para ele (com `duration`). O Matheus Reel 02 usa `caption-click.mp3` (o clique da palavra grande da Empilhada), porque o som sintetizado foi reprovado.

## Palavra grande com contorno
Na Empilhada original (`stacked`), `captions.soloOutline` aceita `green` (padrao), `orange` ou `beige`. Use no editor **Contorno da palavra grande > Cor do risco de lapis**. Altera somente a cor do risco em SOLO_OUTLINE; preserva fonte, escala, geometria, animacao, sons e selecao de palavras do caption-cues.json. E independente do tratamento das palavras dentro de frases nos novos estilos.

Contornos fortes para marcas: `soloOutline: "matheus"` usa laranja #EA3401 (preferencia salva do cliente); `"blackout"` usa bege intenso #C9A477 (variacao proposta); `"rafaela"` usa dourado #D4AF37 (solicitado pelo usuario). Os tres usam espessura 13, contra 9 das cores anteriores. Aplicacao somente por escolha explicita, sem alterar projetos existentes automaticamente.

## Conjuntos sonoros
`edit-data.json.soundDesign`: `{ "profile":"matheus|blackout|rafaela", "mode":"off|discreet|marked", "volume":0.65, "transitions":true, "highlights":true }`. Ausencia preserva sons antigos. `off` silencia efeitos de legenda e Sfx (voz e trilha continuam). Selecionar conjunto e presenca na aba Estilo; botoes de previa tocam WAVs originais locais. Copiar `public/sfx/brandpack/` inteiro ao criar um projeto. SoundDesign sincroniza o lapis com SOLO_OUTLINE em start+2 frames, SOLO_BIG na entrada e tratamentos premium nas palavras selecionadas; captions.sfx.enabled=false tambem silencia destaques. Transicoes novas usam motion.at ou cortes reais, nao cortes inventados. Prioridade para palavras em colisao de 250ms, intervalo minimo 750ms entre efeitos e 1.25s entre transicoes. Limites de volume conservadores, sem promessa de ducking automatico: conferir com a voz real antes de entregar. Os arquivos sao sintese original local, sem amostras externas. Configuracoes apenas se aplicam ao filme apos render da Fase 2.
