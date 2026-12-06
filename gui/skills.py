"""Skills do LaLa: instruções de texto que ensinam o modelo a fazer um tipo de tarefa.

Cada skill é uma pasta em ~/.openjarvis/skills/<nome>/ com um SKILL.md. Só o texto desse arquivo é
lido; nada é executado e nenhum outro arquivo da pasta é aberto. A skill ativa entra na instrução
do modelo. As skills de fábrica ficam em skills_padrao/, ao lado deste arquivo, e são copiadas para
a pasta do usuário na primeira vez (sem nunca sobrescrever o que ele editou).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import unicodedata
from pathlib import Path

AQUI = Path(__file__).resolve().parent
PASTA = Path(os.environ.get("OPENJARVIS_HOME") or (Path.home() / ".openjarvis"))
PASTA_SKILLS = PASTA / "skills"
PADRAO = AQUI / "skills_padrao"
ESTADO = PASTA_SKILLS / "skills.json"
LIMITE = 4500        # caracteres de uma skill que entram na instrução
MAX_ATIVAS = 2       # mais do que isso o modelo local deixa de seguir
RE_NOME = re.compile(r"^[a-z0-9][a-z0-9-]{1,39}$")

MODELO_NOVA = """---
nome: {nome}
descricao: (uma linha: para que serve e quando usar)
---

# {titulo}

## Quando usar
- (tipo de pedido em que esta skill ajuda)

## Como fazer
1. (passo a passo, curto e direto)

## Formato da resposta
- (como a resposta deve sair)

## Não fazer
- (erros comuns a evitar)
"""


def _sem_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")


def _estado() -> dict:
    try:
        dados = json.loads(ESTADO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        dados = {}
    return {"ativas": list(dados.get("ativas") or []), "removidas": list(dados.get("removidas") or [])}


def _gravar(estado: dict) -> None:
    PASTA_SKILLS.mkdir(parents=True, exist_ok=True)
    tmp = ESTADO.with_suffix(".tmp")
    tmp.write_text(json.dumps(estado, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, ESTADO)


def instalar_padrao() -> list[str]:
    """Copia as skills de fábrica que ainda não existem (e que o usuário não removeu)."""
    novas: list[str] = []
    if not PADRAO.is_dir():
        return novas
    estado = _estado()
    for origem in sorted(PADRAO.iterdir()):
        arquivo = origem / "SKILL.md"
        if not arquivo.is_file() or origem.name in estado["removidas"]:
            continue
        destino = PASTA_SKILLS / origem.name
        if destino.exists():
            continue
        destino.mkdir(parents=True)
        shutil.copyfile(arquivo, destino / "SKILL.md")
        novas.append(origem.name)
    return novas


def _ler(nome: str) -> dict | None:
    pasta = PASTA_SKILLS / nome
    arquivo = pasta / "SKILL.md"
    try:
        texto = arquivo.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None
    descricao, corpo = "", texto
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", texto, re.S)
    if m:
        corpo = m.group(2)
        d = re.search(r"^(?:descricao|descrição|description)\s*:\s*(.+)$", m.group(1), re.M | re.I)
        descricao = d.group(1).strip() if d else ""
    try:
        extras = sorted(p.name for p in pasta.iterdir() if p.name != "SKILL.md")
    except OSError:
        extras = []
    return {"nome": nome, "descricao": descricao, "corpo": corpo.strip(), "arquivo": arquivo, "extras": extras}


def listar() -> list[dict]:
    instalar_padrao()
    if not PASTA_SKILLS.is_dir():
        return []
    achadas = []
    for pasta in sorted(PASTA_SKILLS.iterdir()):
        if pasta.is_dir() and RE_NOME.match(pasta.name):
            skill = _ler(pasta.name)
            if skill:
                achadas.append(skill)
    return achadas


def ativas() -> list[str]:
    nomes = {s["nome"] for s in listar()}
    return [n for n in _estado()["ativas"] if n in nomes]


def _achar(pedido: str, todas: list[dict]) -> dict | None:
    alvo = _sem_acentos(pedido).strip().replace(" ", "-")
    for s in todas:
        if s["nome"] == alvo:
            return s
    parecidas = [s for s in todas if alvo and alvo in s["nome"]]
    return parecidas[0] if len(parecidas) == 1 else None


def contexto() -> str:
    """Texto das skills ativas, para a instrução do modelo."""
    try:
        nomes = ativas()
    except OSError:
        return ""
    partes = []
    for nome in nomes[:MAX_ATIVAS]:
        skill = _ler(nome)
        if skill and skill["corpo"]:
            partes.append(f"### Skill: {nome}\n{skill['corpo'][:LIMITE]}")
    return "\n\n".join(partes)


AJUDA = (
    "**Skills** (instruções de texto que me ensinam um tipo de tarefa; nada é executado)\n\n"
    "- `/skills` — lista as skills e mostra quais estão ativas.\n"
    "- `/skill <nome>` — ativa (no máximo duas ao mesmo tempo). `/skill desligar` desliga todas; "
    "`/skill desligar <nome>` desliga uma.\n"
    "- `/skill ver <nome>` — mostra o texto completo.\n"
    "- `/skill nova <nome>` — cria um modelo para você preencher. `/skill remover <nome>` apaga.\n"
    "- `/skill pasta` — onde ficam os arquivos, para editar no Bloco de Notas."
)


def comando(pedido: str, canal: str = "pc") -> str | None:
    s = pedido.strip()
    m = re.match(r"^/(skills?|habilidades?)\b\s*(.*)$", s, re.I | re.S)
    if not m:
        return None
    resto = m.group(2).strip()
    baixo = _sem_acentos(resto)
    todas = listar()
    estado = _estado()
    ligadas = [n for n in estado["ativas"] if any(t["nome"] == n for t in todas)]

    if baixo in ("ajuda", "help", "?"):
        return AJUDA
    if not resto or baixo == "lista":
        if not todas:
            return "Nenhuma skill instalada. Crie uma com `/skill nova <nome>`."
        linhas = ["**Skills instaladas**", ""]
        for t in todas:
            marca = " **(ativa)**" if t["nome"] in ligadas else ""
            linhas.append(f"- `{t['nome']}`{marca} — {t['descricao'] or 'sem descrição'}")
        linhas.append("\nAtive com `/skill <nome>`; veja o texto com `/skill ver <nome>`. `/skill ajuda` mostra o resto.")
        return "\n".join(linhas)
    if baixo == "pasta":
        return f"As skills ficam em:\n\n`{PASTA_SKILLS}`\n\nCada pasta tem um `SKILL.md`; só esse arquivo é lido."
    if baixo in ("desligar", "desativar", "nenhuma", "desligar tudo", "desligar todas"):
        estado["ativas"] = []
        _gravar(estado)
        return "Todas as skills foram desligadas."
    m2 = re.match(r"^(desligar|desativar)\s+(.+)$", baixo)
    if m2:
        alvo = _achar(m2.group(2), todas)
        if not alvo or alvo["nome"] not in ligadas:
            return "Essa skill não está ativa. Veja `/skills`."
        estado["ativas"] = [n for n in ligadas if n != alvo["nome"]]
        _gravar(estado)
        return f"Skill `{alvo['nome']}` desligada."
    m2 = re.match(r"^(ver|mostrar|ler)\s+(.+)$", baixo)
    if m2:
        alvo = _achar(m2.group(2), todas)
        if not alvo:
            return "Não achei essa skill. Veja `/skills`."
        aviso = ""
        if len(alvo["corpo"]) > LIMITE:
            aviso = f"\n\n**Atenção:** o texto tem {len(alvo['corpo'])} caracteres; só os primeiros {LIMITE} entram na instrução."
        if alvo["extras"]:
            aviso += "\n\nOutros arquivos na pasta (ignorados, nunca abertos nem executados): " + ", ".join(f"`{e}`" for e in alvo["extras"][:10])
        return f"**Skill `{alvo['nome']}`** — `{alvo['arquivo']}`\n\n{alvo['corpo']}{aviso}"
    m2 = re.match(r"^(nova|criar)\s+(.+)$", baixo)
    if m2:
        if canal != "pc":
            return "Criar skill só pela janela do PC."
        nome = re.sub(r"[^a-z0-9]+", "-", m2.group(2)).strip("-")[:40]
        if not RE_NOME.match(nome):
            return "Use um nome curto, com letras, números e hífen. Exemplo: `/skill nova orcamento-solar`."
        destino = PASTA_SKILLS / nome
        if destino.exists():
            return f"Já existe a skill `{nome}`. Veja com `/skill ver {nome}`."
        destino.mkdir(parents=True)
        (destino / "SKILL.md").write_text(MODELO_NOVA.format(nome=nome, titulo=nome.replace("-", " ").capitalize()), encoding="utf-8")
        return (f"Criei o modelo da skill `{nome}` em:\n\n`{destino / 'SKILL.md'}`\n\nAbra no Bloco de Notas, preencha "
                f"(até uma página) e ative com `/skill {nome}`.")
    m2 = re.match(r"^(remover|apagar|excluir)\s+(.+)$", baixo)
    if m2:
        if canal != "pc":
            return "Remover skill só pela janela do PC."
        alvo = _achar(m2.group(2), todas)
        if not alvo:
            return "Não achei essa skill. Veja `/skills`."
        shutil.rmtree(PASTA_SKILLS / alvo["nome"])
        estado["ativas"] = [n for n in ligadas if n != alvo["nome"]]
        if (PADRAO / alvo["nome"]).is_dir() and alvo["nome"] not in estado["removidas"]:
            estado["removidas"].append(alvo["nome"])   # de fábrica: não volta sozinha
        _gravar(estado)
        return f"Skill `{alvo['nome']}` removida."
    m2 = re.match(r"^(restaurar)\s+(.+)$", baixo)
    if m2:
        nome = m2.group(2).strip().replace(" ", "-")
        if not (PADRAO / nome / "SKILL.md").is_file():
            return "Só dá para restaurar uma skill de fábrica. Veja os nomes em `/skills`."
        estado["removidas"] = [n for n in estado["removidas"] if n != nome]
        _gravar(estado)
        destino = PASTA_SKILLS / nome
        destino.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(PADRAO / nome / "SKILL.md", destino / "SKILL.md")
        return f"Skill `{nome}` restaurada com o texto de fábrica."

    alvo = _achar(re.sub(r"^(ativar|ligar|usar)\s+", "", baixo), todas)
    if not alvo:
        return "Não achei essa skill. Veja a lista com `/skills`."
    if alvo["nome"] in ligadas:
        return f"A skill `{alvo['nome']}` já está ativa."
    saiu = ""
    if len(ligadas) >= MAX_ATIVAS:
        saiu = f" Desliguei `{ligadas[0]}` para caber (o limite são {MAX_ATIVAS} ao mesmo tempo)."
        ligadas = ligadas[1:]
    estado["ativas"] = ligadas + [alvo["nome"]]
    _gravar(estado)
    return (f"Skill `{alvo['nome']}` ativa: {alvo['descricao'] or 'sem descrição'}.{saiu}\n\n"
            "Vale para as próximas mensagens, até você usar `/skill desligar`.")
