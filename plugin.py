"""WanGP pt-BR: injeta no navegador o tradutor e o dicionário pt-BR (ver translator.js)."""
import json
import os

from shared.utils.plugins import WAN2GPPlugin

PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
DICT_PATH = os.path.join(PLUGIN_DIR, "i18n", "pt-BR.json")
JS_PATH = os.path.join(PLUGIN_DIR, "translator.js")
DICT_PLACEHOLDER = "__WANGP_PTBR_DICT__"


def load_dictionary() -> dict:
    with open(DICT_PATH, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    # Entradas que ficam iguais ao inglês (nomes próprios, identificadores) não precisam ir ao navegador.
    return {
        section: {en: pt for en, pt in data.get(section, {}).items() if isinstance(pt, str) and pt and pt != en}
        for section in ("exact", "patterns")
    }


def build_script() -> str:
    with open(JS_PATH, "r", encoding="utf-8") as fh:
        script = fh.read()
    payload = json.dumps(load_dictionary(), ensure_ascii=False, separators=(",", ":"))
    payload = payload.replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    return script.replace(DICT_PLACEHOLDER, payload, 1)


class PtBrTranslatorPlugin(WAN2GPPlugin):
    def __init__(self):
        super().__init__()
        self.name = "WanGP pt-BR"
        self.description = "Tradução da interface para português do Brasil."

    def setup_ui(self):
        try:
            self.add_custom_js(build_script())
        except Exception as exc:  # um erro aqui não pode impedir o WanGP de abrir
            print(f"[wangp-ptbr] tradução desativada: {exc}")
