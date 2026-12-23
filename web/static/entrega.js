// entrega do job pronto: vídeos, pacote para postar (ZIP) e o segundo formato do full (usa app.js e acompanhar.js)

// enquanto outro envio é acompanhado, baixar o anterior não mexe no andamento na tela
const mine = (id) => tracked === null || tracked === id;

// o id só é esquecido depois que a entrega dá certo: se a conexão cair no meio, dá para tentar de novo
async function deliver(id, job, box) {
  try {
    if (job.kind === "letra") { // letra pelo áudio: vai para o campo de letra (letra-auto.js)
      if (await loadLetra(id)) forgetJob();
      return;
    }
    // full: o segundo formato é pedido antes de baixar o primeiro vídeo, para a queda não o perder
    const second = chainNext ? await createNext(id) : null;
    let shown = false;
    try {
      shown = await showVideo(id, job.videos, box);
    } catch (error) {
      if (!second?.id) throw error;
    }
    if (second?.id) { // o primeiro fica com o botão de tentar de novo enquanto o segundo é gerado
      const again = () => showVideo(id, job.videos, box).catch(() => {});
      if (!shown) offerRetry(box, "Tentar baixar o primeiro vídeo de novo", again);
      return track(second.id, output2);
    }
    if (!shown) return offerRetry(box, "Tentar baixar de novo", () => track(id, box)); // servidor respondeu com erro
    forgetJob();
    if (job.message) detail.textContent = job.message; // aviso da cópia para o Drive, se houve
    if (second?.error) detail.textContent = "O segundo formato não foi criado: " + second.error;
  } catch (error) {
    finish();
    show("Ficou pronto, mas a conexão caiu antes de baixar.", true);
    offerRetry(box, "Tentar baixar de novo", () => track(id, box));
  }
}

// preset full: o servidor cria o segundo formato com a mesma letra e o mesmo MP3
async function createNext(id) {
  const response = await api(`/jobs/${id}/variante`, { method: "POST", body: new URLSearchParams(chainNext) });
  if (response.status === 401) return null; // sem a senha nada é entregue: o pedido fica guardado
  if (response.status >= 500) throw new Error(String(response.status));
  const body = await response.json().catch(() => ({}));
  chainNext = null;
  rememberNext(null);
  if (!response.ok) return { error: body.detail || "erro " + response.status };
  rememberJob(body.id); // se a página recarregar agora, o segundo formato volta no acompanhamento
  return { id: body.id };
}

// box é onde a entrega aparece: o resultado principal (output) ou o segundo formato do preset full (output-2)
async function showVideo(id, videos, box = output) {
  if (videos.length > 1) return showCuts(id, videos, box);
  const response = await api(`/jobs/${id}/video`);
  if (!response.ok) {
    if (mine(id)) await failure(response);
    return false;
  }
  const url = URL.createObjectURL(await response.blob());
  if (mine(id)) {
    finish();
    show("Vídeo pronto");
    detail.textContent = "";
  }
  box.innerHTML = "";
  const video = document.createElement("video");
  video.controls = true;
  video.src = url;
  const link = document.createElement("a");
  link.className = "download";
  link.href = url;
  link.download = "lyric-video.mp4";
  link.textContent = "Baixar MP4";
  box.append(video, packButton(id), link);
  box.querySelector("button").focus(); // o foco vai para o pacote: o leitor de tela anuncia o resultado
  return true;
}

function showCuts(id, names, box = output) {
  if (mine(id)) {
    finish();
    show(names.length + " cortes prontos");
    detail.textContent = "";
  }
  box.innerHTML = "";
  box.append(packButton(id), ...names.map((name, index) => {
    const link = document.createElement("button");
    link.type = "button";
    link.className = "download";
    link.textContent = `Baixar corte ${index + 1} de ${names.length}`;
    link.addEventListener("click", () => download(`/jobs/${id}/video?n=${index}`, name));
    return link;
  }));
  box.querySelector("button").focus(); // o foco vai para o primeiro download: o leitor de tela anuncia o resultado
  return true;
}

// o pacote traz as cópias prontas para subir e o postar.txt com os textos de cada parte
function packButton(id) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "primary";
  button.textContent = "Baixar pacote para postar (ZIP)";
  button.addEventListener("click", () => download(`/jobs/${id}/pacote.zip`, "pacote.zip"));
  return button;
}

// o download passa pelo fetch para levar a senha no cabeçalho; um link comum não levaria
async function download(path, name) {
  try {
    const response = await api(path);
    if (!response.ok) return failure(response);
    const link = Object.assign(document.createElement("a"), { href: URL.createObjectURL(await response.blob()), download: name });
    link.click();
  } catch (error) {
    show("Não consegui baixar. Confira a conexão com o servidor.", true);
  }
}

resume(); // envio feito antes de recarregar a página
