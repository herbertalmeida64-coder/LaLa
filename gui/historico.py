"""Histórico de conversas do LaLa, com categorias. Tudo local, em ~/.openjarvis/historico.

- Uma conversa = um arquivo JSON (<id>.json) com título, categoria, datas e as mensagens.
- As categorias ficam em categorias.json; cada uma pode estar ligada a um projeto do LaLa.
- Este módulo não conhece a janela: só lê e grava arquivos.
- Os rótulos que a janela mostra (grupos de data, título padrão) saem no idioma atual, na hora da chamada.
"""

from __future__ import annotations

import json
import os
import re
import time
import unicodedata
import uuid
from datetime import date, datetime
from pathlib import Path

import idioma
from idioma import N_, trad

PASTA = Path(os.environ.get("OPENJARVIS_HOME") or (Path.home() / ".openjarvis")) / "historico"
ARQ_CATEGORIAS = PASTA / "categorias.json"
MAX_TITULO = 60
RE_ID = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{6}$")
SEM_TITULO = N_("Conversa sem título")
GRUPOS = (N_("Hoje"), N_("Ontem"), N_("Esta semana"), N_("Este mês"), N_("Mais antigas"))


def _norm(texto: str) -> str:
    sem = "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", sem).strip()


def novo_id() -> str:
    return f"{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"


def _arquivo(conv_id: str) -> Path:
    if not RE_ID.match(conv_id):
        raise ValueError(trad("id de conversa inválido"))
    return PASTA / f"{conv_id}.json"


def titulo_automatico(texto: str) -> str:
    """Título a partir da primeira pergunta: uma linha, sem Markdown, cortada numa palavra inteira."""
    t = re.sub(r"```.*?(```|$)", " ", texto, flags=re.S)
    t = re.sub(r"[*_`#>]+", "", t)
    t = re.sub(r"\s+", " ", t).strip(" .:;,-")
    if not t:
        return trad(SEM_TITULO)
    if len(t) > MAX_TITULO:
        corte = t.rfind(" ", 0, MAX_TITULO)
        t = t[: corte if corte > 20 else MAX_TITULO].rstrip(" ,.;:-") + "…"
    return t[0].upper() + t[1:]


def salvar(conv: dict) -> dict:
    """Grava a conversa (cria o id e as datas se faltarem) e devolve o registro gravado."""
    agora = time.time()
    reg = {
        "id": conv.get("id") or novo_id(),
        "titulo": (conv.get("titulo") or "").strip()[:120] or trad(SEM_TITULO),
        "categoria": (conv.get("categoria") or "").strip(),
        "fixada": bool(conv.get("fixada")),
        "criada": conv.get("criada") or agora,
        "atualizada": conv.get("atualizada") or agora,
        "mensagens": [[str(p), str(t)] for p, t in conv.get("mensagens", [])],
        "locais": sorted(int(i) for i in conv.get("locais", [])),
    }
    PASTA.mkdir(parents=True, exist_ok=True)
    destino = _arquivo(reg["id"])
    provisorio = destino.with_suffix(".tmp")
    provisorio.write_text(json.dumps(reg, ensure_ascii=False), encoding="utf-8")
    os.replace(provisorio, destino)      # nunca deixa um arquivo pela metade
    return reg


def carregar(conv_id: str) -> dict | None:
    try:
        reg = json.loads(_arquivo(conv_id).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(reg, dict) or not isinstance(reg.get("mensagens"), list):
        return None
    reg["mensagens"] = [(str(m[0]), str(m[1])) for m in reg["mensagens"] if isinstance(m, list) and len(m) == 2]
    reg["locais"] = [i for i in reg.get("locais", []) if isinstance(i, int)]
    reg.setdefault("titulo", SEM_TITULO)
    if reg["titulo"] in (SEM_TITULO, idioma.catalogo().get(SEM_TITULO), idioma.catalogo("pt-PT").get(SEM_TITULO)):
        reg["titulo"] = trad(SEM_TITULO)   # título padrão gravado num idioma aparece no idioma atual
    reg.setdefault("categoria", "")
    reg.setdefault("fixada", False)
    reg.setdefault("criada", 0)
    reg.setdefault("atualizada", reg["criada"])
    reg["id"] = conv_id
    return reg


def _alterar(conv_id: str, **campos) -> bool:
    reg = carregar(conv_id)
    if reg is None:
        return False
    reg.update(campos)
    salvar(reg)
    return True


def renomear(conv_id: str, titulo: str) -> bool:
    titulo = re.sub(r"\s+", " ", titulo).strip()
    return bool(titulo) and _alterar(conv_id, titulo=titulo)


def definir_categoria(conv_id: str, categoria: str) -> bool:
    return _alterar(conv_id, categoria=categoria.strip())


def fixar(conv_id: str, valor: bool) -> bool:
    return _alterar(conv_id, fixada=bool(valor))


def apagar(conv_id: str) -> bool:
    try:
        _arquivo(conv_id).unlink()
        return True
    except (OSError, ValueError):
        return False


def listar(categoria: str | None = None, busca: str = "") -> list[dict]:
    """Resumo de cada conversa (sem as mensagens): fixadas primeiro, depois as mais recentes.

    categoria=None traz todas; "" traz só as sem categoria. A busca olha o título e o texto.
    """
    termos = _norm(busca).split()
    saida = []
    for arq in PASTA.glob("*.json") if PASTA.is_dir() else ():
        if not RE_ID.match(arq.stem):
            continue
        reg = carregar(arq.stem)
        if reg is None:
            continue
        if categoria is not None and _norm(reg["categoria"]) != _norm(categoria):
            continue
        if termos:
            alvo = _norm(reg["titulo"] + " " + " ".join(t for _, t in reg["mensagens"]))
            if not all(t in alvo for t in termos):
                continue
        saida.append({k: reg[k] for k in ("id", "titulo", "categoria", "fixada", "criada", "atualizada")}
                     | {"mensagens": len(reg["mensagens"])})
    saida.sort(key=lambda r: (not r["fixada"], -float(r["atualizada"] or 0)))
    return saida


def grupo(carimbo: float, hoje: date | None = None) -> str:
    """Em que grupo de data a conversa aparece na lista (rótulo já no idioma atual)."""
    hoje = hoje or date.today()
    try:
        dias = (hoje - date.fromtimestamp(float(carimbo))).days
    except (OverflowError, OSError, ValueError):
        return trad(GRUPOS[4])
    if dias <= 0:
        return trad(GRUPOS[0])
    if dias == 1:
        return trad(GRUPOS[1])
    if dias < 7:
        return trad(GRUPOS[2])
    if dias < 31:
        return trad(GRUPOS[3])
    return trad(GRUPOS[4])


# ---- categorias ------------------------------------------------------------
def categorias() -> list[dict]:
    """[{"nome": ..., "projeto": ...}], na ordem em que foram criadas."""
    try:
        dados = json.loads(ARQ_CATEGORIAS.read_text(encoding="utf-8"))
        lista = dados.get("categorias", []) if isinstance(dados, dict) else []
    except (OSError, ValueError):
        lista = []
    return [{"nome": str(c.get("nome", "")).strip(), "projeto": str(c.get("projeto", "")).strip()}
            for c in lista if isinstance(c, dict) and str(c.get("nome", "")).strip()]


def _gravar_categorias(lista: list[dict]) -> None:
    PASTA.mkdir(parents=True, exist_ok=True)
    ARQ_CATEGORIAS.write_text(json.dumps({"categorias": lista}, ensure_ascii=False, indent=1), encoding="utf-8")


def achar_categoria(nome: str) -> dict | None:
    return next((c for c in categorias() if _norm(c["nome"]) == _norm(nome)), None)


def criar_categoria(nome: str, projeto: str = "") -> dict | None:
    """Cria a categoria (ou devolve a que já existe com esse nome). None se o nome for vazio."""
    nome = re.sub(r"\s+", " ", nome).strip()[:40]
    if not nome:
        return None
    existente = achar_categoria(nome)
    if existente:
        return existente
    lista = categorias()
    nova = {"nome": nome, "projeto": projeto.strip()}
    lista.append(nova)
    _gravar_categorias(lista)
    return nova


def ligar_projeto(nome: str, projeto: str) -> bool:
    lista = categorias()
    for c in lista:
        if _norm(c["nome"]) == _norm(nome):
            c["projeto"] = projeto.strip()
            _gravar_categorias(lista)
            return True
    return False


def remover_categoria(nome: str) -> int:
    """Tira a categoria da lista; as conversas dela ficam sem categoria. Devolve quantas mudaram."""
    lista = [c for c in categorias() if _norm(c["nome"]) != _norm(nome)]
    _gravar_categorias(lista)
    mudadas = 0
    for reg in listar(categoria=nome):
        mudadas += bool(definir_categoria(reg["id"], ""))
    return mudadas


def contagem() -> dict[str, int]:
    """Quantas conversas há em cada categoria ("" = sem categoria)."""
    total: dict[str, int] = {}
    for reg in listar():
        total[reg["categoria"]] = total.get(reg["categoria"], 0) + 1
    return total
