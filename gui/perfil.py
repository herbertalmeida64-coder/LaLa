"""Perfil de instalação do LaLa: "completo" (o LaLa inteiro) ou "dartrad" (o que o DartRAD Studio usa).

O perfil vem do arquivo perfil.txt na pasta do LaLa (escrito pelo Instalar.ps1 -Perfil) ou da variável
LALA_PERFIL. No perfil "dartrad" as funções que não são do IDE ficam desligadas e fora da interface:
nem os comandos, nem os botões, nem as linhas da ajuda e da instrução do modelo aparecem.
O código é o mesmo nos dois perfis.

Há também funções opcionais, que não fazem parte do LaLa público e ficam desligadas em qualquer perfil, a não ser
que a instalação as peça: o arquivo extras.txt na pasta do LaLa (uma por linha) ou a variável LALA_EXTRAS
(separadas por vírgula). Hoje só "solar" (as ferramentas de elétrica e solar e a skill de dimensionamento).
"""
from __future__ import annotations

import os
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ARQUIVO = RAIZ / "perfil.txt"
ARQUIVO_EXTRAS = RAIZ / "extras.txt"
PERFIS = ("completo", "dartrad")

# As funções que o perfil DartRAD tira. "blender" vem junto com a impressão 3D (blender_peca.py só é
# chamado pelo impressao3d.py).
FUNCOES_FORA_DARTRAD = ("email", "controle_pc", "navegador", "pesquisa_web", "impressao3d", "blender",
                        "planilhas", "lembretes")
# Funções fora do LaLa público: só existem quando pedidas no extras.txt ou no LALA_EXTRAS.
FUNCOES_OPCIONAIS = ("solar",)

# Marcas de cada função nos textos (ajuda, instrução do modelo), em português e em inglês.
_MARCAS = {
    "email": r"/emails?\b|\be-?mail\b.*(s[oó] leitura|read-only)",
    "controle_pc": r"`/pc`|/fazer\b|`/do\b|controle do pc|pc control|controlar o pc|control the pc",
    "navegador": r"/nav\b|/browse\b|navegador (pr[oó]prio )?do lala|lala's (own )?browser",
    "pesquisa_web": r"pesquisa na web|web search",
    "impressao3d": r"/peca\b|/part\b|impress[aã]o 3d|3d-printed",
    "blender": r"\bblender\b",
    "planilhas": r"\bplanilhas?\b|\bspreadsheets?\b",
    "lembretes": r"/lembretes?\b|/tarefa\b|/reminders?\b|/task\b|lembretes e tarefas|reminders and tasks",
    "solar": r"/fv\b|/pv\b|/strings?\b|/queda\b|/vdrop\b|/ohm\b|fotovolt|photovolt|el[eé]trica e solar|"
             r"electrical and solar",
}
# Comandos de cada função, já normalizados para português (idioma.normalizar_comando).
_COMANDOS = {
    "email": ("/emails", "/email"),
    "controle_pc": ("/pc", "/fazer", "/liberar", "/liberados", "/bloquear"),
    "navegador": ("/nav",),
    "pesquisa_web": (),
    "impressao3d": ("/peca",),
    "blender": (),
    "planilhas": (),
    "lembretes": ("/lembrete", "/lembretes", "/tarefa", "/tarefas", "/feito", "/apagar"),
    "solar": ("/fv", "/solar", "/strings", "/string", "/queda", "/ohm"),
}
# Linhas que falam da própria ajuda ficam sempre (citam comandos de exemplo de várias funções).
_SEMPRE = re.compile(r"/ajuda\b|/help\b", re.I)


_lido: tuple[object, str] | None = None  # (marca do perfil.txt, valor): a janela pergunta muitas vezes por redesenho
_extras_lidos: tuple[object, frozenset[str]] | None = None  # o mesmo para o extras.txt


def nome() -> str:
    """O perfil em uso: LALA_PERFIL (se for válido), senão perfil.txt, senão "completo"."""
    global _lido
    valor = os.environ.get("LALA_PERFIL", "").strip().lower()
    if valor in PERFIS:
        return valor
    try:
        marca = ARQUIVO.stat().st_mtime_ns
    except OSError:
        return "completo"
    if _lido is None or _lido[0] != marca:
        try:
            # utf-8-sig: um perfil.txt gravado no Bloco de Notas pode trazer BOM
            _lido = (marca, ARQUIVO.read_text(encoding="utf-8-sig").strip().lower())
        except OSError:
            return "completo"
    return _lido[1] if _lido[1] in PERFIS else "completo"


def dartrad() -> bool:
    return nome() == "dartrad"


def _so_opcionais(palavras: list[str]) -> frozenset[str]:
    return frozenset(p.strip().lower() for p in palavras) & frozenset(FUNCOES_OPCIONAIS)


def extras() -> frozenset[str]:
    """As funções opcionais pedidas: LALA_EXTRAS (se existir), senão o extras.txt; nomes desconhecidos não contam."""
    global _extras_lidos
    variavel = os.environ.get("LALA_EXTRAS")
    if variavel is not None:
        return _so_opcionais(variavel.split(","))
    try:
        marca = ARQUIVO_EXTRAS.stat().st_mtime_ns
    except OSError:
        return frozenset()
    if _extras_lidos is None or _extras_lidos[0] != marca:
        try:
            linhas = ARQUIVO_EXTRAS.read_text(encoding="utf-8-sig").splitlines()
        except OSError:
            return frozenset()
        _extras_lidos = (marca, _so_opcionais(linhas))
    return _extras_lidos[1]


def ativa(funcao: str) -> bool:
    """A função faz parte deste perfil?"""
    if funcao in FUNCOES_OPCIONAIS:
        return funcao in extras()
    return not (dartrad() and funcao in FUNCOES_FORA_DARTRAD)


def desligadas() -> tuple[str, ...]:
    return tuple(f for f in FUNCOES_FORA_DARTRAD + FUNCOES_OPCIONAIS if not ativa(f))


def _fala_de_desligada(linha: str, fora: tuple[str, ...]) -> bool:
    if _SEMPRE.search(linha):
        return False
    return any(re.search(_MARCAS[f], linha, re.I) for f in fora)


def _sem_exemplos_desligados(linha: str, fora: tuple[str, ...]) -> str:
    """Numa linha que fica (a que fala da ajuda), tira os comandos de exemplo das funções desligadas."""
    def desligado(m: re.Match) -> bool:
        return any(re.search(_MARCAS[f], m.group(1), re.I) for f in fora)

    return re.sub(r"`([^`]*)`,\s*", lambda m: "" if desligado(m) else m.group(0), linha)


def filtrar(texto: str) -> str:
    """O texto (já traduzido) sem as linhas e as seções das funções desligadas.

    Os blocos separados por linha em branco são seções: uma seção cujo título (linha em negrito) fala de uma
    função desligada sai inteira; a que fica só com o título também sai."""
    fora = desligadas()
    if not fora:
        return texto
    blocos = []
    for bloco in texto.split("\n\n"):
        linhas = bloco.split("\n")
        titulo = linhas[0].startswith("**")
        if titulo and _fala_de_desligada(linhas[0], fora):
            continue
        restantes = [_sem_exemplos_desligados(linha, fora) for linha in linhas
                     if not _fala_de_desligada(linha, fora)]
        if not restantes or (titulo and len(restantes) == 1 and len(linhas) > 1):
            continue
        blocos.append("\n".join(restantes))
    return "\n\n".join(blocos)


def comando_desligado(pedido: str) -> str | None:
    """A função desligada a que pertence o comando (já normalizado), ou None."""
    palavra = pedido.strip().split(maxsplit=1)[0].lower() if pedido.strip() else ""
    for funcao in desligadas():
        if palavra in _COMANDOS[funcao]:
            return funcao
    return None
