/* Cobertura da tradução: cole no console do Chrome com o WanGP aberto (ou rode pelo Claude in Chrome).
   Abre cada aba e sub-aba, espera renderizar, e devolve o texto em inglês que ficou sem tradução,
   incluindo o que os iframes (Showrunner, Motion Designer) informarem.
   Não clica em nada além das abas, e pula as abas que trocam o modelo (Texto para vídeo / imagem). */
(async function wangpPtbrCoverage(skipTabs = /^(Texto para vídeo|Texto para imagem|Text to Video|Text to Image)$/) {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const api = window.__wangpPtbr;
  if (!api) return { error: "tradutor não está carregado nesta página" };

  // Abre todas as abas, de fora para dentro, várias passadas (abas novas aparecem ao abrir outras).
  const clicked = new Set();
  for (let pass = 0; pass < 4; pass++) {
    const tabs = [...document.querySelectorAll('[role="tab"]')].filter((t) => t.offsetParent !== null);
    let any = false;
    for (const tab of tabs) {
      if (skipTabs.test(tab.textContent.trim())) continue;
      const key = tab.id || tab.textContent.trim() + "|" + (tab.closest("[id]")?.id || "");
      if (clicked.has(key)) continue;
      clicked.add(key);
      any = true;
      tab.click();
      await sleep(700);
    }
    if (!any) break;
  }

  // Texto visível que continua em inglês (nó inteiro sem tradução e com palavras em minúsculas).
  const visible = new Set();
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n;
  while ((n = walker.nextNode())) {
    const p = n.parentElement;
    if (!p || p.closest("script,style,code,pre,textarea")) continue;
    const t = n.data.replace(/\s+/g, " ").trim();
    if (t && /[a-z]{2}/.test(t) && api.missing.has(t)) visible.add(t);
  }

  // Pede aos iframes a lista deles.
  const frames = [];
  const onMsg = (ev) => { if (ev.data && ev.data.type === "wangp-ptbr-missing") frames.push(ev.data); };
  window.addEventListener("message", onMsg);
  document.querySelectorAll("iframe").forEach((f) => { try { f.contentWindow.postMessage({ type: "wangp-ptbr-get-missing" }, "*"); } catch (e) {} });
  await sleep(1500);
  window.removeEventListener("message", onMsg);

  return {
    stats: api.stats(),
    tabsOpened: clicked.size,
    visibleUntranslated: [...visible].sort(),
    allMissingSeen: [...api.missing].sort(),
    iframes: frames.map((f) => ({ href: f.href, missing: f.missing.sort() })),
  };
})();
