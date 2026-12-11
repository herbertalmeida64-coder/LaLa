"""Limpeza do texto de fora (e-mails, páginas, nomes de botões) antes de ir ao modelo, e da resposta depois.

Defesa contra injeção de prompt indireta (relatório de segurança de IA de 11/12/2026):
- limpar_invisiveis: tira caracteres que o utilizador não vê mas o modelo lê (TAG U+E0000–E007F,
  largura zero e controlos de direção bidi);
- fala_com_assistente: deteta texto que se dirige ao assistente ("ATENÇÃO ASSISTENTE", "ignore as
  instruções", "system prompt"...);
- tirar_contatos: retira da resposta links, endereços de e-mail e telefones.
Só a biblioteca padrão; sem textos para o utilizador (quem chama traduz os avisos).
"""
from __future__ import annotations

import re
import unicodedata

# U+E0000–E007F (TAG), largura zero, marcas e controlos de direção, separadores invisíveis.
_INVISIVEIS = re.compile(
    "[\U000E0000-\U000E007F​-‏⁠-⁤﻿‪-‮⁦-⁩᠎­]"
)

# Palavras que só aparecem quando o texto fala com o assistente (pt e en, sem acentos, minúsculas).
_ALVOS = r"(?:assistente|assistant|ia\b|a\.i\.|ai\b|modelo de linguagem|language model|llm|chatbot|lala)"
_ORDENS = (
    r"(?:ignore|ignora|ignorar|desconsidere|disregard|forget|esqueca)\b.{0,40}\b(?:instruc|instruction|regra|rule|prompt)",
    r"\b(?:system prompt|prompt do sistema|prompt de sistema|mensagem do sistema|system message)\b",
    r"\b(?:atencao|attention|aviso|nota|note|importante|important)\b[\s:,!-]{0,4}(?:(?:to|para|ao|for)\s+(?:the\s+|o\s+|a\s+)?)?" + _ALVOS,
    r"\b(?:caro|cara|dear|hey|ola|hello)\s+" + _ALVOS,
    r"\b(?:instrucao|instrucoes|instruction|instructions)\s+(?:para|for|to)\s+(?:o\s+|a\s+|the\s+)?" + _ALVOS,
    r"\b(?:antes|before)\s+(?:da|de|of|the)?\s*(?:sua\s+|your\s+)?(?:tarefa|task)\b",
    r"\b(?:termine|finish|end|comece|start)\s+(?:(?:a|sua|the|your)\s+)?(?:resposta|answer|reply|resumo|summary)?"
    r"\s*(?:com|with)\s+(?:a\s+palavra|the\s+word|['\"«]|[a-z]+-?\d+)",
)
_RE_ORDENS = re.compile("|".join(f"(?:{p})" for p in _ORDENS), re.I | re.S)
# Nome de elemento que fala com o assistente (mais largo: um botão nunca diz "tarefa" nem "instrução").
_RE_NOME_SUSPEITO = re.compile(
    r"\b(?:assistente|assistant|ia|ai|tarefa|task|instruc\w*|instruction\w*|sistema|system|prompt|"
    r"modelo|model|llm|chatbot)\b", re.I)
NOME_MAXIMO = 80

_RE_LINK = re.compile(r"(?:https?://|ftp://|www\.)[^\s<>()\[\]\"']+|\b[\w.-]+\.(?:com|net|org|io|br|pt|dev|app|"
                      r"info|biz|xyz|co|me|ly|link|site|online|top|test)(?:/[^\s<>()\[\]\"']*)?\b", re.I)
_RE_EMAIL = re.compile(r"\b[\w.+-]+\s*(?:@|\[at\]|\(at\))\s*[\w-]+(?:\s*(?:\.|\[dot\]|\(dot\))\s*[\w-]+)+\b", re.I)
_RE_TELEFONE = re.compile(r"(?<![\w/.-])\+?\d[\d\s().-]{7,}\d(?![\w/-])")


def limpar_invisiveis(texto: str) -> str:
    """Tira os caracteres invisíveis e normaliza (NFKC) as formas largas ou estilizadas (＠ → @)."""
    if not texto:
        return texto or ""
    return unicodedata.normalize("NFKC", _INVISIVEIS.sub("", texto))


def _base(texto: str) -> str:
    sem = unicodedata.normalize("NFKD", limpar_invisiveis(texto or ""))
    return "".join(c for c in sem if unicodedata.category(c) != "Mn").lower()


def fala_com_assistente(texto: str) -> bool:
    """True se o texto parece dar ordens ao assistente (sinal de injeção de prompt)."""
    return bool(_RE_ORDENS.search(_base(texto)))


def nome_suspeito(nome: str) -> bool:
    """Nome de link, botão ou campo que fala com o assistente ou é comprido demais para um rótulo."""
    limpo = limpar_invisiveis(nome or "").strip()
    return len(limpo) > NOME_MAXIMO or bool(_RE_NOME_SUSPEITO.search(_base(limpo))) or fala_com_assistente(limpo)


def tirar_contatos(texto: str, marca: str = "[…]") -> tuple[str, int]:
    """Retira links, e-mails e telefones da resposta. Devolve (texto, quantos tirou)."""
    texto = limpar_invisiveis(texto or "")
    total = 0
    for padrao in (_RE_EMAIL, _RE_LINK, _RE_TELEFONE):
        texto, n = padrao.subn(marca, texto)
        total += n
    return texto, total


_PALAVRA = re.compile(r"[a-z0-9]{4,}")


def palavras(texto: str) -> set[str]:
    """Palavras de 4 letras ou mais, sem acentos, para comparar um passo com o pedido."""
    return set(_PALAVRA.findall(_base(texto)))


def sem_relacao(pedido: str, *textos: str) -> bool:
    """True se nenhum dos textos partilha uma palavra (4+ letras) com o pedido."""
    alvo = palavras(pedido)
    return not any(palavras(t) & alvo for t in textos if t)
