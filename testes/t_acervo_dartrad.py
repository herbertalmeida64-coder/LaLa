"""A biblioteca "DartRAD Studio" responde sobre o que é novo na 1.0, em português e em inglês?

Uso: python t_acervo_dartrad.py <gui> <raiz da biblioteca> --perfil <OPENJARVIS_HOME> [--indexar] [--modo M]

- <raiz da biblioteca>: a pasta montada pelo tool/montar_biblioteca.dart do DartRAD (ajuda/, ajuda/en/,
  ajuda/referencia/, runtime/).
- --perfil é obrigatório e tem de ser um perfil à parte: o teste recusa o ~/.openjarvis e o OPENJARVIS_HOME
  que já estiver definido, para nunca mexer no perfil de quem o corre.
- Sem --indexar só lê o índice que já está no perfil. Com --indexar escreve o projetos.json e o índice
  nesse perfil (só o que mudou) antes de perguntar.
- --modo: auto (palavras + significado, o padrão da janela), palavras ou significado.
Cada pergunta passa se um dos arquivos esperados vier entre os 3 primeiros da busca.
Saída: 0 todas certas, 1 alguma errada, 2 uso errado ou índice em falta.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from types import ModuleType

BIBLIOTECA = "DartRAD Studio"
TOPO = 3

# Componentes e recursos novos da 1.0 (Docs/ajuda/novidades.md). "esperado": arquivos relativos à raiz.
PERGUNTAS = [
    {"pergunta": "Como ponho um olho para mostrar e esconder a palavra-passe numa caixa de texto?",
     "esperado": ["ajuda/referencia/TEdit.md", "ajuda/novidades.md"]},
    {"pergunta": "Como faço uma linha de lista com título, subtítulo e um interruptor?",
     "esperado": ["ajuda/referencia/TListTile.md", "ajuda/novidades.md"]},
    {"pergunta": "Como deixo o utilizador escolher uma cor numa caixa de diálogo?",
     "esperado": ["ajuda/referencia/TColorDialog.md", "ajuda/novidades.md"]},
    {"pergunta": "How do I add an eye icon that shows and hides the password in a text field?",
     "esperado": ["ajuda/en/referencia/TEdit.md", "ajuda/en/novidades.md"]},
    {"pergunta": "How do I make a list row with a title, a subtitle and a switch?",
     "esperado": ["ajuda/en/referencia/TListTile.md", "ajuda/en/novidades.md"]},
    {"pergunta": "How do I test my app with a script that clicks components by name and takes screenshots?",
     "esperado": ["ajuda/en/12-executar-e-compilar.md", "ajuda/en/novidades.md"]},
]


def perfil_recusado(perfil_txt: str, indexar: bool) -> str:
    """Motivo para recusar o perfil, ou "" se ele serve."""
    if not perfil_txt.strip():
        return "O --perfil não pode ficar vazio."
    perfil = Path(perfil_txt).resolve()
    proibidos = {(Path.home() / ".openjarvis").resolve()}
    if os.environ.get("OPENJARVIS_HOME"):
        proibidos.add(Path(os.environ["OPENJARVIS_HOME"]).resolve())
    if perfil in proibidos:
        return "Recusado: use um perfil à parte, não o perfil em uso."
    lista = perfil / "projetos.json"
    if indexar and lista.exists():
        nomes = {p.get("nome") for p in json.loads(lista.read_text(encoding="utf-8")).get("projetos", [])}
        if nomes - {BIBLIOTECA}:
            return f"Recusado: {lista} tem outros projetos; não o vou substituir."
    return ""


def preparar_perfil(perfil: Path, raiz: Path) -> dict:
    perfil.mkdir(parents=True, exist_ok=True)
    projeto = {"nome": BIBLIOTECA, "caminho": str(raiz)}
    dados = {"projetos": [projeto], "raizes": [str(raiz.parent)], "ativo": ""}
    (perfil / "projetos.json").write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    return projeto


def arquivos_no_topo(rag: ModuleType, projeto: dict, pergunta: str, modo: str) -> list[str]:
    vistos: list[str] = []
    for trecho in rag.buscar(projeto, pergunta, quantos=10, modo=modo):
        if trecho["rel"] not in vistos:
            vistos.append(trecho["rel"])
    return vistos[:TOPO]


def perguntar(rag: ModuleType, projeto: dict, modo: str) -> int:
    falhas = 0
    for q in PERGUNTAS:
        topo = arquivos_no_topo(rag, projeto, q["pergunta"], modo)
        certo = any(f in q["esperado"] for f in topo)
        falhas += not certo
        print(("OK   " if certo else "FALHA"), q["pergunta"], "" if certo else f"  [{topo}]", flush=True)
    print(f"{len(PERGUNTAS) - falhas}/{len(PERGUNTAS)} certas (modo {modo})")
    return falhas


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("gui")
    ap.add_argument("raiz")
    ap.add_argument("--perfil", required=True)
    ap.add_argument("--indexar", action="store_true")
    ap.add_argument("--modo", choices=("auto", "palavras", "significado"), default="auto")
    a = ap.parse_args()

    motivo = perfil_recusado(a.perfil, a.indexar)
    raiz = Path(a.raiz).resolve()
    if not motivo and not raiz.is_dir():
        motivo = f"A biblioteca não existe: {raiz}"
    if motivo:
        print(motivo)
        return 2
    perfil = Path(a.perfil).resolve()
    os.environ["OPENJARVIS_HOME"] = str(perfil)
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    sys.path.insert(0, a.gui)
    import rag  # noqa: PLC0415  (lê o OPENJARVIS_HOME ao ser importado)

    projeto = {"nome": BIBLIOTECA, "caminho": str(raiz)}
    if a.indexar:
        projeto = preparar_perfil(perfil, raiz)
        resumo = rag.indexar(projeto)
        print("indexado:", json.dumps(resumo, ensure_ascii=False), flush=True)
        if resumo.get("erro"):
            return 1
    if not rag.existe(projeto):
        print(f"Não há índice de {BIBLIOTECA} em {perfil}. Use --indexar ou confira o --perfil.")
        return 2
    print(rag.estado(projeto).replace("**", ""), f"Modelo de embeddings configurado: {rag.modelo_embeddings()}.")
    return 1 if perguntar(rag, projeto, a.modo) else 0


if __name__ == "__main__":
    raise SystemExit(main())
