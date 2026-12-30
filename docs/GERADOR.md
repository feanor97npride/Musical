# Gerador noturno

Pega a próxima letra livre do `.docx`, gera a música (Treblo, o antigo Sonauto), as capas 16:9 e 9:16 (OpenAI) e a miniatura,
e deixa uma subpasta na entrada do Drive. O Drive automático do Musical faz o vídeo.

## Preparar (uma vez)
1. `.venv\Scripts\pip install -r requirements.txt`
2. No `.env`: `TREBLO_API_KEY`, `OPENAI_API_KEY`, `LYRICS_DOCX`, `DRIVE_INPUT_DIR`, `DRIVE_AUTO=1` (modelo em `.env.example`).
3. `.venv\Scripts\python -m engine.generate --simular` mostra a próxima música sem gastar.

## Usar
- Deixe o `iniciar.bat` aberto e rode `gerar.bat` (registro em `output\gerador.log`).
- Todo dia: Agendador de Tarefas do Windows, "Criar Tarefa Básica", diariamente, iniciar o `gerar.bat`.
- `SONGS_PER_RUN` define quantas músicas por noite.

## Bom saber
- Na primeira vez que o Drive automático liga, ele só registra o que já está na pasta.
- Se algo falhar, o que já foi pago fica em `output\gerador\` e é reaproveitado.
- Se o serviço recusar uma letra ou capa, ela vai para o fim da fila até você mudar o texto no documento
  (lista em `output\gerador\recusadas.json`). A noite segue com a próxima letra, a não ser que a música
  recusada já tenha sido paga; no máximo 3 recusas por noite. Outros erros (saldo, chave, internet) param a noite.
- Quando a noite termina com erro, chega um aviso no Telegram (se configurado no `.env`).
- Letra corrigida depois de uma falha vale na próxima tentativa, desde que a música ainda não tenha sido pedida.
- As músicas já feitas ficam em `output\gerador\usadas.json`. Não apague: elas seriam geradas e cobradas de novo.
- Envie apenas músicas próprias ou com autorização.

Se a capa for recusada depois de a música já ter sido paga, a música fica guardada em `output/gerador/` e o aviso diz onde. Mude o texto ou o tema da letra para ela voltar à fila: a música é reaproveitada.

## Gerar e publicar de uma vez
Com o `iniciar.bat` aberto, dê dois cliques em `gerar-e-publicar.bat`. Ele gera a música, espera os vídeos
ficarem prontos e agenda no YouTube. Precisa de `DRIVE_AUTO=1` no `.env`. Cada clique gasta crédito.
