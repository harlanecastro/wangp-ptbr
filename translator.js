/* WanGP pt-BR — traduz a interface no navegador sem alterar arquivos do WanGP.
   O plugin.py troca o marcador do dicionário (var DICT) pelo JSON e cola este trecho dentro
   da função js= do gr.Blocks (roda uma vez, depois que a tela monta). */
;(function () {
  try {
    var DICT = __WANGP_PTBR_DICT__;

    function installTranslator(win, DICT) {
      var doc = win.document;
      if (win.__wangpPtbr) return win.__wangpPtbr;

      var TEXT_ATTRS = ["placeholder", "title", "aria-label", "alt", "data-tooltip"];
      var SKIP_SELECTOR = "script,style,code,pre,textarea,svg text,[contenteditable=''],[contenteditable='true'],.wangp-ptbr-skip";
      var DATA_IFRAME_PREFIX = "data:text/html;base64,";
      var LETTERS = /[A-Za-z]{2}/;
      var MISSING_LIMIT = 20000;

      var exact = new Map();
      var translated = new Set(); // textos que já são tradução: nunca contam como faltando
      Object.keys(DICT.exact || {}).forEach(function (k) { exact.set(k, DICT.exact[k]); translated.add(DICT.exact[k]); });
      // Só registra como faltando o que parece texto de interface (não URL, caminho ou identificador).
      var NOT_UI = /^(https?:\/\/|www\.)|^[\w.\-]+\/[\w.\-\/]*$|^[\w\-]+\.[a-z0-9]{2,4}$|^[a-z0-9]*[_0-9][a-z0-9_]*$/;

      // Padrões com {0}, {1}…: viram regex ancorada; os mais específicos (mais texto fixo) primeiro.
      // {0#} no inglês só aceita um número (ex.: "{0#} shots"), para não pegar "Insert a shot".
      var patterns = Object.keys(DICT.patterns || {}).map(function (en) {
        var parts = en.split(/\{(\d+)(#?)\}/);
        var source = "^", literal = "", longest = "";
        var order = [];
        for (var i = 0; i < parts.length; i += 3) {
          var chunk = parts[i];
          literal += chunk;
          if (chunk.trim().length > longest.length) longest = chunk.trim();
          source += chunk.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/\s+/g, "\\s+");
          if (i + 1 < parts.length) {
            order.push(parts[i + 1]);
            source += parts[i + 2] ? "(\\d[\\d.,]*)" : "([\\s\\S]+?)";
          }
        }
        return { re: new RegExp(source + "$"), pt: DICT.patterns[en], order: order, weight: literal.length, needle: longest };
      }).sort(function (a, b) { return b.weight - a.weight; });

      var PROSE = /(?:\b[a-z]{2,}\b[\s\S]*?){4}/;
      var cache = new Map();
      var missing = new Set();

      function norm(s) { return s.replace(/\s+/g, " ").trim(); }

      function translateKey(key, depth) {
        depth = depth || 0;
        if (cache.has(key)) return cache.get(key);
        var out = exact.has(key) ? exact.get(key) : null;
        if (out === null) {
          for (var i = 0; i < patterns.length; i++) {
            var p = patterns[i];
            if (p.needle && key.indexOf(p.needle) < 0) continue;
            var m = p.re.exec(key);
            if (!m) continue;
            var values = {}, prose = false;
            p.order.forEach(function (n, idx) {
              var v = m[idx + 1];
              // O valor capturado pode ser outra frase do dicionário (ex.: rótulo montado com outro texto).
              var tv = depth < 2 ? translateKey(norm(v), depth + 1) : null;
              // Valor dinâmico é nome ou número; uma frase em inglês inteira capturada indica padrão genérico
              // demais (ex.: "Original {0}") pegando um texto que não é dele.
              if (tv === null && PROSE.test(v)) prose = true;
              values[n] = tv !== null ? tv : v;
            });
            if (prose) continue;
            out = p.pt.replace(/\{(\d+)\}/g, function (_, n) { return n in values ? values[n] : "{" + n + "}"; });
            break;
          }
        }
        if (out === null && !depth && !translated.has(key) && /[a-z]{2}/.test(key) && !NOT_UI.test(key) && missing.size < MISSING_LIMIT) missing.add(key);
        if (out !== null || !depth) cache.set(key, out);
        return out;
      }

      // Traduz preservando os espaços das pontas do texto original.
      function translate(text) {
        if (!text || !LETTERS.test(text)) return null;
        var key = norm(text);
        if (!key) return null;
        var out = translateKey(key);
        if (out === null || out === key) return null;
        var lead = text.match(/^\s*/)[0], trail = text.match(/\s*$/)[0];
        return lead + out + trail;
      }

      // Blocos de código ficam em inglês, exceto os de texto simples (exemplos de pedido, class="language-text").
      function skipped(el) {
        if (!el || !el.closest) return true;
        // <option> sem value usa o próprio texto como valor: traduzir mudaria o que o app recebe.
        if (el.tagName === "OPTION" && !el.hasAttribute("value")) return true;
        var hit = el.closest(SKIP_SELECTOR);
        if (!hit) return false;
        if ((hit.tagName === "CODE" || hit.tagName === "PRE") && el.closest("code.language-text")) {
          return !!el.closest("script,style,textarea,[contenteditable=''],[contenteditable='true'],.wangp-ptbr-skip");
        }
        return true;
      }

      // ---------------------------------------------------------- nós de texto
      var textDone = new WeakMap();

      // Exemplos em bloco de texto (várias linhas): cada linha é traduzida sozinha, mantendo as quebras.
      function translateLines(text) {
        var changed = false;
        var out = text.split("\n").map(function (line) {
          var t = translate(line);
          if (t !== null) { changed = true; return t; }
          return line;
        }).join("\n");
        return changed ? out : null;
      }

      // Proteção contra laço: se outro script desfaz a mesma tradução muitas vezes em poucos segundos
      // (briga de scripts), o original fica. Re-render normal e esporádico continua sendo traduzido.
      var reverts = new WeakMap();
      var textFrom = new WeakMap();
      var LOOP_REVERTS = 20, LOOP_WINDOW_MS = 2000;

      function gaveUp(target, key) {
        var r = reverts.get(target);
        if (!r) { r = {}; reverts.set(target, r); }
        var now = Date.now(), e = r[key];
        if (e === true) return true;
        if (!e || now - e.start > LOOP_WINDOW_MS) e = r[key] = { start: now, n: 0 };
        if (++e.n > LOOP_REVERTS) { r[key] = true; return true; }
        return false;
      }

      // Textos que o próprio WanGP ainda procura em inglês (ex.: o Magic Mask testa editor.innerText):
      // mostram a tradução e guardam o original num <span> visualmente oculto, lido só pelo innerText.
      var KEEP_ORIGINAL = { "Upload an image": 1, "select the draw tool to start": 1 };

      function keepOriginal(node, original) {
        var parent = node.parentElement;
        if (!parent || parent.querySelector(":scope > .wangp-ptbr-orig")) return;
        var span = doc.createElement("span");
        span.className = "wangp-ptbr-orig wangp-ptbr-skip";
        span.setAttribute("aria-hidden", "true");
        span.style.cssText = "position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap;";
        span.textContent = original;
        parent.appendChild(span);
      }

      function doText(node) {
        var cur = node.data;
        var last = textDone.get(node);
        if (last === cur) return;
        if (skipped(node.parentElement)) { textDone.set(node, cur); return; }
        var multiline = cur.indexOf("\n") >= 0 && node.parentElement.closest("code.language-text");
        var t = multiline ? translateLines(cur) : translate(cur);
        // Reversão = o mesmo texto em inglês voltou depois de traduzido (não é uma atualização nova).
        if (t !== null && textFrom.get(node) === cur && gaveUp(node, "text")) t = null;
        if (t !== null) {
          node.data = t;
          textDone.set(node, t);
          textFrom.set(node, cur);
          if (KEEP_ORIGINAL[norm(cur)]) keepOriginal(node, cur);
        } else textDone.set(node, cur);
      }

      // ---------------------------------------------------------- frases quebradas em <span> por palavra
      // Ex.: <span>Model</span> <span>X</span> <span>is</span> <span>Loaded</span>: traduz a frase inteira
      // e põe o resultado no primeiro <span>, esvaziando os demais.
      var spansDone = new WeakMap();

      function wordSpans(el) {
        var kids = el.childNodes, spans = [];
        if (el.children.length < 2) return null;
        for (var i = 0; i < kids.length; i++) {
          var k = kids[i];
          if (k.nodeType === 3) { if (k.data.trim()) return null; continue; }
          if (k.nodeType !== 1 || k.tagName !== "SPAN" || k.children.length || k.attributes.length) return null;
          spans.push(k);
        }
        return spans.length >= 2 ? spans : null;
      }

      function doWordSpans(el) {
        var spans = wordSpans(el);
        if (!spans) return;
        var joined = norm(spans.map(function (sp) { return sp.textContent; }).join(" "));
        if (!joined || spansDone.get(el) === joined) return;
        var out = translate(joined);
        if (out === null) { spansDone.set(el, joined); return; }
        missing.delete(joined);
        spans.forEach(function (sp, i) { sp.textContent = i === 0 ? out : ""; textDone.set(sp.firstChild || sp, sp.textContent); });
        spansDone.set(el, norm(out));
      }

      // ---------------------------------------------------------- atributos
      var attrDone = new WeakMap();

      function doAttr(el, name) {
        var cur = el.getAttribute(name);
        if (cur === null) return;
        var seen = attrDone.get(el);
        if (!seen) { seen = {}; attrDone.set(el, seen); }
        if (seen[name] === cur) return;
        var t = translate(cur);
        if (t !== null && seen["from:" + name] === cur && gaveUp(el, name)) t = null;
        if (t !== null) { seen[name] = t; seen["from:" + name] = cur; el.setAttribute(name, t); }
        else seen[name] = cur;
      }

      // ---------------------------------------------------------- valores de campos
      // Só campos que mostram texto da interface: dropdowns (valor exibido da opção),
      // botões <input> e campos somente leitura/desabilitados. Prompts editáveis nunca.
      var valueHooked = new WeakSet();

      function showsUiText(el) {
        if (el.tagName === "INPUT") {
          var type = (el.getAttribute("type") || "text").toLowerCase();
          if (type === "button" || type === "submit" || type === "reset") return true;
          if (el.getAttribute("role") === "listbox" || el.closest(".wrap-inner")) return true;
          if (type !== "text") return false;
        }
        return el.disabled || el.readOnly;
      }

      function hookValue(el) {
        if (valueHooked.has(el)) return;
        if (el.tagName === "INPUT") {
          var type = (el.getAttribute("type") || "text").toLowerCase();
          if (["text", "button", "submit", "reset", "search", ""].indexOf(type) < 0) return;
        }
        var proto = el.tagName === "INPUT" ? win.HTMLInputElement.prototype : win.HTMLTextAreaElement.prototype;
        var desc = Object.getOwnPropertyDescriptor(proto, "value");
        if (!desc || !desc.set) return;
        valueHooked.add(el);
        try {
          Object.defineProperty(el, "value", {
            configurable: true,
            enumerable: true,
            get: function () { return desc.get.call(this); },
            set: function (v) {
              var t = (v != null && showsUiText(this)) ? translate(String(v)) : null;
              desc.set.call(this, t !== null ? t : v);
            }
          });
        } catch (e) { return; }
        if (showsUiText(el)) {
          var cur = desc.get.call(el);
          var t = translate(cur);
          if (t !== null) desc.set.call(el, t);
        }
      }

      // ---------------------------------------------------------- iframes
      var iframeDone = new WeakSet();

      // O dicionário não vai no HTML do iframe (o Chrome limita data: URL a 2 MB): o iframe pede à página pai.
      function selfSource() {
        return "(function(){var install=" + installTranslator.toString() + ";" +
          "window.addEventListener('message',function h(e){if(e.data&&e.data.type==='wangp-ptbr-dict'){" +
          "window.removeEventListener('message',h);install(window,e.data.dict);}});" +
          "parent.postMessage({type:'wangp-ptbr-need-dict'},'*');})();";
      }

      function decodeBase64Utf8(b64) {
        var bin = win.atob(b64);
        var bytes = new Uint8Array(bin.length);
        for (var i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
        return new win.TextDecoder("utf-8").decode(bytes);
      }

      function encodeBase64Utf8(text) {
        var bytes = new win.TextEncoder().encode(text);
        var bin = "";
        for (var i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
        return win.btoa(bin);
      }

      function doIframe(frame) {
        var src = frame.getAttribute("src") || "";
        // Motion Designer: HTML embutido num data: URL (origem opaca) — injeta o tradutor no próprio HTML.
        if (src.indexOf(DATA_IFRAME_PREFIX) === 0) {
          if (frame.getAttribute("data-wangp-ptbr") === src.length + "") return;
          try {
            var html = decodeBase64Utf8(src.slice(DATA_IFRAME_PREFIX.length));
            if (html.indexOf("__wangpPtbrInjected") < 0) {
              var script = "<script>/*__wangpPtbrInjected*/" + selfSource() + "<\/script>";
              html = /<head[^>]*>/i.test(html) ? html.replace(/<head[^>]*>/i, function (m) { return m + script; }) : script + html;
              var next = DATA_IFRAME_PREFIX + encodeBase64Utf8(html);
              frame.setAttribute("data-wangp-ptbr", next.length + "");
              frame.setAttribute("src", next);
            }
          } catch (e) { console.warn("[wangp-ptbr] iframe data:", e); }
          return;
        }
        // Showrunner e outros iframes da mesma origem: instala no documento do iframe quando carregar.
        if (!iframeDone.has(frame)) {
          iframeDone.add(frame);
          frame.addEventListener("load", function () { attachSameOrigin(frame); });
        }
        attachSameOrigin(frame);
      }

      function attachSameOrigin(frame) {
        try {
          var w = frame.contentWindow;
          if (!w || !w.document || w.location.href === "about:blank") return;
          if (w.__wangpPtbr) return;
          installTranslator(w, DICT);
        } catch (e) { /* origem diferente: ignora */ }
      }

      // ---------------------------------------------------------- varredura
      function doElement(el) {
        for (var i = 0; i < TEXT_ATTRS.length; i++) if (el.hasAttribute(TEXT_ATTRS[i])) doAttr(el, TEXT_ATTRS[i]);
        var tag = el.tagName;
        if (tag === "INPUT" || tag === "TEXTAREA") hookValue(el);
        else if (el.children.length >= 2 && el.firstElementChild.tagName === "SPAN") doWordSpans(el);
        else if (tag === "IFRAME") doIframe(el);
      }

      function scan(root) {
        if (!root) return;
        if (root.nodeType === 3) { doText(root); return; }
        if (root.nodeType !== 1 && root.nodeType !== 9 && root.nodeType !== 11) return;
        if (root.nodeType === 1) {
          if (root.matches && root.matches("script,style")) return;
          doElement(root);
        }
        var walker = doc.createTreeWalker(root, 5 /* ELEMENT | TEXT */, null);
        var node;
        while ((node = walker.nextNode())) {
          if (node.nodeType === 3) doText(node);
          else if (node.tagName !== "SCRIPT" && node.tagName !== "STYLE") doElement(node);
        }
      }

      var observer = new win.MutationObserver(function (records) {
        for (var i = 0; i < records.length; i++) {
          var r = records[i];
          if (r.type === "childList") {
            for (var j = 0; j < r.addedNodes.length; j++) scan(r.addedNodes[j]);
            if (r.target.nodeType === 1 && r.target.firstElementChild && r.target.firstElementChild.tagName === "SPAN") doWordSpans(r.target);
          } else if (r.type === "characterData") {
            var parent = r.target.parentElement;
            if (parent && parent.tagName === "SPAN" && parent.parentElement && wordSpans(parent.parentElement)) doWordSpans(parent.parentElement);
            else doText(r.target);
          } else if (r.type === "attributes") {
            var el = r.target;
            if (r.attributeName === "src" && el.tagName === "IFRAME") doIframe(el);
            else if (r.attributeName === "disabled" || r.attributeName === "readonly") {
              if (el.tagName === "INPUT" || el.tagName === "TEXTAREA") hookValue(el);
            } else doAttr(el, r.attributeName);
          }
        }
      });

      function start() {
        doc.documentElement.setAttribute("lang", "pt-BR");
        scan(doc.body || doc.documentElement);
        observer.observe(doc.documentElement, {
          subtree: true, childList: true, characterData: true, attributes: true,
          attributeFilter: TEXT_ATTRS.concat(["src", "disabled", "readonly"])
        });
      }

      // Entrega o dicionário aos iframes data: que pedirem (Motion Designer).
      win.addEventListener("message", function (ev) {
        if (!ev.data || ev.data.type !== "wangp-ptbr-need-dict" || !ev.source) return;
        try { ev.source.postMessage({ type: "wangp-ptbr-dict", dict: DICT }, "*"); } catch (e) { }
      });

      // Iframes respondem ao pai com a lista do que ficou sem tradução (usado pelo coverage_check.js).
      win.addEventListener("message", function (ev) {
        if (!ev.data || ev.data.type !== "wangp-ptbr-get-missing") return;
        try { ev.source.postMessage({ type: "wangp-ptbr-missing", href: String(win.location.href).slice(0, 60), missing: Array.from(missing) }, "*"); } catch (e) { }
      });

      var api = {
        translate: translate,
        missing: missing,
        rescan: function () { scan(doc.body || doc.documentElement); },
        stats: function () { return { exact: exact.size, patterns: patterns.length, cached: cache.size, missing: missing.size }; }
      };
      win.__wangpPtbr = api;
      win.__wangpPtbrMissing = missing;

      if (doc.readyState === "loading") {
        // Dentro do iframe do Motion Designer o script roda antes do <body>: observa já e varre no DOMContentLoaded.
        observer.observe(doc.documentElement, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: TEXT_ATTRS.concat(["src", "disabled", "readonly"]) });
        doc.addEventListener("DOMContentLoaded", start);
      } else start();
      return api;
    }

    installTranslator(window, DICT);
  } catch (e) {
    console.error("[wangp-ptbr] falha ao iniciar a tradução:", e);
  }
})();
