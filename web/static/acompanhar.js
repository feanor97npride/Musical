// acompanhamento do envio: guarda o id no navegador, consulta o andamento, retoma e cancela (usa globals de app.js)
let tracked = null; // envio sendo acompanhado ou entregue agora; null = nenhum
let lastBox = null; // onde o último envio acompanhado aparece (output ou output-2)

// o id do envio fica no navegador para a página retomar após recarregar; o estado continua no servidor
function rememberJob(id) { try { localStorage.setItem(JOB_KEY, id); } catch (error) { /* sem armazenamento: não retoma */ } }
function forgetJob() { try { localStorage.removeItem(JOB_KEY); localStorage.removeItem(NEXT_KEY); } catch (error) { /* nada a fazer */ } }
function rememberNext(next) { try { localStorage.setItem(NEXT_KEY, JSON.stringify(next)); } catch (error) { /* sem armazenamento: não volta o segundo formato */ } }
function recallNext() { try { return JSON.parse(localStorage.getItem(NEXT_KEY)); } catch (error) { return null; } }
function recallJob() { try { return localStorage.getItem(JOB_KEY); } catch (error) { return null; } }

function finish() {
  clearInterval(timer);
  timer = tracked = null;
  jobProgress.hidden = true;
  submit.disabled = preview.disabled = false;
}

async function failure(response, body) {
  body = body || await response.json().catch(() => ({}));
  finish();
  if (response.status === 401 && !tokenInput.value) { // a senha não fica salva: depois de recarregar, é preciso digitar
    document.querySelector("details.server").open = true;
    return show(recallJob() ? "Digite a senha de acesso para continuar acompanhando o envio." : "Digite a senha de acesso.", true);
  }
  const text = typeof body.detail === "string" ? body.detail : "Confira os campos do formulário e tente de novo.";
  show(body.detail ? text : "O servidor respondeu com erro " + response.status, true);
}

function offerRetry(box, text, action) {
  box.querySelector(".retry")?.remove();
  const button = Object.assign(document.createElement("button"), { type: "button", className: "secondary retry", textContent: text });
  button.addEventListener("click", action);
  box.prepend(button);
}

function track(id, box = output) {
  clearInterval(timer);
  tracked = id;
  lastBox = { id, box };
  failures = 0;
  submit.disabled = preview.disabled = true; // enquanto este envio roda, não dá para mandar outro
  box.querySelector(".retry")?.remove();
  timer = setInterval(() => poll(id, box), 2000);
  poll(id, box);
}

// retoma o envio guardado: ao abrir a página e quando a senha ou o endereço mudam
function resume() {
  const pending = recallJob();
  if (!pending || submit.disabled) return; // nada guardado, ou já há um envio em andamento
  chainNext = recallNext(); // o segundo formato do preset full também volta
  track(pending, lastBox?.id === pending ? lastBox.box : output);
}

async function poll(id, box = output) {
  const stale = () => id !== tracked || !timer; // resposta atrasada, ou a entrega já começou
  let job;
  try {
    const response = await api(`/jobs/${id}`);
    const body = await response.json().catch(() => ({}));
    if (stale()) return;
    if (response.status === 404 && body.detail === "job não encontrado") { // o servidor reiniciou: a fila fica só na memória
      forgetJob();
      finish();
      show("O servidor reiniciou e perdeu este envio. Envie de novo.", true);
      return;
    }
    // 404 de outra origem (endereço vazio) ou erro do túnel: não é motivo para esquecer o envio
    if (response.status === 404 || response.status >= 500) throw new Error(String(response.status));
    if (!response.ok) return failure(response, body);
    job = body;
    failures = 0;
  } catch (error) {
    if (stale()) return;
    failures += 1;
    if (failures < 5) return; // uma falha de rede não para o acompanhamento (cerca de 10 s seguidos param)
    finish();
    show("Não consegui falar com o servidor. Confira o endereço e a conexão.", true);
    offerRetry(box, "Tentar de novo", () => track(id, box));
    return;
  }
  if (job.status === "error") {
    forgetJob();
    finish();
    show("Falhou: " + job.stage, true);
    detail.textContent = job.message;
  } else if (job.status === "done") {
    clearInterval(timer);
    timer = null; // "tracked" continua: a entrega (entrega.js) ainda está em andamento
    await deliver(id, job, box);
  } else {
    show(job.total ? `Etapa ${job.step} de ${job.total}: ${job.stage}` : job.stage + "...");
    detail.textContent = job.message;
    jobProgress.value = job.progress;
    jobProgress.hidden = !job.total;
  }
}

// cancelar: aparece enquanto um envio roda (o submit fica desabilitado); cancela o job guardado no navegador
const cancelButton = Object.assign(document.createElement("button"), { type: "button", className: "secondary", textContent: "Cancelar geração", hidden: true });
result.append(cancelButton);
new MutationObserver(() => { cancelButton.hidden = !submit.disabled; }).observe(submit, { attributes: true, attributeFilter: ["disabled"] });
cancelButton.addEventListener("click", async () => {
  const id = recallJob();
  if (!id) return;
  const response = await api(`/jobs/${id}/cancelar`, { method: "POST" });
  if (!response.ok) return failure(response);
  show("Cancelando...");
});

tokenInput.addEventListener("change", resume);
serverInput.addEventListener("change", resume);
