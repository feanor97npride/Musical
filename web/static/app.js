const form = document.getElementById("form");
const submit = document.getElementById("submit");
const preview = document.getElementById("preview");
const result = document.getElementById("result");
const stage = document.getElementById("stage");
const detail = document.getElementById("detail");
const output = document.getElementById("output");
const output2 = document.getElementById("output-2"); // segundo formato do preset full
const jobProgress = document.getElementById("job-progress");
const serverInput = document.getElementById("server");
const tokenInput = document.getElementById("token");
const SERVER_KEY = "lyricVideo.server";
const JOB_KEY = "lyricVideo.job";
const NEXT_KEY = "lyricVideo.next"; // o formato que falta no preset full, para voltar depois de recarregar
const FIXED_SERVER = "https://whimsical.musicas.space"; // único endereço que o link do iniciador pode preencher
let timer = null;
let failures = 0; // falhas de rede seguidas: a página só desiste depois de algumas
let presetNext = null; // formato extra do preset escolhido (presets.js); null = nenhum
let chainNext = null; // formato extra do envio em andamento: criado depois que o primeiro job termina

try { serverInput.value = localStorage.getItem(SERVER_KEY) || ""; } catch (error) { /* navegador sem armazenamento */ }
serverInput.addEventListener("change", () => {
  try { localStorage.setItem(SERVER_KEY, serverInput.value.trim()); } catch (error) { /* nada a fazer */ }
});

// link do iniciador: #server=<endereço fixo> preenche o campo (sem gravar no localStorage)
(function applyServerFromHash() {
  const value = new URLSearchParams(location.hash.slice(1)).get("server");
  if (!value) return;
  history.replaceState(null, "", location.pathname + location.search);
  if (value !== FIXED_SERVER) return;
  serverInput.value = value;
  const notice = document.getElementById("hash-notice");
  notice.textContent = "Servidor preenchido por link: " + value + ". Se você não abriu pelo iniciador, não digite a senha.";
  notice.hidden = false;
  document.querySelector("details.server").open = true; // o aviso fica dentro de "Servidor e senha"
})();

function api(path, options = {}) {
  const base = serverInput.value.trim().replace(/\/+$/, "");
  const headers = { ...(options.headers || {}) };
  if (tokenInput.value) headers["X-Access-Token"] = tokenInput.value;
  return fetch(base + path, { ...options, headers });
}

function show(message, isError) {
  result.classList.add("visible");
  if (stage.textContent !== message) stage.textContent = message; // mesmo texto não é relido pelo leitor de tela
  stage.className = isError ? "stage error" : "stage";
  stage.setAttribute("aria-live", isError ? "assertive" : "polite"); // erro é anunciado logo
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const chained = presetNext; // lido antes do primeiro await: a prévia zera presetNext antes de enviar
  submit.disabled = preview.disabled = true;
  output.innerHTML = "";
  output2.innerHTML = "";
  show("Enviando...");
  detail.textContent = "";
  let response;
  try {
    response = await api("/jobs", { method: "POST", body: new FormData(form) });
  } catch (error) {
    finish();
    show("Não consegui enviar. Confira o endereço do servidor e a conexão.", true);
    return;
  }
  if (!response.ok) return failure(response);
  const body = await response.json();
  rememberJob(body.id);
  chainNext = chained;
  rememberNext(chained);
  track(body.id);
  result.scrollIntoView({ block: "nearest", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
});

// prévia: envia o mesmo formulário com o trecho de 0 a 30 s; o FormData é montado na hora do envio,
// então dá para limpar o trecho logo em seguida e um envio normal não sai com 30 s por engano
preview.addEventListener("click", () => {
  const fields = ["cuts", "clip_start", "clip_end"].map((name) => form.elements[name]); // cuts é um grupo de rádios
  const saved = fields.map((field) => field.value);
  const set = (values) => {
    fields.forEach((field, index) => { field.value = values[index]; });
    // valor mudado por código não dispara "input": avisa a validação do trecho (forms.js)
    for (const name of ["clip_start", "clip_end"]) form.elements[name].dispatchEvent(new Event("input", { bubbles: true }));
  };
  set(["", "0", "30"]); // prévia é um trecho só: não junta com cortes
  const chosen = presetNext; // a prévia não cria o segundo formato do preset
  presetNext = null;
  form.requestSubmit();
  presetNext = chosen;
  set(saved); // devolve o que o usuário tinha digitado
});
