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
- As músicas já feitas ficam em `output\gerador\usadas.json`. Não apague: elas seriam geradas e cobradas de novo.
- Envie apenas músicas próprias ou com autorização.
