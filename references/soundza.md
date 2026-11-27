# Soundza direto no Edvid

Use para músicas prontas completas e efeitos no fluxo do Edvid. A ligação é
pela API oficial, com `helpers/soundza_audio.py`, sem Lume ou plugin no chat.

## Conexão gratuita, uma vez

```powershell
uv run python helpers/soundza_audio.py connect
uv run python helpers/soundza_audio.py status --verify
```

Também há `Conectar Soundza.cmd` na raiz do Edvid. O helper abre a autorização:
Eduardo entra na conta gratuita e aprova. A chave fica no `.env` da skill,
preservando outras configurações. Nunca pedir a chave no chat, imprimir seu
valor ou copiá-la para a pasta do cliente. Para agentes, `connect --no-browser`
mostra `url` e `code` em `awaiting_user` e acompanha por até dez minutos.
Só afirmar conectado após `status --verify` concluir. Sem conta, há busca com
metadados limitados; prévia por API e download exigem conexão.

## Músicas completas

Na fase de áudio do vídeo aprovado, derive o estilo da marca, assunto, ritmo
dos cortes e presença de locução. Para música pronta, prefira Soundza ao
Treblo pago e ao Openverse generalista neste fluxo. Confira primeiro a
biblioteca existente. `elements.musicAI=false` trata apenas de geração por IA;
respeite a escolha explícita de ficar sem trilha.

```powershell
uv run python helpers/soundza_audio.py search "fashion house" --min-duration 60 --count 3 --save "<edit>/soundza-musicas.json"
uv run python helpers/soundza_audio.py download ID --out "<edit>/remotion/public/trilha.mp3" --search-id SEARCH_ID --attach "<edit>/remotion/public/edit-data.json"
```

A busca pede `music`, `form=track` e `vocals=none`, excluindo amostras curtas e
formas diferentes retornadas. Ajuste duração mínima ao vídeo; `--vocals any`
permite voz. Confira candidatos se `relaxed_filters` não estiver vazio.
Pesquise em inglês quando ampliar resultados; apresente até três sugestões
em português com duração, estilo e links de audição. Se já autorizado a
escolher a trilha, selecione pela adequação e confira a mixagem ouvindo.
Metadados e medidores não comprovam qualidade musical.

Use o `search_id` da busca quando presente, ou omita `--search-id`. O helper
baixa o arquivo de qualidade completa do provedor, nunca a prévia, e valida
com FFmpeg/FFprobe. Prepara MP3, WAV ou FLAC estéreo a 48 kHz. A conversão não
melhora a qualidade original. Não sobrescreve áudios: escolha outro nome se
já houver trilha no projeto. Os arquivos ficam na pasta `edit` da edição.

`--attach` ativa `soundtrack.enabled` e o caminho relativo, preservando outras
opções e volume zero. Sem volume anterior, começa em 0.0445. Cria backup do
edit-data.json; não altera cortes, legendas, imagens ou templates. Use na fase
adequada, preservando aprovação e a mixagem/loudnorm existentes.

## Efeitos sonoros

```powershell
uv run python helpers/soundza_audio.py search "short airy whoosh" --type sfx --max-duration 2 --count 3 --save "<edit>/soundza-efeitos.json"
uv run python helpers/soundza_audio.py download ID --out "<edit>/remotion/public/sfx/soundza-whoosh.wav"
```

Posicione no `sfxCues` existente, usando seu esquema e os tempos reais do
visual. Meça o pico e ouça junto da voz e música. O helper não inventa tempos.

## Registro e limites

Ao lado do áudio, `<arquivo>.soundza.json` guarda fonte, autor, licença, data,
duração medida e SHA-256, sem chave. `.soundza/` guarda só metadados de
downloads, com limite de 500 IDs. Limites temporários são informados sem
repetir pedidos continuamente. Esta integração não usa geração paga.

Antes de reutilizar a biblioteca, ao menos mensalmente, confira retiradas:

```powershell
uv run python helpers/soundza_audio.py audit --since 2026-11-03
```

Compare IDs retirados com `.soundza/downloads.json` e deixe de reutilizá-los.
A API pede remoção dos áudios listados; revise as fontes com Eduardo. O helper
não apaga arquivos de projetos ou masters automaticamente. Não redistribua
áudios avulsos. Inclua `Powered by Soundza` com link nos créditos da ferramenta
e preserve a fonte nas entregas. Evite avisos genéricos de licença na edição.

Fontes: https://soundza.com/developers e https://soundza.com/openapi.json.
Integração escrita em 3 de novembro de 2026.
