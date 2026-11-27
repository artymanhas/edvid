# Perfil GPU do Edvid

Configurado e validado em 28/10/2026: NVIDIA GeForce RTX 2060 de 6 GB,
driver 617.42, PyTorch 2.8.0 + CUDA 12.8, CPU Ryzen 5 5600 e 32 GB de RAM.

## Fluxo padrão

- Fase 1: `helpers/render.py` usa H.264 NVENC. A detecção faz uma codificação real,
  não apenas uma busca na lista do FFmpeg. NVDEC é usado nas fontes compatíveis.
  Permanecem os filtros de cor em 8 bits, fades de 30 ms, concat por cópia e normalização.
- Transcrição: WhisperX usa CUDA/float16; a sessão de Whisper é liberada antes do
  alinhamento para evitar dois modelos grandes ocupando a VRAM ao mesmo tempo.
  Em falta de memória, reduz o lote de 8 para 4, 2 ou 1 sem trocar a qualidade do modelo.
- Recorte de pessoa: o helper existente `person_matte.py` já seleciona CUDA nesta máquina.
  A máscara e a exportação ProRes com alpha continuam preservadas. Não trocar alpha por H.264.
- Fase 2: usar **`helpers/render_gpu.py`**, não o render simples sem perfil GPU.
  Ele ativa Chromium ANGLE e NVENC, com até 4 tarefas de captura simultâneas.
- Exportação social: `helpers/encode_social.py` usa NVDEC, escala/padding CUDA e NVENC
  nas fontes suportadas. Quando um filtro/fonte for incompatível, mantém os filtros de
  CPU e ainda usa NVENC na codificação. A saída continua H.264 1080×1920, Rec.709 e AAC.
- Grade isolado: `helpers/grade.py` também usa NVENC em vez de libx264 quando disponível.

## Render visual

```text
uv run python <skill>/helpers/render_gpu.py <edit>/remotion Reels -o <edit>/remotion/out/render.mp4
```

Para horizontal, trocar `Reels` pela composição `Longform`. O helper aceita os
argumentos adicionais do Remotion, incluindo `--frames=0-30`, `--concurrency=2`
ou `--video-bitrate=24M`. O padrão de bitrate é 16M para a saída de composição Full HD;
ajustar conforme resolução, fps e material. Não confundir CQ/CRF com bitrate.

Não passar `--crf` ao NVENC. Não renderizar por cima de um arquivo existente: usar
um nome temporário ou uma nova revisão, conferir e então atualizar a entrega autorizada.
O áudio final mantém o fluxo de mixagem e loudnorm existente; a GPU não substitui essa etapa.

O diagnóstico detalhado fica junto da saída, em `.gpu.log`, sem despejar centenas de
linhas no contexto da IA. Ler apenas erros ou as linhas de encoder necessárias.

## Projetos antigos

NVENC no Remotion para Windows requer a família com suporte introduzido em 4.0.484.
O helper atualiza projetos anteriores ao mínimo para a versão testada **4.0.539**,
mantendo todos os pacotes Remotion alinhados e fazendo backup do manifesto, lockfile
e configuração antes. Não altera componentes, CustomGraphics.tsx, cortes ou vídeos aprovados.
Projetos com versões mais novas não são rebaixados. Projetos antigos só são preparados
quando o helper é chamado neles; não foi feita migração em massa das OS.

Os modelos shortform e longform novos já usam 4.0.539 com ANGLE e aceleração habilitados.

## Limites reais

Priorizar a placa significa usar as etapas compatíveis, não manter o gráfico de GPU
em 100%. Cor HDR/LOG, certas operações de imagem, Haar/OpenCV, áudio, leitura de arquivos
e parte do navegador continuam usando CPU. NVENC e NVDEC aparecem em motores próprios
do Gerenciador de Tarefas. Não alterar relógios, limites térmicos ou driver global.
Codex e Claude continuam na nuvem; a placa acelera as ferramentas locais de vídeo.

## Verificação realizada

- Codificação NVENC e decodificação NVDEC reais após a atualização do driver.
- Exportação CUDA com saída yuv420p, SAR 1:1, H.264 e todas as tags Rec.709/TV.
- Render visual Full HD de 60 quadros, com vídeo, animação e áudio posicionado;
  diagnóstico confirmou `h264_nvenc, hardware accelerated: true`. A montagem final
  usa cópia do vídeo, mesmo quando seu log informa um encoder de CPU não executado.
- Transcrição real de áudio de teste com CUDA/float16 e alinhamento concluído.
- Corte de teste com grade, duas partes e áudio, mantendo duração e tags Rec.709.

Referências: [NVENC no Remotion](https://www.remotion.dev/docs/hardware-acceleration),
[GPU no Chromium/Remotion](https://www.remotion.dev/docs/gpu),
[FFmpeg com NVIDIA](https://docs.nvidia.com/video-technologies/video-codec-sdk/13.1/ffmpeg-with-nvidia-gpu/index.html).
