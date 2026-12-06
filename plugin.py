"""WanGP pt-BR: injeta no navegador o tradutor e o dicionário pt-BR (ver translator.js) e pede ao Deepy que fale português (deepy_guidance.py)."""
import json
import os

from shared.utils.plugins import WAN2GPPlugin

PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
DICT_PATH = os.path.join(PLUGIN_DIR, "i18n", "pt-BR.json")
JS_PATH = os.path.join(PLUGIN_DIR, "translator.js")
DICT_PLACEHOLDER = "var DICT = __WANGP_PTBR_DICT__;"


def load_dictionary() -> dict:
    with open(DICT_PATH, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    # Entradas iguais ao inglês (nomes próprios, identificadores) também vão: assim o navegador sabe
    # que não faltam e não as lista na cobertura.
    return {
        section: {en: pt for en, pt in data.get(section, {}).items() if isinstance(pt, str) and pt}
        for section in ("exact", "patterns")
    }


def build_script() -> str:
    with open(JS_PATH, "r", encoding="utf-8") as fh:
        script = fh.read()
    payload = json.dumps(load_dictionary(), ensure_ascii=False, separators=(",", ":"))
    payload = payload.replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    if DICT_PLACEHOLDER not in script:
        raise ValueError("marcador do dicionário não encontrado no translator.js")
    return script.replace(DICT_PLACEHOLDER, "var DICT = " + payload + ";", 1)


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
        self.request_global("server_config")
        self.request_global("server_config_filename")

    def post_ui_setup(self, components):
        # O Deepy fala com o usuário em português (bloco próprio no campo "Guidance" do Deepy Prime).
        try:
            from .deepy_guidance import apply
            print(f"[wangp-ptbr] {apply(self.server_config, self.server_config_filename)}")
        except Exception as exc:
            print(f"[wangp-ptbr] instrução de português do Deepy não aplicada: {exc}")
        return {}
