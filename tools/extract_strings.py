"""Extrai do código-fonte do WanGP todas as strings que podem aparecer na interface.

Uso:
    python tools/extract_strings.py --src <clone do WanGP> [--src <outro clone>] \
        --out i18n/source.en.json [--dict i18n/pt-BR.json --missing i18n/missing.en.json]

Saída (source.en.json):
    {"exact": {texto: [origens]}, "patterns": {modelo com {0}, {1}…: [origens]}}

As chaves usam o mesmo formato que o translator.js compara no navegador: espaços
internos reduzidos a um e sem espaço nas pontas.
"""
import argparse
import ast
import json
import os
import re
import sys
from html.parser import HTMLParser

try:
    from markdown_it import MarkdownIt
except ImportError:  # pragma: no cover
    sys.exit("Instale markdown-it-py: pip install markdown-it-py")

SENTINEL_RE = re.compile(r"⟦(\d+)⟧")  # ⟦n⟧ marca um valor dinâmico
MD = MarkdownIt("commonmark", {"html": True}).enable("table").enable("strikethrough")

TEXT_ATTRS = {"title", "placeholder", "aria-label", "alt", "data-tooltip", "label"}
SKIP_TAGS = {"script", "style", "code", "pre", "svg", "math"}

# Chamadas cujo texto nunca chega à interface.
SKIP_CALL_NAMES = {
    "print", "debug", "info", "warning", "warn", "error", "exception", "critical", "log",
    "write", "startswith", "endswith", "split", "rsplit", "replace", "strip", "lstrip", "rstrip",
    "get", "pop", "setdefault", "join", "open", "compile", "match", "fullmatch", "search", "sub",
    "findall", "getenv", "encode", "decode", "index", "find", "count", "removeprefix", "removesuffix",
    "isinstance", "getattr", "setattr", "hasattr", "endswith", "load", "loads", "dumps", "dump",
    "exists", "isfile", "isdir", "makedirs", "listdir", "glob", "remove", "unlink", "system",
    "run", "Popen", "check_output", "register_buffer", "to", "astype", "lower", "upper",
    "request_global", "request_component", "add_custom_js", "import_module", "environ",
}
# Argumentos nomeados que não são texto visível.
SKIP_KWARGS = {
    "elem_id", "elem_classes", "css", "js", "type", "variant", "size", "key", "api_name",
    "file_types", "format", "fn", "inputs", "outputs", "trigger_mode", "concurrency_id",
    "show_progress", "height", "width", "scale", "min_width", "language", "tab_id", "icon",
    "encoding", "mode", "sep", "end", "file", "flush", "dtype", "device", "filename", "path",
    "url", "root", "theme", "head", "every", "render", "container", "interactive",
}

# Arquivos de texto que a interface mostra inteiros (Guides e guia do Showrunner).
DOCS_SHOWN = [
    "docs/MODELS.md", "docs/LORAS.md", "docs/PROMPTS.md", "docs/PROCESSING.md", "docs/FINETUNES.md",
    "docs/PLUGINS.md", "docs/OVERVIEW.md", "docs/DEEPY.md", "docs/WORKSPACES.md", "docs/SHOWRUNNER.md",
]

IDENT_RE = re.compile(r"^[a-z0-9_.\-/:+*#@%=|]+$")
CODEY_RE = re.compile(r"(\(\)|==|=>|!=|\.py\b|__|\\[a-z]|^\.|^#[\w-]+|;\s*$|^[\w-]+\s*:\s*[^ ]+;|\{\s*$|^[A-Z0-9_]{3,}$|^\w+\.\w+\(|^[\w.]+\[)")
URLISH_RE = re.compile(r"^(https?://|www\.|[\w.-]+/[\w./-]*$|[A-Za-z]:\\|\./|\.\./|~/)")


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def is_natural(text: str) -> bool:
    """Heurística: o texto parece frase/rótulo de interface e não código ou identificador."""
    t = norm(SENTINEL_RE.sub("", text))
    if len(re.findall(r"[A-Za-zÀ-ÿ]", t)) < 2:
        return False
    if IDENT_RE.match(t) and " " not in t:
        return False
    if URLISH_RE.match(t) and " " not in t:
        return False
    if CODEY_RE.search(t):
        return False
    if " " not in t and not re.match(r"^[A-Z][a-zà-ÿ]", t) and not re.match(r"^[A-Z][A-Z0-9]*[a-z]", t):
        # Palavra solta: só aceita se começa com maiúscula seguida de minúscula (Apply, Refresh…).
        if not re.match(r"^[A-Z][a-z]+", t):
            return False
    if t.count("{") or t.count("}"):
        return False
    return True


class TextNodeParser(HTMLParser):
    """Coleta os nós de texto e os atributos visíveis de um fragmento HTML."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.texts: list[str] = []
        self.skip_depth = 0

    def handle_starttag(self, tag, attrs):
        classes = (dict(attrs).get("class") or "").split()
        if tag == "code" and "language-text" in classes:
            # Exemplo em texto simples: o tradutor traduz linha a linha, então extrai cada linha.
            self.text_code_depth = getattr(self, "text_code_depth", 0) + 1
            self.skip_depth = max(0, self.skip_depth - 1)  # desfaz o <pre> que veio antes
            return
        if tag in SKIP_TAGS:
            self.skip_depth += 1
        for name, value in attrs:
            if name in TEXT_ATTRS and value:
                self.texts.append(value)
            if name == "value" and tag == "input" and dict(attrs).get("type") in ("button", "submit"):
                self.texts.append(value or "")

    def handle_startendtag(self, tag, attrs):
        for name, value in attrs:
            if name in TEXT_ATTRS and value:
                self.texts.append(value)

    def handle_endtag(self, tag):
        if tag == "code" and getattr(self, "text_code_depth", 0):
            self.text_code_depth -= 1
            self.skip_depth += 1  # volta a contar o <pre> que ainda vai fechar
            return
        if tag in SKIP_TAGS and self.skip_depth:
            self.skip_depth -= 1

    def handle_data(self, data):
        if getattr(self, "text_code_depth", 0):
            self.texts.extend(data.split("\n"))
        elif not self.skip_depth:
            self.texts.append(data)


HTML_TAG_RE = re.compile(r"</?[a-zA-Z][\w-]*(\s[^<>]*)?/?>")
MD_MARK_RE = re.compile(r"(\*\*|__|^#{1,6} |^\s*[-*] |\[[^\]]+\]\([^)]+\)|`[^`]+`|^\s*\d+\. |^\s*>|\n\s*\n)", re.M)


def split_visible(text: str) -> list[str]:
    """Quebra um texto (HTML, Markdown ou simples) nos pedaços que viram nós de texto na tela."""
    if HTML_TAG_RE.search(text):
        source = text
        if MD_MARK_RE.search(HTML_TAG_RE.sub("", text)):
            source = MD.render(text)
    elif MD_MARK_RE.search(text):
        source = MD.render(text)
    else:
        return [text]
    parser = TextNodeParser()
    try:
        parser.feed(source)
        parser.close()
    except Exception:
        return [HTML_TAG_RE.sub(" ", text)]
    return parser.texts


class Collector:
    def __init__(self):
        self.exact: dict[str, set] = {}
        self.patterns: dict[str, set] = {}

    def add_raw(self, text: str, origin: str, markdown_ok: bool = True):
        pieces = split_visible(text) if markdown_ok else [text]
        for piece in pieces:
            self.add_piece(piece, origin)

    def add_piece(self, piece: str, origin: str):
        t = norm(piece)
        if not t or not is_natural(t):
            return
        if SENTINEL_RE.search(t):
            order = {}

            def renum(m):
                order.setdefault(m.group(1), len(order))
                return "{%d}" % order[m.group(1)]

            tpl = SENTINEL_RE.sub(renum, t)
            literal = re.sub(r"\{\d+\}", "", tpl)
            if len(re.findall(r"[A-Za-zÀ-ÿ]", literal)) < 3:
                return
            self.patterns.setdefault(tpl, set()).add(origin)
        else:
            self.exact.setdefault(t, set()).add(origin)


# ---------------------------------------------------------------- Python

def joined_to_text(node: ast.JoinedStr) -> str:
    out, n = [], 0
    for value in node.values:
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            out.append(value.value)
        else:
            out.append("⟦%d⟧" % n)
            n += 1
    return "".join(out)


FORMAT_FIELD_RE = re.compile(r"\{[^{}]*\}")
PERCENT_RE = re.compile(r"%(\([\w]+\))?[-+ #0]*\d*(\.\d+)?[sdifr]")


def with_sentinels(text: str, style: str) -> str:
    counter = iter(range(1000))
    regex = FORMAT_FIELD_RE if style == "format" else PERCENT_RE
    return regex.sub(lambda m: "⟦%d⟧" % next(counter), text)


def call_name(node: ast.Call) -> str:
    f = node.func
    if isinstance(f, ast.Attribute):
        return f.attr
    if isinstance(f, ast.Name):
        return f.id
    return ""


class PyVisitor(ast.NodeVisitor):
    def __init__(self, collector: Collector, path: str):
        self.c = collector
        self.path = path
        self.skip_ids: set[int] = set()

    def origin(self, node):
        return f"{self.path}:{getattr(node, 'lineno', 0)}"

    def mark_skip(self, node):
        for sub in ast.walk(node):
            self.skip_ids.add(id(sub))

    def visit_Module(self, node):
        self.skip_docstring(node)
        self.generic_visit(node)

    def skip_docstring(self, node):
        body = getattr(node, "body", None)
        if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
            self.mark_skip(body[0])

    def visit_FunctionDef(self, node):
        self.skip_docstring(node)
        self.generic_visit(node)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node):
        self.skip_docstring(node)
        self.generic_visit(node)

    def visit_Call(self, node):
        name = call_name(node)
        f = node.func
        # "texto {x}".format(...) e "texto %s" % (...)
        if isinstance(f, ast.Attribute) and f.attr == "format" and isinstance(f.value, ast.Constant) and isinstance(f.value.value, str):
            self.c.add_raw(with_sentinels(f.value.value, "format"), self.origin(node))
            self.mark_skip(f.value)
        elif name in SKIP_CALL_NAMES:
            # gr.Info / gr.Warning / gr.Error têm nome com maiúscula e não caem aqui.
            for arg in node.args:
                self.mark_skip(arg)
            if isinstance(f, ast.Attribute):
                self.mark_skip(f.value)
        for kw in node.keywords:
            if kw.arg in SKIP_KWARGS:
                self.mark_skip(kw.value)
        self.generic_visit(node)

    def visit_BinOp(self, node):
        if isinstance(node.op, ast.Mod) and isinstance(node.left, ast.Constant) and isinstance(node.left.value, str):
            self.c.add_raw(with_sentinels(node.left.value, "percent"), self.origin(node))
            self.mark_skip(node.left)
        self.generic_visit(node)

    def visit_Compare(self, node):
        self.mark_skip(node)  # comparações usam identificadores, não texto visível
        self.generic_visit(node)

    def visit_Subscript(self, node):
        self.mark_skip(node.slice)
        self.generic_visit(node)

    def visit_Dict(self, node):
        for key in node.keys:
            if key is not None:
                self.mark_skip(key)
        self.generic_visit(node)

    def visit_JoinedStr(self, node):
        if id(node) not in self.skip_ids:
            self.c.add_raw(joined_to_text(node), self.origin(node))
        self.mark_skip(node)
        # Não desce nos valores formatados: são expressões, não texto.

    def visit_Constant(self, node):
        if isinstance(node.value, str) and id(node) not in self.skip_ids:
            self.c.add_raw(node.value, self.origin(node))


def scan_python(collector: Collector, path: str, rel: str):
    try:
        with open(path, encoding="utf-8-sig") as fh:  # -sig: aceita arquivos com BOM
            tree = ast.parse(fh.read(), filename=rel)
    except (SyntaxError, UnicodeDecodeError):
        return
    PyVisitor(collector, rel).visit(tree)


# ---------------------------------------------------------------- JavaScript / HTML

def js_strings(source: str):
    """Tokenizador simples: devolve (texto, linha) de cada string literal, com ${…} virando sentinela."""
    i, n, line = 0, len(source), 1
    while i < n:
        ch = source[i]
        if ch == "\n":
            line += 1
            i += 1
        elif source.startswith("//", i):
            j = source.find("\n", i)
            i = n if j < 0 else j
        elif source.startswith("/*", i):
            j = source.find("*/", i + 2)
            line += source.count("\n", i, n if j < 0 else j)
            i = n if j < 0 else j + 2
        elif ch in "'\"`":
            quote, j, buf, depth, start_line, k = ch, i + 1, [], 0, line, 0
            while j < n:
                c = source[j]
                if c == "\\" and j + 1 < n:
                    nxt = source[j + 1]
                    buf.append({"n": "\n", "t": "\t"}.get(nxt, nxt))
                    j += 2
                    continue
                if c == "\n":
                    line += 1
                    if quote != "`":
                        break
                if quote == "`" and source.startswith("${", j):
                    depth, j = 1, j + 2
                    while j < n and depth:
                        if source[j] == "{":
                            depth += 1
                        elif source[j] == "}":
                            depth -= 1
                        j += 1
                    buf.append("⟦%d⟧" % k)
                    k += 1
                    continue
                if c == quote:
                    break
                buf.append(c)
                j += 1
            yield "".join(buf), start_line
            i = j + 1
        else:
            i += 1


def scan_js(collector: Collector, path: str, rel: str):
    with open(path, encoding="utf-8", errors="ignore") as fh:
        source = fh.read()
    for text, line in js_strings(source):
        collector.add_raw(text, f"{rel}:{line}")


def scan_html(collector: Collector, path: str, rel: str):
    with open(path, encoding="utf-8", errors="ignore") as fh:
        source = fh.read()
    parser = TextNodeParser()
    parser.feed(re.sub(r"<script\b[\s\S]*?</script>", "", source))
    for text in parser.texts:
        collector.add_piece(text, rel)
    for script in re.findall(r"<script\b[^>]*>([\s\S]*?)</script>", source):
        for text, line in js_strings(script):
            collector.add_raw(text, f"{rel}:{line}")


# ---------------------------------------------------------------- JSON e docs

def scan_model_defaults(collector: Collector, path: str, rel: str):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return
    model = data.get("model", {}) if isinstance(data, dict) else {}
    if isinstance(model.get("description"), str):
        collector.add_raw(model["description"], rel)


def scan_plugin_meta(collector: Collector, path: str, rel: str):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return
    entries = data if isinstance(data, list) else data.get("plugins", [data]) if isinstance(data, dict) else []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        for key in ("description", "tagline"):
            if isinstance(entry.get(key), str):
                collector.add_raw(entry[key], rel)
        card = entry.get("info_card")
        if isinstance(card, dict):
            for key in ("tagline", "description", "details", "image_alt"):
                if isinstance(card.get(key), str):
                    collector.add_raw(card[key], rel)
                    for part in card[key].split("·"):
                        collector.add_piece(part, rel)


def scan_doc(collector: Collector, path: str, rel: str):
    with open(path, encoding="utf-8") as fh:
        collector.add_raw(MD.render(fh.read()) + "<!-- -->", rel)


# ---------------------------------------------------------------- varredura

# Textos escritos para o LLM do Deepy (prompts, descrições de ferramentas), que não aparecem na tela.
LLM_ONLY = (
    "shared/mcp/", "shared/gradio/vendor/", "plugins/showrunner/toolbox.py", "plugins/showrunner/director.py",
    "plugins/showrunner/templates.py", "plugins/showrunner/skills/", "shared/deepy/skills/",
)
DEEPY_UI = (
    "shared/deepy/gradio_ui.py", "shared/deepy/hybrid_ui.py", "shared/deepy/ui_settings.py", "shared/deepy/onboarding.py",
    "shared/deepy/workspace_viewer.py", "shared/deepy/errors.py", "shared/deepy/chat.py", "shared/deepy/controller.py",
    "shared/deepy/loading_progress.py", "shared/deepy/settings/", "shared/deepy/hybrid.py", "shared/deepy/voice.py",
)


def wants_python(rel: str, source_head: str) -> bool:
    if rel.startswith(("docs/", "tests/", "plugins/wangp-", "plugins/wan2gp-") + LLM_ONLY) or rel.endswith("deepy_toolbox.py"):
        return False
    if rel.startswith("shared/deepy/"):
        return rel.startswith(DEEPY_UI)
    if rel == "wgp.py" or rel.startswith(("plugins/", "shared/gradio/")):
        return True
    if rel.endswith("_handler.py"):
        return True
    return "gradio" in source_head


UI_JS_DIRS = ("shared/gradio/", "shared/deepy/web/", "plugins/")


def scan_repo(collector: Collector, root: str):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in {".git", "node_modules", "__pycache__", "ckpts", "outputs", "venv", ".venv"}]
        for name in filenames:
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            if rel.startswith(("plugins/wangp-", "plugins/wan2gp-")):
                continue
            if name.endswith(".py"):
                with open(path, encoding="utf-8", errors="ignore") as fh:
                    head = fh.read()
                if wants_python(rel, head):
                    scan_python(collector, path, rel)
            elif name.endswith((".js", ".mjs")) and not name.endswith(".min.js") and rel.startswith(UI_JS_DIRS) and not rel.startswith(LLM_ONLY):
                scan_js(collector, path, rel)
            elif name.endswith(".html") and rel.startswith(UI_JS_DIRS) and not rel.startswith(LLM_ONLY):
                scan_html(collector, path, rel)
            elif rel.startswith("defaults/") and name.endswith(".json"):
                scan_model_defaults(collector, path, rel)
            elif name in ("plugin_info.json",) or rel in ("plugins.json",):
                scan_plugin_meta(collector, path, rel)
    for doc in DOCS_SHOWN:
        path = os.path.join(root, doc)
        if os.path.exists(path):
            scan_doc(collector, path, doc)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", action="append", required=True, help="clone do WanGP (pode repetir)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--dict", help="dicionário pt-BR.json para listar o que falta")
    ap.add_argument("--missing", help="arquivo de saída com as strings sem tradução")
    args = ap.parse_args()

    collector = Collector()
    for root in args.src:
        scan_repo(collector, root)

    result = {
        "exact": {k: sorted(v)[:3] for k, v in sorted(collector.exact.items())},
        "patterns": {k: sorted(v)[:3] for k, v in sorted(collector.patterns.items())},
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=1)
    print(f"exact: {len(result['exact'])}  patterns: {len(result['patterns'])}")

    if args.dict:
        with open(args.dict, encoding="utf-8") as fh:
            current = json.load(fh)
        missing = {
            "exact": {k: v for k, v in result["exact"].items() if k not in current.get("exact", {}) and k not in current.get("keep", [])},
            "patterns": {k: v for k, v in result["patterns"].items() if k not in current.get("patterns", {}) and k not in current.get("keep", [])},
        }
        if args.missing:
            with open(args.missing, "w", encoding="utf-8") as fh:
                json.dump(missing, fh, ensure_ascii=False, indent=1)
        print(f"faltando — exact: {len(missing['exact'])}  patterns: {len(missing['patterns'])}")


if __name__ == "__main__":
    main()
