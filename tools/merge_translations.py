"""Junta arquivos de tradução {"exact": {...}, "patterns": {...}} no dicionário i18n/pt-BR.json.

Uso: python tools/merge_translations.py [--only-new] out_01.json out_02.json …
Valida que cada pattern traduzido tem os mesmos {n} do original; entradas novas sobrescrevem as antigas,
exceto com --only-new (só acrescenta chaves que ainda não existem).
"""
import json
import os
import re
import sys

DICT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "i18n", "pt-BR.json")


def placeholders(text: str) -> list[str]:
    return sorted(re.findall(r"\{\d+\}", text.replace("#}", "}")))  # {0#} (só número) vale como {0}


def main(paths: list[str], only_new: bool = False) -> None:
    with open(DICT_PATH, encoding="utf-8") as fh:
        current = json.load(fh)
    bad = 0
    for path in paths:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        for section in ("exact", "patterns"):
            for en, pt in data.get(section, {}).items():
                if not isinstance(pt, str) or not pt.strip():
                    bad += 1
                    continue
                if section == "patterns" and placeholders(en) != placeholders(pt):
                    print(f"[marcadores diferentes] {path}: {en!r} -> {pt!r}")
                    bad += 1
                    continue
                if only_new and en in current.get(section, {}):
                    continue
                current.setdefault(section, {})[en] = pt
    for section in ("exact", "patterns"):
        current[section] = dict(sorted(current.get(section, {}).items()))
    with open(DICT_PATH, "w", encoding="utf-8") as fh:
        json.dump(current, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    same = sum(1 for s in ("exact", "patterns") for k, v in current[s].items() if k == v)
    print(f"exact: {len(current['exact'])}  patterns: {len(current['patterns'])}  iguais ao inglês: {same}  rejeitadas: {bad}")


if __name__ == "__main__":
    args = sys.argv[1:]
    main([a for a in args if a != "--only-new"], only_new="--only-new" in args)
