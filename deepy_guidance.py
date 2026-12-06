"""Instrução de idioma para o Deepy Prime: falar com o usuário em português do Brasil.

Fica num bloco marcado no campo "Guidance" do Deepy Prime (deepy_prime_custom_system_prompt), somado ao texto que
já estiver lá; o resto do campo não é alterado. Reaplicada a cada abertura do WanGP, então volta sozinha ao instalar
este plugin em outro servidor.
"""
import re

START, END = "[wangp-ptbr]", "[/wangp-ptbr]"
TEXT = ("Language: the user speaks Brazilian Portuguese. Write every message, answer, question, production log entry, "
        "shot intent, verdict note and summary for the user in Brazilian Portuguese. Keep in English only what models "
        "and tools read: generation prompts, model knowledge searches and other tool arguments that are prompts or queries.")
BLOCK = f"{START}\n{TEXT}\n{END}"
_OLD = re.compile(r"\s*" + re.escape(START) + r".*?" + re.escape(END) + r"\s*", re.S)


def with_block(current: str) -> str:
    base = _OLD.sub("\n\n", current or "").strip()
    return (base + "\n\n" if base else "") + BLOCK


def apply(server_config: dict, filename: str) -> str:
    from shared.deepy.config import DEEPY_PRIME_CUSTOM_SYSTEM_PROMPT_KEY as KEY, normalize_deepy_prime_guidance, set_deepy_runtime_config
    from shared.utils.config_store import update_config

    current = normalize_deepy_prime_guidance(server_config.get(KEY))
    wanted = with_block(current)
    if wanted == current:
        return "instrução de português do Deepy já aplicada"
    update_config(server_config, filename, {KEY: wanted})
    set_deepy_runtime_config(server_config, filename)
    return "instrução de português do Deepy aplicada"
