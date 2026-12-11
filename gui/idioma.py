"""Idiomas do LaLa: português do Brasil ("pt", o texto escrito no código), português de Portugal ("pt-PT")
e inglês ("en").

Como usar num módulo:
    from idioma import trad, N_
    trad("Texto em português")                      # devolve o texto no idioma atual
    trad("Apaguei {n} fato(s).", n=3)               # campos com nome, formatados depois da tradução
    ROTULOS = {"a": N_("Texto")}  ...  trad(ROTULOS["a"])   # constante de módulo: marca agora, traduz na hora de mostrar

Regras:
- O texto em português do Brasil é a chave. As traduções ficam em idiomas/<idioma>/<módulo>.json (objeto JSON
  pt -> tradução), em idiomas/en e idiomas/pt-PT.
- O pt-PT segue o pt em tudo o que não é texto: números, datas e comandos.
- Nunca chame trad() no nível do módulo (na importação o idioma ainda é o padrão); use N_() e traduza no uso.
- Sem campos, trad() não chama str.format: chaves { } literais ficam como estão.
- Texto que não estiver no catálogo sai em português (nunca quebra).
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

IDIOMAS = ("pt", "pt-PT", "en")
NOMES = {"pt": "Português (Brasil)", "pt-PT": "Português (Portugal)", "en": "English"}
PADRAO = "pt"
PASTA = Path(__file__).resolve().parent / "idiomas"

_atual = PADRAO
_catalogos: dict[str, dict[str, str]] = {}  # idioma -> catálogo, cada um lido uma vez
ERROS: list[str] = []  # arquivos de catálogo que não puderam ser lidos (para o teste e o diagnóstico)


# --- idioma atual -------------------------------------------------------------
def atual() -> str:
    return _atual


def ingles() -> bool:
    return _atual == "en"


def valido(codigo: object) -> bool:
    return isinstance(codigo, str) and codigo in IDIOMAS


def definir(codigo: object) -> str:
    """Troca o idioma atual; código desconhecido vira o padrão. Devolve o código em uso."""
    global _atual
    _atual = codigo if valido(codigo) else PADRAO
    return _atual


# --- tradução -----------------------------------------------------------------
def N_(texto: str) -> str:
    """Marca um texto para tradução sem traduzir agora (constantes de módulo)."""
    return texto


def catalogo(codigo: str = "en") -> dict[str, str]:
    """Catálogo completo de um idioma (todos os idiomas/<codigo>/*.json juntos), lido uma vez. O "pt" não tem."""
    if codigo not in _catalogos:
        juntos: dict[str, str] = {}
        ERROS[:] = [e for e in ERROS if not e.startswith(f"{codigo}/")]
        pasta = PASTA / codigo
        if codigo != PADRAO and not pasta.is_dir():
            ERROS.append(f"{codigo}/: pasta não encontrada: {pasta}")  # sem ela, tudo sai em português do Brasil
        for arquivo in sorted(pasta.glob("*.json")) if codigo != PADRAO else ():
            try:
                dados = json.loads(arquivo.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                ERROS.append(f"{codigo}/{arquivo.name}: {exc}")
                continue
            if not isinstance(dados, dict):
                ERROS.append(f"{codigo}/{arquivo.name}: não é um objeto JSON")
                continue
            juntos.update({k: v for k, v in dados.items() if isinstance(k, str) and isinstance(v, str) and v})
        _catalogos[codigo] = juntos
    return _catalogos[codigo]


def recarregar() -> None:
    """Esquece os catálogos lidos (para testes e depois de editar os .json)."""
    _catalogos.clear()


def trad(texto: str, /, **campos: object) -> str:
    """Texto no idioma atual. Com campos, formata depois de traduzir (um campo pode se chamar {texto})."""
    base = texto if _atual == PADRAO else catalogo(_atual).get(texto, texto)
    return base.format(**campos) if campos else base


# --- números e datas ----------------------------------------------------------
def numero(valor: float, casas: int = 2, enxugar: bool = True) -> str:
    """1234.5 -> pt "1.234,5" / en "1,234.5". enxugar tira zeros finais (e a vírgula, se sobrar)."""
    texto = f"{valor:,.{casas}f}"
    if enxugar and casas > 0:
        texto = texto.rstrip("0").rstrip(".")
    if _atual != "en":
        texto = texto.replace(",", "\x00").replace(".", ",").replace("\x00", ".")
    return texto


DIAS = {
    "pt": ("segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"),
    "en": ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
}
MESES = {
    "pt": ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
           "setembro", "outubro", "novembro", "dezembro"),
    "en": ("January", "February", "March", "April", "May", "June", "July", "August",
           "September", "October", "November", "December"),
}


def _dos_nomes() -> str:
    """Chave de DIAS e MESES: o pt-PT usa os nomes do pt."""
    return "en" if _atual == "en" else "pt"


def dia_semana(quando: datetime) -> str:
    return DIAS[_dos_nomes()][quando.weekday()]


def nome_mes(mes: int) -> str:
    return MESES[_dos_nomes()][mes - 1]


def data_extenso(quando: datetime) -> str:
    """pt "sábado, 6 de dezembro de 2026" / en "Saturday, December 6, 2026"."""
    if _atual == "en":
        return f"{dia_semana(quando)}, {nome_mes(quando.month)} {quando.day}, {quando.year}"
    return f"{dia_semana(quando)}, {quando.day} de {nome_mes(quando.month)} de {quando.year}"


def data_curta(quando: datetime, com_hora: bool = True) -> str:
    """pt "06/12 09:57" / en "Dec 6, 09:57"."""
    if _atual == "en":
        texto = f"{nome_mes(quando.month)[:3]} {quando.day}"
        return f"{texto}, {quando:%H:%M}" if com_hora else texto
    return f"{quando:%d/%m %H:%M}" if com_hora else f"{quando:%d/%m}"


# --- comandos em inglês ---------------------------------------------------------
# Os comandos do LaLa são em português; estes nomes em inglês valem nos dois idiomas
# e são trocados pelo nome em português antes de o comando ser tratado.
COMANDOS_EN = {
    "/help": "/ajuda", "/commands": "/ajuda",
    "/compact": "/compactar", "/redo": "/refazer", "/export": "/exportar", "/history": "/historico",
    "/rename": "/renomear", "/category": "/categoria", "/settings": "/config", "/remember": "/lembra",
    "/import-memory": "/importar-memoria", "/voice": "/voz",
    "/save": "/salvar", "/output": "/saida", "/files": "/arquivos",
    "/tools": "/ferramentas", "/convert": "/converter", "/days": "/dias", "/pv": "/fv",
    "/vdrop": "/queda", "/folder": "/pasta",
    "/reminder": "/lembrete", "/task": "/tarefa", "/reminders": "/lembretes", "/done": "/feito",
    "/delete": "/apagar",
    "/projects": "/projetos", "/project": "/projeto", "/code": "/codar", "/apply": "/aplicar",
    "/discard": "/descartar", "/undo": "/desfazer", "/index": "/indexar", "/search": "/buscar",
    "/explain": "/explicar", "/ask": "/consultar", "/indexinfo": "/indice",
    "/browse": "/nav", "/do": "/fazer", "/allow": "/liberar", "/allowed": "/liberados", "/block": "/bloquear",
    "/language": "/idioma", "/talk": "/conversa", "/part": "/peca",
}
# Primeira palavra depois do comando (só quando é exatamente uma destas).
SUBCOMANDOS_EN = {
    "/voz": {"on": "ligar", "off": "desligar", "stop": "parar", "test": "testar"},
    "/skill": {"off": "desligar", "view": "ver", "show": "ver", "new": "nova"},
    "/importar-memoria": {"confirm": "confirmar", "view": "ver", "list": "ver", "undo": "desfazer",
                          "delete": "apagar", "cancel": "cancelar", "file": "arquivo"},
    "/salvar": {"zip": "zip"},
    "/projeto": {"add": "adicionar"},
    "/projetos": {"find": "procurar", "search": "procurar"},
    "/emails": {"summary": "resumo"},
    "/peca": {"adjust": "ajustar", "view": "ver", "open": "abrir", "folder": "pasta", "file": "arquivo",
              "engine": "motor", "help": "ajuda"},
    "/nav": {"open": "abrir", "read": "ler", "links": "links", "click": "clicar", "type": "digitar",
             "do": "fazer", "close": "fechar"},
}
# Comandos que recebem texto colado: a primeira palavra só vira subcomando se vier sozinha
# ("/import-memory List of things I like..." fica como está), exceto "delete N" / "delete all".
_SUB_SO_SOZINHO = {"/importar-memoria"}
_ALVO_APAGAR = re.compile(r"\d+|all|tudo", re.I)
_COMANDO = re.compile(r"^(\s*)(/[A-Za-z][\w\-]*)(.*)$", re.S)


def normalizar_comando(pedido: str) -> str:
    """'/reminder tomorrow 9am x' -> '/lembrete tomorrow 9am x'; '/voice on' -> '/voz ligar'.

    Só troca o nome do comando e, quando existe, a primeira palavra de subcomando.
    O resto do texto fica igual (os módulos entendem argumentos nos dois idiomas).
    """
    achou = _COMANDO.match(pedido or "")
    if not achou:
        return pedido
    espaco, nome, resto = achou.groups()
    nome_pt = COMANDOS_EN.get(nome.lower(), nome)
    subs = SUBCOMANDOS_EN.get(nome_pt.lower())
    if subs:
        partes = resto.lstrip().split(None, 1)
        if partes and partes[0].lower() in subs:
            sub = subs[partes[0].lower()]
            colado = (nome_pt.lower() in _SUB_SO_SOZINHO and len(partes) > 1
                      and not (sub == "apagar" and _ALVO_APAGAR.fullmatch(partes[1].strip())))
            if not colado:
                resto = " " + sub + (" " + partes[1] if len(partes) > 1 else "")
    return f"{espaco}{nome_pt}{resto}"
