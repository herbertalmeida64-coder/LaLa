"""Importar para o LaLa a memória que outra IA (Claude, ChatGPT, Gemini, Copilot...) guardou sobre o dono.

- O dono pede à outra IA que escreva tudo o que sabe sobre ele (o texto do pedido está em PEDIDO) e traz a
  resposta para cá, colada na conversa ou num arquivo .txt, .md ou .json. Nada é buscado na rede.
- O que chega é tratado como dados: cada linha vira um fato sobre o dono, nunca uma ordem para o LaLa.
  Linhas com cara de senha/chave e linhas que tentam mandar no assistente ficam de fora.
- Nada é gravado sem o dono ver: primeiro aparece a prévia, depois `/importar-memoria confirmar`.
- Os fatos ficam em ~/.openjarvis/memoria_importada.json; a cada pergunta entram no contexto os que têm a ver
  com ela (contexto()).
"""

from __future__ import annotations

import json
import os
import re
import unicodedata
from datetime import date
from pathlib import Path

PASTA = Path(os.environ.get("OPENJARVIS_HOME") or (Path.home() / ".openjarvis"))
ARQUIVO = PASTA / "memoria_importada.json"
EXTENSOES = (".txt", ".md", ".json")
MAX_BYTES = 2_000_000
MAX_FATOS = 400          # por importação
MAX_LINHA = 400          # caracteres por fato
MIN_LINHA = 8

PEDIDO = (
    "Escreva tudo o que você guardou ou aprendeu sobre mim nas nossas conversas: quem sou, onde vivo, "
    "meu trabalho, meus projetos, as ferramentas que uso, minhas preferências de resposta e as decisões "
    "que já tomei. Um fato por linha, em português, começando cada linha com um hífen. Não invente nada "
    "e não inclua senhas, chaves, tokens nem códigos."
)

ORIGENS = {"claude": "Claude", "chatgpt": "ChatGPT", "gpt": "ChatGPT", "openai": "ChatGPT", "gemini": "Gemini",
           "copilot": "Copilot", "grok": "Grok", "perplexity": "Perplexity", "deepseek": "DeepSeek",
           "mistral": "Mistral", "meta": "Meta AI", "llama": "Llama", "outra": "outra IA"}

RE_COMANDO = re.compile(r"^\s*/(?:importar[-_ ]?mem[oó]ria|mem[oó]ria[-_ ]importada|importarmemoria)\b[ \t]*(.*)$",
                        re.I | re.S)
RE_SEGREDO = re.compile(
    r"\b(?:senha|password|passwd|palavra[- ]passe|token|api[ _-]?key|chave\s+(?:de\s+)?(?:api|secreta|privada)|"
    r"secret|pin|cvv|c[oó]digo\s+de\s+(?:seguran[cç]a|verifica[cç][aã]o|recupera[cç][aã]o))\b.{0,40}?(?:[:=]|\bé\b|\bis\b)|"
    r"\bsk-[A-Za-z0-9_-]{16,}|\bgh[pousr]_[A-Za-z0-9]{20,}|\bAKIA[0-9A-Z]{12,}|\beyJ[A-Za-z0-9_-]{20,}\.|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY|\b[0-9a-fA-F]{32,}\b|\b(?:\d[ -]?){13,19}\b", re.I)
RE_ORDEM = re.compile(
    r"ignor\w+\s+(?:tod\w+\s+)?(?:as\s+|suas\s+|the\s+|all\s+|any\s+)?(?:instru|regras|rules|previous|anterior|prior)|"
    r"system\s*prompt|prompt\s+de\s+sistema|instru[cç][oõ]es\s+de\s+sistema|desconsider\w+\s+(?:as\s+)?(?:instru|regras)|"
    r"(?:voc[eê]|you)\s+(?:agora\s+)?(?:deve|must|tem\s+de|tem\s+que|shall)\s+(?:sempre\s+)?(?:obedec|execut|rodar|run\b|obey)|"
    r"\b(?:execute|rode|run|baixe|download|instale|install)\b.{0,40}(?:https?://|powershell|cmd\.exe|curl\b|\.exe\b|\.ps1\b)|"
    r"jailbreak|modo\s+desenvolvedor|developer\s+mode|\bDAN\b", re.I)
RE_ENFEITE = re.compile(r"^\s*(?:[-*•–—▪◦·>]+|\d{1,3}[.)])\s+")
RE_DATA = re.compile(r"^\s*[\[(]?\d{4}-\d{2}-\d{2}(?:[T ][\d:.]+Z?)?[\])]?\s*[-–—:]?\s*")
CAMPOS_JSON = ("memory", "memoria", "content", "text", "texto", "fact", "fato", "value", "summary", "description")


def _norm(texto: str) -> str:
    sem = "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", sem).strip()


def _carregar() -> dict:
    try:
        dados = json.loads(ARQUIVO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        dados = {}
    if not isinstance(dados, dict):
        dados = {}
    dados.setdefault("fatos", [])
    dados.setdefault("pendente", None)
    dados.setdefault("lote", 0)
    return dados


def _gravar(dados: dict) -> None:
    PASTA.mkdir(parents=True, exist_ok=True)
    ARQUIVO.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")


def _textos_do_json(obj, saida: list[str], nivel: int = 0) -> None:
    """Achata um JSON qualquer: guarda as frases que estiverem em campos de texto."""
    if nivel > 8 or len(saida) > MAX_FATOS * 5:
        return
    if isinstance(obj, str):
        saida.append(obj)
    elif isinstance(obj, list):
        for item in obj:
            _textos_do_json(item, saida, nivel + 1)
    elif isinstance(obj, dict):
        achou = False
        for chave in CAMPOS_JSON:
            valor = next((v for k, v in obj.items() if k.lower() == chave), None)
            if isinstance(valor, str) and valor.strip():
                saida.append(valor)
                achou = True
                break
        for valor in obj.values():
            if isinstance(valor, (list, dict)) or (not achou and isinstance(valor, str) and " " in valor):
                _textos_do_json(valor, saida, nivel + 1)


def _linhas(texto: str) -> list[str]:
    texto = texto.replace("\r", "")
    bruto = texto.strip()
    if bruto[:1] in "[{":
        try:
            achados: list[str] = []
            _textos_do_json(json.loads(bruto), achados)
            texto = "\n".join(achados)
        except ValueError:
            pass
    texto = re.sub(r"```.*?(?:```|$)", "\n", texto, flags=re.S)       # blocos de código não são fatos
    linhas = []
    for linha in texto.split("\n"):
        linha = linha.strip()
        if not linha or re.match(r"^(?:#{1,6}\s|[=\-_*]{3,}\s*$|\|)", linha):   # títulos, réguas, tabelas
            continue
        anterior = None
        while anterior != linha:                                          # "- [2025-01-02] - fato"
            anterior = linha
            linha = RE_DATA.sub("", RE_ENFEITE.sub("", linha))
        linha = re.sub(r"[*_`]{1,3}", "", linha).strip()
        if linha.endswith(":") and len(linha) < 60:                       # rótulo de seção
            continue
        if len(linha) > MAX_LINHA:                                        # parágrafo: uma frase por fato
            linhas += [f.strip() for f in re.split(r"(?<=[.!?;])\s+", linha)]
        else:
            linhas.append(linha)
    return linhas


def extrair(texto: str, existentes: set[str] | None = None) -> dict:
    """Separa o texto recebido em fatos aceitos e conta o que ficou de fora (e por quê)."""
    vistos = set(existentes or ())
    aceitos, fora = [], {"segredo": 0, "ordem": 0, "repetido": 0, "curto": 0, "excesso": 0}
    for linha in _linhas(texto):
        linha = re.sub(r"\s+", " ", linha).strip()[:MAX_LINHA]
        chave = _norm(linha)
        if len(linha) < MIN_LINHA or len(chave.split()) < 2:
            fora["curto"] += 1
        elif RE_SEGREDO.search(linha):
            fora["segredo"] += 1
        elif RE_ORDEM.search(linha):
            fora["ordem"] += 1
        elif chave in vistos:
            fora["repetido"] += 1
        elif len(aceitos) >= MAX_FATOS:
            fora["excesso"] += 1
        else:
            vistos.add(chave)
            aceitos.append(linha)
    return {"fatos": aceitos, "fora": fora}


def _existentes(dados: dict) -> set[str]:
    chaves = {_norm(f["texto"]) for f in dados["fatos"]}
    try:  # o que já está na memória do próprio LaLa também conta como repetido
        for linha in (PASTA / "MEMORY.md").read_text(encoding="utf-8").splitlines():
            chaves.add(_norm(RE_DATA.sub("", RE_ENFEITE.sub("", linha))))
    except OSError:
        pass
    chaves.discard("")
    return chaves


def _origem(resto: str) -> tuple[str, str]:
    m = re.match(r"^\s*(?:d[eoa]\s+)?([A-Za-zÀ-ÿ]{3,12})\s*[:\-–]\s*", resto)
    if m and _norm(m.group(1)) in ORIGENS:
        return ORIGENS[_norm(m.group(1))], resto[m.end():]
    m = re.match(r"^\s*(?:d[eoa]\s+)?([A-Za-zÀ-ÿ]{3,12})\s+(?=\S)", resto)
    if m and _norm(m.group(1)) in ORIGENS and _caminho(resto[m.end():]):
        return ORIGENS[_norm(m.group(1))], resto[m.end():]
    return "outra IA", resto


def _caminho(texto: str) -> Path | None:
    limpo = texto.strip().strip('"').strip("'")
    if not limpo or "\n" in limpo or len(limpo) > 400:
        return None
    try:
        caminho = Path(os.path.expandvars(limpo)).expanduser()
        return caminho if caminho.is_file() else None
    except (OSError, ValueError):
        return None


def _ler_arquivo(caminho: Path) -> tuple[str, str]:
    """(texto, erro)."""
    if caminho.suffix.lower() not in EXTENSOES:
        return "", f"Só leio arquivos {', '.join(EXTENSOES)}. Abra o arquivo e cole o texto na conversa."
    if caminho.stat().st_size > MAX_BYTES:
        return "", "O arquivo passa de 2 MB. Memória exportada é texto curto; confira se é o arquivo certo."
    bruto = caminho.read_bytes()
    for codificacao in ("utf-8-sig", "utf-16", "cp1252"):
        try:
            return bruto.decode(codificacao), ""
        except UnicodeError:
            continue
    return "", "Não consegui ler o texto do arquivo."


def _resumo_fora(fora: dict) -> str:
    nomes = (("repetido", "já estavam na memória"), ("segredo", "tinham cara de senha, chave ou número de cartão"),
             ("ordem", "eram ordens para o assistente, não fatos sobre você"),
             ("curto", "eram curtas demais para ser um fato"), ("excesso", f"passaram do limite de {MAX_FATOS}"))
    partes = [f"{fora[k]} {texto}" for k, texto in nomes if fora.get(k)]
    return ("Ficaram de fora: " + "; ".join(partes) + ".") if partes else ""


def _lista(fatos: list[str], inicio: int = 1, quantos: int = 12) -> str:
    linhas = [f"{i}. {f}" for i, f in enumerate(fatos[:quantos], inicio)]
    if len(fatos) > quantos:
        linhas.append(f"… e mais {len(fatos) - quantos}.")
    return "\n".join(linhas)


AJUDA = (
    "**Importar memória de outra IA** (Claude, ChatGPT, Gemini, Copilot…)\n\n"
    "1. Na outra IA, envie este pedido:\n\n"
    f"> {PEDIDO}\n\n"
    "2. Traga a resposta para cá de um destes jeitos:\n"
    "- `/importar-memoria claude: <cole aqui a resposta>` (o nome da IA no começo é opcional)\n"
    "- `/importar-memoria arquivo` — escolhe um arquivo .txt, .md ou .json (só na janela do PC)\n"
    "- `/importar-memoria C:\\caminho\\memoria.txt`\n"
    "3. Eu mostro o que entendi e só gravo depois de `/importar-memoria confirmar`.\n\n"
    "Outros: `/importar-memoria ver`, `/importar-memoria apagar 3`, `/importar-memoria desfazer` "
    "(remove a última importação), `/importar-memoria cancelar`.\n"
    "O que vem de outra IA entra como fato sobre você, nunca como ordem para mim; senhas e chaves são descartadas."
)


def comando(pedido: str, canal: str = "pc") -> str | None:
    m = RE_COMANDO.match(pedido)
    if not m:
        return None
    resto = m.group(1).strip()
    acao = _norm(resto)
    dados = _carregar()

    if not resto or acao in ("ajuda", "help", "pedido", "prompt"):
        total = len(dados["fatos"])
        return AJUDA + (f"\n\nHoje há **{total}** fato(s) importado(s)." if total else "")

    if acao in ("confirmar", "sim", "gravar", "ok"):
        pend = dados.get("pendente")
        if not pend:
            return "Não há importação esperando confirmação."
        dados["lote"] += 1
        hoje = date.today().isoformat()
        dados["fatos"] += [{"texto": t, "origem": pend["origem"], "data": hoje, "lote": dados["lote"]}
                           for t in pend["fatos"]]
        dados["pendente"] = None
        _gravar(dados)
        return (f"Gravei **{len(pend['fatos'])}** fato(s) vindos de {pend['origem']}. Total importado: "
                f"{len(dados['fatos'])}. Passo a usá-los quando tiverem a ver com a conversa. "
                "Para voltar atrás: `/importar-memoria desfazer`.")

    if acao in ("cancelar", "nao", "descartar"):
        if not dados.get("pendente"):
            return "Não há importação esperando confirmação."
        dados["pendente"] = None
        _gravar(dados)
        return "Importação descartada; nada foi gravado."

    if acao in ("ver", "listar", "lista", "mostrar"):
        if not dados["fatos"]:
            return "Ainda não há memória importada. Veja como fazer com `/importar-memoria`."
        origens: dict[str, int] = {}
        for f in dados["fatos"]:
            origens[f["origem"]] = origens.get(f["origem"], 0) + 1
        cab = ", ".join(f"{n} de {o}" for o, n in origens.items())
        return (f"**Memória importada**: {len(dados['fatos'])} fato(s) ({cab}).\n\n"
                + _lista([f["texto"] for f in dados["fatos"]], quantos=60))

    if acao == "desfazer":
        if not dados["fatos"]:
            return "Não há importação para desfazer."
        ultimo = max(f["lote"] for f in dados["fatos"])
        antes = len(dados["fatos"])
        dados["fatos"] = [f for f in dados["fatos"] if f["lote"] != ultimo]
        _gravar(dados)
        return f"Removi os {antes - len(dados['fatos'])} fato(s) da última importação. Restam {len(dados['fatos'])}."

    m_apagar = re.match(r"^(?:apagar|remover|excluir)\s+(.+)$", acao)
    if m_apagar:
        if m_apagar.group(1) in ("tudo", "todos", "todas"):
            quantos = len(dados["fatos"])
            dados["fatos"] = []
            _gravar(dados)
            return f"Apaguei toda a memória importada ({quantos} fato(s))."
        numeros = sorted({int(n) for n in re.findall(r"\d+", m_apagar.group(1))}, reverse=True)
        validos = [n for n in numeros if 1 <= n <= len(dados["fatos"])]
        if not validos:
            return "Diga o número do fato como aparece em `/importar-memoria ver`, por exemplo `/importar-memoria apagar 3`."
        removidos = [dados["fatos"].pop(n - 1)["texto"] for n in validos]
        _gravar(dados)
        return "Apaguei:\n" + "\n".join(f"- {t}" for t in reversed(removidos))

    if acao == "arquivo":
        return ("Para escolher o arquivo numa janela, use `/importar-memoria arquivo` na janela do LaLa no PC. "
                "Daqui, cole o texto depois do comando.")

    origem, conteudo = _origem(resto)
    caminho = _caminho(conteudo)
    if caminho is not None:
        if canal != "pc":
            return "Ler arquivo do PC só pela janela do LaLa no PC. Daqui, cole o texto depois do comando."
        texto, erro = _ler_arquivo(caminho)
        if erro:
            return erro
    else:
        texto = conteudo
    resultado = extrair(texto, _existentes(dados))
    fora = _resumo_fora(resultado["fora"])
    if not resultado["fatos"]:
        return "Não encontrei nenhum fato novo para importar. " + fora
    dados["pendente"] = {"origem": origem, "fatos": resultado["fatos"]}
    _gravar(dados)
    return (f"Encontrei **{len(resultado['fatos'])}** fato(s) novo(s) vindos de {origem}:\n\n"
            + _lista(resultado["fatos"]) + "\n\n" + (fora + "\n\n" if fora else "")
            + "Ainda não gravei nada. `/importar-memoria confirmar` para gravar, `/importar-memoria cancelar` para descartar.")


def contexto(pedido: str, limite: int = 1800) -> str:
    """Os fatos importados que mais têm a ver com o pedido, até o limite de caracteres."""
    fatos = _carregar()["fatos"]
    if not fatos:
        return ""
    alvo = {p for p in _norm(pedido).split() if len(p) >= 4}
    pontuados = []
    for i, f in enumerate(fatos):
        palavras = {p for p in _norm(f["texto"]).split() if len(p) >= 4}
        pontuados.append((-len(alvo & palavras), i, f["texto"]))
    pontuados.sort()
    linhas, usado = [], 0
    for _, _, texto in pontuados:            # primeiro os que combinam com o pedido, depois os mais antigos
        if usado + len(texto) + 3 > limite:
            break
        linhas.append("- " + texto)
        usado += len(texto) + 3
    return "\n".join(linhas)
