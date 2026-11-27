# Conversa integrada — Codex e Claude Code

O preview possui um painel **Conversa**, com seleção entre Codex e Claude Code.
Os clientes usam seus próprios logins locais. Nenhuma credencial é colocada no navegador.
Esta integração não reutiliza automaticamente o histórico da conversa no aplicativo Codex ou Claude.

## Abrir

Execute `uv run python helpers/preview_server.py --root <pasta-do-projeto> --port 4820`
como no fluxo normal do Edvid, ou abra `Abrir-Edvid.cmd` e escolha a pasta dos vídeos.
O launcher também aceita uma pasta de edição existente pelo helper `open_editor.py --root <pasta>`.
Uma pasta nova recebe um subdiretório `edit`; projetos com state.json, edl.json ou project.md
são abertos no próprio diretório.

## Configuração

- Codex: CLI local instalada e autenticada; transporte oficial `codex app-server` via stdio.
- Claude Code: CLI instalada e autenticada; SDK oficial Python 0.2.174 em `.chat-venv`.
- Para preparar o runtime: `uv run python helpers/install_chat.py`.
- O runtime de chat é independente das dependências de vídeo. O comando normal do preview continua funcionando.
- O Codex consulta o catálogo da conexão e usa seu modelo padrão. Isso não altera o modelo geral do aplicativo.
- O modelo do Claude permanece o padrão de seu cliente. A disponibilidade só é confirmada por uma resposta concluída.

## Operação

Cada projeto mantém os dois históricos em `.edvid-chat.json`, com sessões separadas e persistentes.
Trocar a IA não apaga as mensagens nem os arquivos. O arquivo project.md contém as decisões compartilhadas.
O editor envia também o trecho selecionado e o tempo atual do player.
Um bloqueio de projeto impede duas respostas de edição concorrentes, inclusive em servidores locais separados.

## Padrões das OS locais

Quando a skill está instalada junto das pastas `*-os`, o painel informa aos dois agentes
o repositório local de clientes. Se a pasta de edição estiver dentro de uma OS, o caminho
da OS é identificado diretamente. Fora dela, o agente identifica o cliente pelo pedido
e pergunta quando houver dúvida. Isso é uma orientação ao agente, não um carregamento
integral nem uma sincronização de conversas privadas.

Antes de editar, o agente deve consultar as instruções da OS, os arquivos pertinentes de
`_contexto/`, tarefas e `marca/design-guide.md`, além de templates quando necessários.
Somente o cliente pertinente deve ser consultado. Não há cópia de padrões entre marcas
nem leitura de `.env` para esse fim. Atualizar os guias ou memórias da OS depende de
autorização e das regras locais; as decisões da edição continuam em `project.md`.

**Aplicar ajustes salvos** envia explicitamente ao agente escolhido os pedidos de preview_edits.json e preview_style.json.
O salvamento de uma escolha visual, sozinho, não significa que o filme foi renderizado.
As aprovações e perguntas do agente aparecem no próprio painel. Não há opção de ignorar todas as permissões.
O botão **Interromper** cancela o trabalho ativo. **Nova conversa** cria uma nova sessão sem apagar o histórico anterior.

## Instruções ao agente

Quando a conversa já estiver integrada, use o servidor existente: não abra outro preview nem inicie watchers externos.
Antes de editar, leia SKILL.md, project.md, state.json e os ajustes pendentes. Respeite estratégia e aprovação do corte.
Não toque nos vídeos originais nem na instalação da skill. Use os helpers e salve no diretório de edição.
Atualize state.json somente depois de verificar os arquivos novos. A resposta deve distinguir escolhas salvas,
render em andamento e resultado concluído.

## Limites

O servidor escuta apenas em 127.0.0.1. O chat exige origem local e um token temporário para operações.
As permissões dos agentes e as configurações gerenciadas dos clientes continuam valendo.
As ferramentas permitidas ao Claude nesta integração são leitura, busca, escrita, edição, comandos locais e perguntas;
não são habilitadas ferramentas de navegação do Chrome ou delegação.
Sessões internas não recebem automaticamente os conectores e o contexto desta conversa do aplicativo Codex.

## Verificação

Há testes em `tests/test_chat_bridge.py` e `tests/test_chat_http.py` para isolamento de histórias,
continuidade, rejeição de pedidos não suportados, aprovações, falhas, concorrência e origem das solicitações.
Testes ao vivo adicionais validaram resposta, retomada de contexto e criação de arquivos de teste nos dois clientes.
