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
- Se o envio automático falhar, chega um aviso no Telegram (um só por tipo de falha) e o programa, enquanto
  estiver aberto, tenta de novo a cada 30 minutos.

## Bom saber
- Só entram na fila os vídeos gerados das pastas do Drive **depois** desta atualização.
- Música já enviada não entra de novo na fila (cada formato conta à parte). O vídeo novo fica só no PC e aparece um aviso.
  Vídeo que ainda não foi enviado é trocado pela versão mais nova.
- A fila fica em `output\youtube\fila.json`. Não apague: os vídeos seriam enviados de novo.
- A miniatura do vídeo completo exige canal com telefone verificado.
- Pode rodar `publicar.bat` com o programa aberto: se um envio já estiver em andamento, ele só avisa e sai.
- Se um envio for interrompido e o horário marcado já tiver passado, o vídeo ganha o próximo horário livre.
- Se o YouTube recusar um vídeo (título inválido, por exemplo), os outros seguem. O recusado só é tentado de novo
  quando você roda `publicar.bat`.

## Mix (várias músicas num vídeo longo)
- `mix.bat --simular` mostra quais músicas entrariam.
- `mix.bat` junta até 12 vídeos completos (16:9) que ainda não entraram em mix e põe na fila com um capítulo
  por música. `mix.bat --max 6` limita a quantidade (3 a 12). Com menos de 3 músicas novas ele não monta nada;
  `mix.bat --repetir` aceita as já usadas. Vídeos antigos (30 quadros por segundo) são convertidos na hora.
- Com `MIX_AUTO=5` no `.env`, o programa monta um mix sozinho a cada 5 músicas novas. As que já existiam
  quando ele foi ligado não contam (ficam em `output\mix\antigas.json`); use o `mix.bat` para elas.
- Só entram músicas que ainda têm pasta no Drive de entrada; com o Google Drive fechado, o mix não é montado. Os arquivos ficam em `output\mix`.
- Não gasta crédito de música nem de imagem.

## Coletânea (músicas escolhidas sobre cenas calmas)
- `coletanea.bat` monta um vídeo longo com as músicas e as cenas que você colocar na pasta `coletanea`.
  Na primeira vez ele só cria as subpastas `musicas` e `cenas`.
- A ordem é automática, sem numerar nada. As músicas seguem a lista de `coletanea\ordem.txt` (um título por
  linha; mude as linhas para mudar a ordem). As que não estão na lista vão para o fim. O nome do arquivo só precisa
  conter o título. As pastas feitas pelo gerador, com `musica.mp3` dentro, podem ser copiadas inteiras.
- As cenas vão da mais clara para a mais escura.
- Cenas com menos de 7 segundos passam em câmera lenta, para a repetição não cansar.
- Quem quiser escolher à mão pode começar o nome com um número: os numerados vêm primeiro.
- Músicas: MP3, WAV, M4A ou o MP4 baixado do YouTube Studio. Cenas: clipes de 3 segundos ou mais, ou imagens.
- O programa iguala o volume, suaviza as passagens, repete cada cena sem emenda e apaga aos poucos no final.
  As cenas são divididas entre as músicas e trocam junto com elas.
- `coletanea.bat --simular` só mostra a ordem.
- Letra na tela: com o vídeo pronto, rode `coletanea-letra.bat`. Ele grava uma cópia (`-letra.mp4`) com um verso por
  vez, sem refazer as cenas. Os tempos vêm do vídeo que o programa já fez da música (`output`). Sem ele, a letra vem
  de `coletanea\letras\<título>.txt`, de dentro do MP3 (Suno) ou, por último, do áudio, e aí ele para e pede revisão.
- O vídeo e a lista de minutos (`.txt`) saem em `coletanea\pronto`. **Nada vai para a fila do YouTube**: envie
  pelo YouTube Studio e marque o uso de IA. Não gasta crédito.
- Medido em 30/12/2026, máquina de 4 processadores sem placa de vídeo: 16 músicas e 8 cenas (1 hora) em 6 minutos.
  Não medido no Windows.
