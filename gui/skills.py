"""Skills do LaLa: instruções de texto que ensinam o modelo a fazer um tipo de tarefa.

Cada skill é uma pasta em ~/.openjarvis/skills/<nome>/ com um SKILL.md. Só o texto desse arquivo é
lido; nada é executado e nenhum outro arquivo da pasta é aberto. A skill ativa entra na instrução
do modelo. As skills de fábrica ficam em skills_padrao/, ao lado deste arquivo, e são copiadas para
a pasta do usuário na primeira vez (sem nunca sobrescrever o que ele editou).

Idioma: cada skill de fábrica tem SKILL.md (português) e pode ter SKILL.en.md (inglês). Em inglês, a cópia
de fábrica e o modelo de skill nova saem em inglês; uma skill de fábrica que o usuário não editou é lida
no idioma atual. Skill criada ou editada pelo usuário é usada como ele escreveu, em qualquer idioma.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import unicodedata
from pathlib import Path

import idioma
from idioma import N_, trad

AQUI = Path(__file__).resolve().parent
PASTA = Path(os.environ.get("OPENJARVIS_HOME") or (Path.home() / ".openjarvis"))
PASTA_SKILLS = PASTA / "skills"
PADRAO = AQUI / "skills_padrao"
# Skills de fábrica de uma função opcional (perfil.py): só se instalam quando a função foi pedida.
FUNCAO_DA_SKILL = {"dimensionamento-fotovoltaico": "solar"}
ESTADO = PASTA_SKILLS / "skills.json"
LIMITE = 4500        # caracteres de uma skill que entram na instrução
MAX_ATIVAS = 2       # mais do que isso o modelo local deixa de seguir
RE_NOME = re.compile(r"^[a-z0-9][a-z0-9-]{1,39}$")
ARQ_EN = "SKILL.en.md"   # versão em inglês de uma skill de fábrica

MODELO_NOVA = N_("""---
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
""")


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


def _arquivo_padrao(nome: str) -> Path:
    """SKILL.md de fábrica no idioma atual: SKILL.en.md em inglês, se existir; senão o SKILL.md."""
    pasta = PADRAO / nome
    if idioma.ingles() and (pasta / ARQ_EN).is_file():
        return pasta / ARQ_EN
    return pasta / "SKILL.md"


def _ler_texto(arquivo: Path) -> str | None:
    try:
        return arquivo.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None


def _igual(texto: str | None) -> str | None:
    return texto.replace("\r\n", "\n").strip() if texto is not None else None


def _no_idioma_atual(nome: str, texto: str) -> str:
    """Skill de fábrica que o usuário não editou sai no idioma atual; editada ou dele, fica como está."""
    pasta = PADRAO / nome
    if not (pasta / "SKILL.md").is_file():
        return texto
    atual = _ler_texto(_arquivo_padrao(nome))
    if atual is None or _igual(texto) == _igual(atual):
        return texto
    de_fabrica = {_igual(_ler_texto(pasta / "SKILL.md")), _igual(_ler_texto(pasta / ARQ_EN))} - {None}
    return atual if _igual(texto) in de_fabrica else texto


def _de_fabrica_ativa(nome: str) -> bool:
    """A skill de fábrica faz parte desta instalação? (as de uma função opcional só com a função pedida)"""
    import perfil  # noqa: PLC0415

    return perfil.ativa(FUNCAO_DA_SKILL.get(nome, ""))


def instalar_padrao() -> list[str]:
    """Copia as skills de fábrica que ainda não existem (e que o usuário não removeu), no idioma atual."""
    novas: list[str] = []
    if not PADRAO.is_dir():
        return novas
    estado = _estado()
    for origem in sorted(PADRAO.iterdir()):
        arquivo = origem / "SKILL.md"
        if not arquivo.is_file() or origem.name in estado["removidas"] or not _de_fabrica_ativa(origem.name):
            continue
        destino = PASTA_SKILLS / origem.name
        if destino.exists():
            continue
        destino.mkdir(parents=True)
        shutil.copyfile(_arquivo_padrao(origem.name), destino / "SKILL.md")
        novas.append(origem.name)
    return novas


def _ler(nome: str) -> dict | None:
    pasta = PASTA_SKILLS / nome
    arquivo = pasta / "SKILL.md"
    texto = _ler_texto(arquivo)
    if texto is None:
        return None
    texto = _no_idioma_atual(nome, texto)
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


AJUDA = N_(
    "**Skills** (instruções de texto que me ensinam um tipo de tarefa; nada é executado)\n\n"
    "- `/skills` — lista as skills e mostra quais estão ativas.\n"
    "- `/skill <nome>` — ativa (no máximo duas ao mesmo tempo). `/skill desligar` desliga todas; "
    "`/skill desligar <nome>` desliga uma.\n"
    "- `/skill ver <nome>` — mostra o texto completo.\n"
    "- `/skill nova <nome>` — cria um modelo para você preencher. `/skill remover <nome>` apaga.\n"
    "- `/skill pasta` — onde ficam os arquivos, para editar no Bloco de Notas."
)
NAO_ACHEI = N_("Não achei essa skill. Veja `/skills`.")
SEM_DESCRICAO = N_("sem descrição")
# Subcomandos: off/view/show/new já chegam como desligar/ver/nova; os outros em inglês valem aqui.
DESLIGAR_TUDO = ("desligar", "desativar", "nenhuma", "desligar tudo", "desligar todas", "desligar all",
                 "disable", "deactivate", "none", "disable all", "deactivate all")


def _listagem(todas: list[dict], ligadas: list[str]) -> str:
    if not todas:
        return trad("Nenhuma skill instalada. Crie uma com `/skill nova <nome>`.")
    linhas = [trad("**Skills instaladas**"), ""]
    for t in todas:
        marca = " **(" + trad("ativa") + ")**" if t["nome"] in ligadas else ""
        linhas.append(f"- `{t['nome']}`{marca} — {t['descricao'] or trad(SEM_DESCRICAO)}")
    linhas.append("\n" + trad("Ative com `/skill <nome>`; veja o texto com `/skill ver <nome>`. "
                              "`/skill ajuda` mostra o resto."))
    return "\n".join(linhas)


def _ver(alvo: dict) -> str:
    aviso = ""
    if len(alvo["corpo"]) > LIMITE:
        aviso = "\n\n" + trad("**Atenção:** o texto tem {n} caracteres; só os primeiros {limite} entram na instrução.",
                              n=len(alvo["corpo"]), limite=LIMITE)
    if alvo["extras"]:
        aviso += "\n\n" + trad("Outros arquivos na pasta (ignorados, nunca abertos nem executados):") + " " + \
            ", ".join(f"`{e}`" for e in alvo["extras"][:10])
    return f"**Skill `{alvo['nome']}`** — `{alvo['arquivo']}`\n\n{alvo['corpo']}{aviso}"


def _nova(texto: str, canal: str) -> str:
    if canal != "pc":
        return trad("Criar skill só pela janela do PC.")
    nome = re.sub(r"[^a-z0-9]+", "-", texto).strip("-")[:40]
    if not RE_NOME.match(nome):
        return trad("Use um nome curto, com letras, números e hífen. Exemplo: `/skill nova revisao-flutter`.")
    destino = PASTA_SKILLS / nome
    if destino.exists():
        return trad("Já existe a skill `{nome}`. Veja com `/skill ver {nome}`.", nome=nome)
    destino.mkdir(parents=True)
    (destino / "SKILL.md").write_text(trad(MODELO_NOVA, nome=nome, titulo=nome.replace("-", " ").capitalize()),
                                      encoding="utf-8")
    return trad("Criei o modelo da skill `{nome}` em:\n\n`{arquivo}`\n\nAbra no Bloco de Notas, preencha "
                "(até uma página) e ative com `/skill {nome}`.", nome=nome, arquivo=destino / "SKILL.md")


def _restaurar(texto: str, estado: dict) -> str:
    nome = texto.strip().replace(" ", "-")
    if not RE_NOME.match(nome) or not (PADRAO / nome / "SKILL.md").is_file() or not _de_fabrica_ativa(nome):
        return trad("Só dá para restaurar uma skill de fábrica. Veja os nomes em `/skills`.")
    estado["removidas"] = [n for n in estado["removidas"] if n != nome]
    _gravar(estado)
    destino = PASTA_SKILLS / nome
    destino.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(_arquivo_padrao(nome), destino / "SKILL.md")
    return trad("Skill `{nome}` restaurada com o texto de fábrica.", nome=nome)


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
        return trad(AJUDA)
    if not resto or baixo in ("lista", "list"):
        return _listagem(todas, ligadas)
    if baixo in ("pasta", "folder"):
        return trad("As skills ficam em:\n\n`{pasta}`\n\nCada pasta tem um `SKILL.md`; só esse arquivo é lido.",
                    pasta=PASTA_SKILLS)
    if baixo in DESLIGAR_TUDO:
        estado["ativas"] = []
        _gravar(estado)
        return trad("Todas as skills foram desligadas.")
    m2 = re.match(r"^(desligar|desativar|disable|deactivate)\s+(.+)$", baixo)
    if m2:
        alvo = _achar(m2.group(2), todas)
        if not alvo or alvo["nome"] not in ligadas:
            return trad("Essa skill não está ativa. Veja `/skills`.")
        estado["ativas"] = [n for n in ligadas if n != alvo["nome"]]
        _gravar(estado)
        return trad("Skill `{nome}` desligada.", nome=alvo["nome"])
    m2 = re.match(r"^(ver|mostrar|ler|view|show|read)\s+(.+)$", baixo)
    if m2:
        alvo = _achar(m2.group(2), todas)
        return _ver(alvo) if alvo else trad(NAO_ACHEI)
    m2 = re.match(r"^(nova|criar|new|create)\s+(.+)$", baixo)
    if m2:
        return _nova(m2.group(2), canal)
    m2 = re.match(r"^(remover|apagar|excluir|remove|delete)\s+(.+)$", baixo)
    if m2:
        if canal != "pc":
            return trad("Remover skill só pela janela do PC.")
        alvo = _achar(m2.group(2), todas)
        if not alvo:
            return trad(NAO_ACHEI)
        shutil.rmtree(PASTA_SKILLS / alvo["nome"])
        estado["ativas"] = [n for n in ligadas if n != alvo["nome"]]
        if (PADRAO / alvo["nome"]).is_dir() and alvo["nome"] not in estado["removidas"]:
            estado["removidas"].append(alvo["nome"])   # de fábrica: não volta sozinha
        _gravar(estado)
        return trad("Skill `{nome}` removida.", nome=alvo["nome"])
    m2 = re.match(r"^(restaurar|restore)\s+(.+)$", baixo)
    if m2:
        return _restaurar(m2.group(2), estado)

    alvo = _achar(re.sub(r"^(ativar|ligar|usar|activate|enable|use|on)\s+", "", baixo), todas)
    if not alvo:
        return trad("Não achei essa skill. Veja a lista com `/skills`.")
    if alvo["nome"] in ligadas:
        return trad("A skill `{nome}` já está ativa.", nome=alvo["nome"])
    saiu = ""
    if len(ligadas) >= MAX_ATIVAS:
        saiu = " " + trad("Desliguei `{nome}` para caber (o limite são {limite} ao mesmo tempo).",
                          nome=ligadas[0], limite=MAX_ATIVAS)
        ligadas = ligadas[1:]
    estado["ativas"] = ligadas + [alvo["nome"]]
    _gravar(estado)
    return trad("Skill `{nome}` ativa: {descricao}.{saiu}\n\nVale para as próximas mensagens, até você usar "
                "`/skill desligar`.", nome=alvo["nome"], descricao=alvo["descricao"] or trad(SEM_DESCRICAO), saiu=saiu)
