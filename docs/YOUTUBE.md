# Envio ao YouTube

O programa envia cada vídeo pronto como **privado com data marcada**: ele fica público sozinho na hora escolhida,
e até lá dá para revisar, mudar o texto ou apagar no YouTube Studio. Sempre marca uso de IA e "não é para crianças".

## Preparar (uma vez)
1. Em console.cloud.google.com, crie um projeto.
2. "APIs e serviços" → "Biblioteca" → ative a **YouTube Data API v3**.
3. "Google Auth Platform" (ou "Tela de permissão OAuth"): tipo **Externo**, preencha nome e e-mail,
   e publique o app (**Em produção**). Em "Teste" a autorização vence a cada 7 dias.
4. "Clientes" (ou "Credenciais") → criar cliente OAuth do tipo **App para computador** → baixe o JSON.
5. Renomeie para `youtube_client.json` e coloque na pasta do programa. Não envie esse arquivo a ninguém.
6. Rode `publicar.bat --login` e autorize o canal. No aviso de app não verificado, use "Avançado" → continuar.

## Usar
- `publicar.bat --simular` mostra títulos e horários sem enviar nada.
- `publicar.bat` envia o que está na fila.
- Com `YOUTUBE_AUTO=1` no `.env`, o envio acontece sozinho quando o vídeo fica pronto.

## Bom saber
- Só entram na fila os vídeos gerados das pastas do Drive **depois** desta atualização.
- Música já enviada não entra de novo na fila (cada formato conta à parte). O vídeo novo fica só no PC e aparece um aviso.
  Vídeo que ainda não foi enviado é trocado pela versão mais nova.
- A fila fica em `output\youtube\fila.json`. Não apague: os vídeos seriam enviados de novo.
- A miniatura do vídeo completo exige canal com telefone verificado.
- Com `YOUTUBE_AUTO=1`, não rode `publicar.bat` enquanto o programa estiver gerando vídeos.
