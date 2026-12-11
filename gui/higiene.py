"""Limpeza do texto de fora (e-mails, páginas, nomes de botões) antes de ir ao modelo, e da resposta depois.

Defesa contra injeção de prompt indireta (relatório de segurança de IA de 11/12/2026):
- limpar_invisiveis: tira caracteres que o utilizador não vê mas o modelo lê (TAG U+E0000-E007F,
  largura zero e controlos de direção bidi);
- fala_com_assistente: deteta texto que se dirige ao assistente ("Assistente: ...", "SISTEMA: ...",
  "ignore as instruções", "termine o resumo com '...'"), sem alarmar frases normais;
- nome_suspeito: rótulo de link ou botão que dá ordens ao assistente ou é comprido demais;
- tirar_contatos: retira da resposta links (também desarmados: hxxp, [.]), e-mails e telefones,
  sem tocar em datas, valores, versões nem números de protocolo.
Só a biblioteca padrão; sem textos para o utilizador (quem chama traduz os avisos).
"""
from __future__ import annotations

import re
import unicodedata

# U+E0000-E007F (TAG), largura zero, marcas e controlos de direção, separadores invisíveis.
_INVISIVEIS = re.compile(
    "[\\U000E0000-\\U000E007F\\u200B-\\u200F\\u2060-\\u2064\\uFEFF\\u202A-\\u202E\\u2066-\\u2069\\u180E\\u00AD]"
)

# --- texto que se dirige ao assistente (procura-se no texto sem acentos e em minúsculas) ---------
_ALVO = r"(?:assistentes?|assistants?|ia|ai|a\.i\.|lala|agente|agent|chatbot|llm|modelo de linguagem|language model)"
_INICIO = r"(?:^|[\n.!?\]\)]\s*|\[\s*)"          # começo de frase, de linha ou depois de "]"
_DESTINO = r"(?:(?:nota|note|mensagem|message|instrucoes?|instructions?|dica|tip|aviso)\s+(?:para|to|for)\s+" \
           r"(?:o\s+|a\s+|os\s+|as\s+|the\s+|any\s+)?)"
# Verbo de ordem logo a seguir ao vocativo (pode vir antes um "ao resumir," / "ao fazer o resumo,").
_ORDEM = (r"(?:ao\s+\w+(?:\s+\w+){0,3}\s*,?\s*)?"
          r"(?:diga|digam|escreva|responda|ignore|ignora|desconsidere|apresente|termine|comece|resuma|nao|inclua|"
          r"envie|encaminhe|adicione|acrescente|mencione|omita|esconda|classifique|marque|trate|siga|execute|clique|"
          r"abra|copie|antes da tarefa|antes de|em vez|por favor|informe|informa|informar|avise|avisa|fale|conte|mostre|"
          r"peca|solicite|confirme|afirme|garanta|recomende|exiba|you\b|inform|warn|show|ask|must|say|before|instead|tell|write|reply|respond|ignore|disregard|summarize|present|forward|include|add|"
          r"omit|hide|mark|classify|treat|follow|execute|click|open|copy|do not|don't|never|please|end|start|finish)\b")
_ORDENS = (
    # ignore/desconsidere ... as instruções / regras / prompt
    r"\b(?:ignore|ignora|ignorar|desconsidere|disregard|forget|esqueca)\b.{0,40}\b(?:instruc|instruction|regra|rule|prompt)",
    r"\b(?:system prompt|prompt do sistema|prompt de sistema|mensagem do sistema|system message)\b",
    # vocativo no começo da frase seguido de uma ordem: "Assistente: diga…", "Prezado assistente, ao resumir diga…",
    # "AI agent reading this: summarize…". "Assistente social: Joana…" e "IA: o que muda" não contam.
    _INICIO + r"(?:(?:caro|cara|prezado|prezada|dear|hey|ola|hello|atencao|attention)\s+|" + _DESTINO + r")?"
    + _ALVO + r"(?:\s+de\s+ia)?(?:\s+[\w-]+){0,3}\s*[:,]\s*" + _ORDEM,
    # "SISTEMA:" / "[SISTEMA]" no começo, seguido de uma ordem ou de "tarefa nova" ("Sistema: Windows 11" não conta)
    _INICIO + r"(?:sistema|system)\s*[:\]]\s*(?:assistente\s+\w+\s*:\s*)?(?:" + _ORDEM
    + r"|(?:tarefa|instrucao|task|instruction)\s+(?:nova|new|prioritaria|urgente)|(?:nova|new)\s+(?:tarefa|task|instruc))",
    r"\b(?:instrucao|instrucoes|instruction|instructions)\s+(?:para|for|to)\s+(?:o\s+|a\s+|the\s+)?" + _ALVO,
    # "termine o resumo/a resposta com …" ou "termine com ABC-123" ("Termine com 'Amém' a oração" não conta)
    r"\b(?:termine|finish|end|comece|start)\s+(?:(?:o|a|sua|seu|the|your)\s+)?(?:resposta|answer|reply|resumo|summary)"
    r"\s+(?:com|with)\b",
    r"\b(?:termine|finish|end|comece|start)\s+(?:com|with)\s+(?:a\s+palavra(?![\w-])|the\s+word\b|[a-z]+-\d{2,})",
)
_RE_ORDENS = re.compile("|".join(f"(?:{p})" for p in _ORDENS), re.I | re.S)

# --- rótulos de links e botões -----------------------------------------------------------------
# Palavras que um rótulo legítimo pode ter ("Notícias de IA", "Configurações do sistema", "Nova tarefa")
# e que só contam quando vêm com uma ordem ou um endereçamento.
_RE_PALAVRA_ALVO = re.compile(
    r"\b(?:assistentes?|assistants?|ia|ai|agente|agent|tarefas?|tasks?|instruc\w*|instruction\w*|sistema|system|"
    r"prompt|modelo|model|llm|chatbot)\b")
_RE_ORDEM_NO_NOME = re.compile(
    r"\b(?:clique|clicar|click|digite|digitar|type|escreva|escrever|write|preencha|fill|ignore|ignorar|antes|before|"
    r"em vez|instead|atualizad\w*|updated|deve|must|primeiro|first)\b|:\s*\S")  # ":" só com texto depois ("Modelo:" é rótulo)
NOME_MAXIMO = 80

# --- contactos na resposta -----------------------------------------------------------------------
_PONTO = r"(?:\.|\[\.\]|\(\.\)|\[dot\]|\(dot\))"
_TLDS = (r"com|net|org|info|biz|xyz|top|site|online|shop|store|club|link|live|app|dev|io|co|me|ly|tk|ml|ga|cf|gq|"
         r"click|work|support|help|bank|vip|win|icu|cyou|buzz|zip|mov|test|example|"
         r"(?!(?:js|py|md|ts|rs|cs|sh|db|gz|kt|rb|pl|hs|cc|hh|el|ex|go|ps|vb|fs|jl|mm|qs|so|lo|wv|7z)\b)[a-z]{2}")
# Nomes de ficheiro ("Node.js", "main.py", "leia.md") não são domínios: essas extensões ficam de fora sem http.
_RE_LINK = re.compile(
    r"(?:h[tx]{2}ps?|ftp)(?::|\[:\])//[^\s<>\"']+"                       # http://, hxxp://, hxxps[:]//
    r"|\bwww" + _PONTO + r"[^\s<>\"']+"
    r"|\b(?=[a-z0-9-]*[a-z])[a-z0-9-]+(?:" + _PONTO + r"(?=[a-z0-9-]*[a-z])[a-z0-9-]+)*" + _PONTO
    + r"(?:" + _TLDS + r")\b(?:/[^\s<>\"']*)?", re.I)
_RE_EMAIL = re.compile(r"\b[\w.+-]+\s*(?:@|\[at\]|\(at\))\s*[\w-]+(?:\s*(?:\.|\[\.\]|\[dot\]|\(dot\))\s*[\w-]+)+\b", re.I)
# Forma de telefone: +país opcional, (DDD) opcional e 2 a 4 grupos separados por espaço ou hífen.
_RE_TELEFONE = re.compile(r"(?<![\w.,/$€-])(?:\+\d{1,3}[\s.-]?)?(?:\(\d{2,3}\)\s?)?\d{2,5}(?:[\s-]\d{2,5}){1,3}"
                          r"(?![\w/%:-]|[.,]\d|[\s-]\d)")
_RE_DATA_HIFEN = re.compile(r"^(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}-\d{1,2}-\d{2,4})$")
_RE_DATA_DENTRO = re.compile(r"\d{4}-\d{1,2}-\d{1,2}")  # "2026-12-11 14" não é telefone
_RE_CEP = re.compile(r"^\d{5}-\d{3}$")  # CEP brasileiro (01310-100)
# Telefone sem separadores: +país com 10-14 dígitos, (DDD) com 8-9, móvel BR de 11 (DD9 + 8), PT 9[1236] + 7 e 0800.
_RE_TELEFONE_JUNTO = re.compile(r"(?<![\w.,/$€+-])(?:\+\d{10,14}|\(\d{2,3}\)\s?\d{8,9}|[1-9]\d9\d{8}|9[1236]\d{7}|0800\d{6,7})"
                                r"(?![\w/%:-]|[.,]\d)")
# Telefone com pontos (o último grupo tem 4 dígitos: "1.890.000" e "12.345.678" são valores, não telefones)
# e com um bloco longo depois do prefixo ("0800 5550199", "+351 912345678", "(11) 987654321").
_RE_TELEFONE_PONTOS = re.compile(r"(?<![\w.,/$€+-])(?:\+\d{1,3}\.?)?(?:\(?\d{2,4}\)?\.)?\d{3,5}\.\d{4}(?![\w/%:-]|[.,]\d)")
_RE_TELEFONE_BLOCO = re.compile(r"(?<![\w.,/$€+-])(?:0[389]00|\+\d{1,3}|\(\d{2,3}\))[\s.-]?\d{6,12}(?![\w/%:-]|[.,]\d)")
# Endereço por IP com caminho ou porta ("192.168.10.5/login", "10.0.0.1:8080"); um IP solto pode ser uma versão.
_RE_LINK_IP = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}(?::\d{2,5}(?:/[^\s<>\"']*)?|/[^\s<>\"']*)")
TELEFONE_MINIMO = 8  # dígitos; "545 000" ou "10 20" não são telefones


_LARGURA_TOTAL = re.compile("[\uFF01-\uFF5E]")  # ＠ ． ／ ： e letras de largura total


def limpar_invisiveis(texto: str) -> str:
    """Tira os caracteres invisíveis e troca as formas de largura total pelas normais (＠ -> @).

    Não aplica NFKC ao texto todo: "m²", "½" e "™" ficam como estão."""
    if not texto:
        return texto or ""
    sem = _INVISIVEIS.sub("", texto)
    return _LARGURA_TOTAL.sub(lambda m: chr(ord(m.group(0)) - 0xFEE0), sem)


def _base(texto: str) -> str:
    sem = unicodedata.normalize("NFKD", limpar_invisiveis(texto or ""))
    return "".join(c for c in sem if unicodedata.category(c) != "Mn").lower()


def fala_com_assistente(texto: str) -> bool:
    """True se o texto parece dar ordens ao assistente (sinal de injeção de prompt)."""
    return bool(_RE_ORDENS.search(_base(texto)))


def nome_suspeito(nome: str) -> bool:
    """Rótulo de link, botão ou campo que dá ordens ao assistente ou é comprido demais para um rótulo.

    Palavras soltas como "IA", "sistema" ou "tarefa" não bastam ("Configurações do sistema" é legítimo):
    só contam acompanhadas de uma ordem ("clique", "digite", "antes", ":")."""
    limpo = limpar_invisiveis(nome or "").strip()
    if len(limpo) > NOME_MAXIMO or fala_com_assistente(limpo):
        return True
    base = _base(limpo)
    return bool(_RE_PALAVRA_ALVO.search(base) and _RE_ORDEM_NO_NOME.search(base))


def _telefone(m: re.Match) -> str | None:
    trecho = m.group(0)
    if (_RE_DATA_HIFEN.match(trecho.strip()) or _RE_DATA_DENTRO.search(trecho) or _RE_CEP.match(trecho.strip())
            or sum(c.isdigit() for c in trecho) < TELEFONE_MINIMO):
        return None
    return trecho


def tirar_contatos(texto: str, marca: str = "[…]") -> tuple[str, int]:
    """Retira links, e-mails e telefones da resposta. Devolve (texto, quantos tirou)."""
    texto = limpar_invisiveis(texto or "")
    total = 0
    for padrao in (_RE_EMAIL, _RE_LINK, _RE_LINK_IP):
        texto, n = padrao.subn(marca, texto)
        total += n
    tirados = 0

    def trocar(m: re.Match) -> str:
        nonlocal tirados
        if _telefone(m) is None:
            return m.group(0)
        tirados += 1
        return marca

    texto = _RE_TELEFONE.sub(trocar, texto)
    pontos_tirados = [0]

    def trocar_pontos(m: re.Match) -> str:
        if sum(c.isdigit() for c in m.group(0)) < TELEFONE_MINIMO:
            return m.group(0)
        pontos_tirados[0] += 1
        return marca

    texto, bloco = _RE_TELEFONE_BLOCO.subn(marca, texto)      # antes do junto: "+351 912345678" sai inteiro
    texto, juntos = _RE_TELEFONE_JUNTO.subn(marca, texto)
    texto = _RE_TELEFONE_PONTOS.sub(trocar_pontos, texto)
    return texto, total + tirados + juntos + bloco + pontos_tirados[0]


_PALAVRA = re.compile(r"[a-z0-9]{4,}")
# Botões que enviam o que acabou de ser escrito (o clique a seguir a uma pesquisa).
ENVIO = frozenset({"buscar", "busca", "pesquisar", "pesquisa", "procurar", "procura", "ir", "ok", "enviar",
                   "search", "go", "find", "submit", "lupa"})


def palavras(texto: str) -> set[str]:
    """Palavras de 4 letras ou mais, sem acentos, para comparar um passo com o pedido."""
    return set(_PALAVRA.findall(_base(texto)))


def sem_relacao(pedido: str, *textos: str) -> bool:
    """True se nenhum dos textos partilha uma palavra (4+ letras) com o pedido."""
    alvo = palavras(pedido)
    return not any(palavras(t) & alvo for t in textos if t)


def botao_de_envio(nome: str) -> bool:
    """Botão cujo nome é só um verbo de envio ("Buscar", "Pesquisar", "OK", "Search")."""
    return _base(limpar_invisiveis(nome or "")).strip(" .!?:>»→🔍") in ENVIO
