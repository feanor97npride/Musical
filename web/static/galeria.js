// galeria dos vídeos prontos: lista os MP4 de output/ e deixa ver, baixar ou apagar (usa api do app.js e download do entrega.js)
(function () {
  const list = document.getElementById("gallery-list");
  const status = document.getElementById("gallery-status");

  function button(text, action) {
    const element = document.createElement("button");
    element.type = "button";
    element.textContent = text;
    element.addEventListener("click", action);
    return element;
  }

  function galleryItem(item) {
    const base = `/galeria/${encodeURIComponent(item.slug)}/${encodeURIComponent(item.name)}`;
    const li = document.createElement("li");
    const label = document.createElement("span");
    label.textContent = `${item.title} · ${new Date(item.created_at).toLocaleString("pt-BR")} · ${item.size_mb} MB`;

    // o vídeo abre dentro da linha; o botão fecha de novo (o fetch leva a senha, um src comum não levaria)
    const watch = button("Ver", async () => {
      const open = li.querySelector("video");
      if (open) return open.remove();
      const response = await api(`${base}/video`);
      if (!response.ok) return (status.textContent = "Não consegui abrir este vídeo.");
      const video = Object.assign(document.createElement("video"), { controls: true, src: URL.createObjectURL(await response.blob()) });
      li.append(video);
    });
    const save = button("Baixar", () => download(`${base}/video`, item.name));
    const remove = button("Apagar", async () => {
      if (!confirm(`Apagar "${item.title}" do computador? Somem o vídeo e os cortes dessa música.`)) return;
      const response = await api(`/galeria/${encodeURIComponent(item.slug)}`, { method: "DELETE" });
      if (response.status === 409) return (status.textContent = "Esta música ainda está sendo gerada. Apague depois que terminar.");
      if (!response.ok) return (status.textContent = "Não consegui apagar este vídeo.");
      loadGallery();
    });
    li.append(label, watch, save, remove);
    return li;
  }

  async function loadGallery() {
    try {
      const response = await api("/galeria");
      if (!response.ok) throw new Error(String(response.status));
      const items = await response.json();
      list.replaceChildren(...items.map(galleryItem));
      status.textContent = items.length ? "" : "Nenhum vídeo pronto ainda.";
    } catch (error) {
      list.replaceChildren();
      status.textContent = "Não consegui carregar os vídeos. Confira o endereço e a senha do servidor.";
    }
  }

  document.getElementById("gallery-refresh").addEventListener("click", loadGallery);
  // a senha ou o endereço podem mudar depois do primeiro carregamento: a lista tenta de novo
  document.getElementById("token").addEventListener("change", loadGallery);
  document.getElementById("server").addEventListener("change", loadGallery);
  loadGallery();
})();
