"""Biblioteca de ferramentas do LaLa: cálculos e utilitários resolvidos pelo sistema, sem o modelo.

Cada ferramenta é um comando com resultado exato (o modelo de linguagem erra contas; o sistema não).
Só biblioteca padrão do Python, sem rede e sem executar nada. As que leem arquivos só entram nas
pastas dos projetos e na pasta de saída.

Idiomas: os textos passam por trad()/N_() (traduções em idiomas/en/ferramentas.json). Os argumentos
valem nos dois idiomas ("15% de 380" e "15% of 380", "em MJ" e "to MJ", "hoje" e "today"...).
Em inglês os números saem com vírgula de milhar e ponto decimal, e as datas com barra são mês/dia/ano.
"""
from __future__ import annotations

import ast
import base64
import hashlib
import json
import math
import operator
import os
import re
import unicodedata
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

import idioma
from idioma import N_, trad


def _sem_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")


def _num(valor: float, casas: int = 4) -> str:
    """Número sem zeros sobrando, no formato do idioma atual (pt 1.234,5 / en 1,234.5)."""
    if isinstance(valor, int) or (isinstance(valor, float) and valor.is_integer() and abs(valor) < 1e15):
        texto = f"{int(valor):,}"
    elif valor != 0 and (abs(valor) >= 1e15 or abs(valor) < 10 ** -casas):
        texto = f"{valor:.6g}"
    else:
        texto = f"{valor:,.{casas}f}"
        if casas > 0:  # sem casas decimais não há zero sobrando: 670 continua 670 (antes virava 67)
            texto = texto.rstrip("0").rstrip(".")
    if idioma.ingles():
        return texto
    return texto.replace(",", "§").replace(".", ",").replace("§", ".")


# Em inglês, 1,250 e 1,250.5 têm vírgula de milhar (o primeiro grupo não começa com zero: 0,780 segue decimal).
_MILHAR_EN = re.compile(r"-?[1-9]\d{0,2}(?:,\d{3})+(?:\.\d+)?")


def _ler_numero(texto: str) -> float:
    t = texto.strip().replace(" ", "")
    if idioma.ingles() and _MILHAR_EN.fullmatch(t):
        return float(t.replace(",", ""))
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    return float(t)


def _pares(texto: str) -> tuple[dict[str, float], list[str]]:
    """Lê 'voc=49,5 vmax=1100 cobre' -> ({'voc': 49.5, 'vmax': 1100.0}, ['cobre'])."""
    valores: dict[str, float] = {}
    soltas: list[str] = []
    for pedaco in re.split(r"[\s;]+", texto.strip()):
        if not pedaco:
            continue
        m = re.fullmatch(r"([A-Za-zçãéíóúâêô_%]+)\s*[=:]\s*(-?[\d.,]+)[A-Za-z%°²³/]*", pedaco)
        if m:
            try:
                valores[_sem_acentos(m.group(1))] = _ler_numero(m.group(2))
                continue
            except ValueError:
                pass
        soltas.append(_sem_acentos(pedaco))
    return valores, soltas


def _com_apelidos(valores: dict[str, float], apelidos: dict[str, str]) -> dict[str, float]:
    """Cópia de valores em que as chaves em inglês também valem pela chave em português (a portuguesa vence)."""
    novo = dict(valores)
    for ingles, portugues in apelidos.items():
        if ingles in valores and portugues not in valores:
            novo[portugues] = valores[ingles]
    return novo


# ---------------------------------------------------------------- calculadora
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow,
        ast.USub: operator.neg, ast.UAdd: operator.pos}
_FUNCOES = {"raiz": math.sqrt, "sqrt": math.sqrt, "sen": lambda g: math.sin(math.radians(g)),
            "sin": lambda g: math.sin(math.radians(g)), "cos": lambda g: math.cos(math.radians(g)),
            "tan": lambda g: math.tan(math.radians(g)), "tg": lambda g: math.tan(math.radians(g)),
            "asen": lambda x: math.degrees(math.asin(x)), "asin": lambda x: math.degrees(math.asin(x)),
            "acos": lambda x: math.degrees(math.acos(x)),
            "atan": lambda x: math.degrees(math.atan(x)), "log": math.log10, "ln": math.log, "exp": math.exp,
            "abs": abs, "arred": round, "round": round, "min": min, "max": max, "teto": math.ceil, "piso": math.floor,
            "ceil": math.ceil, "floor": math.floor}
_CONSTANTES = {"pi": math.pi, "e": math.e}
# Só em inglês: 1.250,50 (formato brasileiro completo) e 1,250.50 viram 1250.50; o ponto sozinho é decimal.
_NUMERO_PT_COMPLETO = re.compile(r"(?<![\d.,])([1-9]\d{0,2}(?:\.\d{3})+,\d+)(?![\d.,])")
_NUMERO_EN_MILHAR = re.compile(r"(?<![\d.,])([1-9]\d{0,2}(?:,\d{3})+(?:\.\d+)?)(?![\d,])")


def _avaliar(no):
    if isinstance(no, ast.Expression):
        return _avaliar(no.body)
    if isinstance(no, ast.Constant) and isinstance(no.value, (int, float)) and not isinstance(no.value, bool):
        return no.value
    if isinstance(no, ast.BinOp) and type(no.op) in _OPS:
        a, b = _avaliar(no.left), _avaliar(no.right)
        if isinstance(no.op, ast.Pow) and (abs(b) > 300 or abs(a) > 1e100):
            raise ValueError(trad("potência grande demais"))
        return _OPS[type(no.op)](a, b)
    if isinstance(no, ast.UnaryOp) and type(no.op) in _OPS:
        return _OPS[type(no.op)](_avaliar(no.operand))
    if isinstance(no, ast.Name) and no.id in _CONSTANTES:
        return _CONSTANTES[no.id]
    if isinstance(no, ast.Call) and isinstance(no.func, ast.Name) and no.func.id in _FUNCOES and not no.keywords:
        return _FUNCOES[no.func.id](*[_avaliar(a) for a in no.args])
    raise ValueError(trad("só aceito números, + - * / ^ %, parênteses e as funções da ajuda"))


def calcular(expressao: str) -> float:
    e = _sem_acentos(expressao).strip().rstrip("=").strip()
    e = e.replace("×", "*").replace("÷", "/").replace("^", "**").replace("−", "-")
    e = re.sub(r"(\d)\s*x\s*(\d)", r"\1*\2", e)
    if idioma.ingles():
        e = _NUMERO_PT_COMPLETO.sub(lambda m: m.group(1).replace(".", "").replace(",", "."), e)
        e = _NUMERO_EN_MILHAR.sub(lambda m: m.group(1).replace(",", ""), e)
    else:
        e = re.sub(r"(\d)\.(?=\d{3}(?:\D|$))", r"\1", e)      # 1.500 -> 1500 (milhar)
    e = re.sub(r"(\d),(\d)", r"\1.\2", e).replace(";", ",")    # 3,5 -> 3.5 ; separa argumentos
    e = re.sub(r"([\d.]+)\s*%\s*(?:de|of)\s*", r"(\1/100)*", e)  # 15% de 200 / 15% of 200
    e = re.sub(r"([\d.]+)\s*%", r"(\1/100)", e)
    if len(e) > 300:
        raise ValueError(trad("expressão longa demais"))
    return _avaliar(ast.parse(e, mode="eval"))


def t_calc(arg: str) -> str:
    if not arg:
        return trad("**Calculadora** — `/calc 1.250,50 * 12`, `/calc 15% de 380`, `/calc raiz(2) * 220`, `/calc (3+4)^2`\n\n"
                    "Funções: raiz, sen, cos, tan (em graus), asen, acos, atan, log, ln, exp, abs, arred, min, max, teto, piso; "
                    "constantes pi e e. Vírgula é decimal; separe argumentos com ponto e vírgula: `max(3; 7)`.")
    try:
        r = calcular(arg)
    except ZeroDivisionError:
        return trad("Divisão por zero.")
    except (ValueError, SyntaxError, TypeError, OverflowError) as exc:
        motivo = str(exc) if isinstance(exc, ValueError) else trad("expressão inválida")
        return trad("Não consegui calcular `{arg}`: {motivo}. Veja `/calc`.", arg=arg, motivo=motivo)
    return f"`{arg.strip()}` = **{_num(r, 6)}**"


# ---------------------------------------------------------------- conversor
# Os nomes dos grupos são chaves internas e também aparecem na resposta (traduzidos com trad()).
_UNIDADES = {
    N_("comprimento"): {"mm": 0.001, "cm": 0.01, "m": 1, "km": 1000, "pol": 0.0254, "in": 0.0254, "pe": 0.3048,
                        "ft": 0.3048, "jarda": 0.9144, "yd": 0.9144, "mi": 1609.344, "milha": 1609.344},
    N_("massa"): {"mg": 1e-6, "g": 0.001, "kg": 1, "t": 1000, "lb": 0.45359237, "oz": 0.028349523125, "arroba": 15},
    N_("área"): {"mm2": 1e-6, "cm2": 1e-4, "m2": 1, "km2": 1e6, "ha": 1e4, "alqueire": 24200, "acre": 4046.8564224,
                 "ft2": 0.09290304},
    N_("volume"): {"ml": 1e-6, "l": 0.001, "m3": 1, "cm3": 1e-6, "gal": 0.003785411784, "ft3": 0.028316846592},
    N_("energia"): {"j": 1, "kj": 1000, "mj": 1e6, "wh": 3600, "kwh": 3.6e6, "mwh": 3.6e9, "gwh": 3.6e12, "cal": 4.184,
                    "kcal": 4184, "btu": 1055.05585262},
    N_("potência"): {"w": 1, "kw": 1000, "mw": 1e6, "cv": 735.49875, "hp": 745.699872, "btu/h": 0.29307107},
    N_("pressão"): {"pa": 1, "kpa": 1000, "mpa": 1e6, "bar": 1e5, "mbar": 100, "psi": 6894.757293168, "atm": 101325,
                    "mca": 9806.65, "kgf/cm2": 98066.5, "mmhg": 133.322387415},
    N_("velocidade"): {"m/s": 1, "km/h": 1 / 3.6, "mph": 0.44704, "no": 0.514444},
    N_("tempo"): {"s": 1, "min": 60, "h": 3600, "dia": 86400, "semana": 604800},
    N_("dados"): {"b": 1, "kb": 1024, "mb": 1024 ** 2, "gb": 1024 ** 3, "tb": 1024 ** 4},
    N_("ângulo"): {"grau": 1, "rad": 180 / math.pi, "grado": 0.9},
}
_APELIDOS = {"metros": "m", "metro": "m", "quilometros": "km", "quilometro": "km", "polegada": "pol", "polegadas": "pol",
             "pes": "pe", "milhas": "mi", "quilos": "kg", "quilo": "kg", "gramas": "g", "grama": "g", "toneladas": "t",
             "tonelada": "t", "libras": "lb", "libra": "lb", "litros": "l", "litro": "l", "hectare": "ha", "hectares": "ha",
             "m²": "m2", "m³": "m3", "cm²": "cm2", "mm²": "mm2", "km²": "km2", "horas": "h", "hora": "h", "minutos": "min",
             "minuto": "min", "segundos": "s", "segundo": "s", "dias": "dia", "semanas": "semana", "graus": "grau",
             "kmh": "km/h", "celsius": "c", "fahrenheit": "f", "kelvin": "k", "°c": "c", "°f": "f", "ºc": "c", "ºf": "f",
             # nomes em inglês (valem nos dois idiomas)
             "meter": "m", "meters": "m", "metre": "m", "metres": "m", "millimeter": "mm", "millimeters": "mm",
             "millimetre": "mm", "millimetres": "mm", "centimeter": "cm", "centimeters": "cm", "centimetre": "cm",
             "centimetres": "cm", "kilometer": "km", "kilometers": "km", "kilometre": "km", "kilometres": "km",
             "inch": "in", "inches": "in", "foot": "ft", "feet": "ft", "yard": "yd", "yards": "yd", "mile": "mi",
             "miles": "mi", "kilo": "kg", "kilos": "kg", "kilogram": "kg", "kilograms": "kg", "gram": "g",
             "grams": "g", "milligram": "mg", "milligrams": "mg", "ton": "t", "tons": "t", "tonne": "t", "tonnes": "t",
             "pound": "lb", "pounds": "lb", "lbs": "lb", "ounce": "oz", "ounces": "oz", "liter": "l", "liters": "l",
             "litre": "l", "litres": "l", "milliliter": "ml", "milliliters": "ml", "millilitre": "ml",
             "millilitres": "ml", "gallon": "gal", "gallons": "gal", "acres": "acre", "hour": "h", "hours": "h",
             "hr": "h", "hrs": "h", "minute": "min", "minutes": "min", "second": "s", "seconds": "s", "sec": "s",
             "day": "dia", "days": "dia", "week": "semana", "weeks": "semana", "degree": "grau", "degrees": "grau",
             "deg": "grau", "gradian": "grado", "gradians": "grado", "grad": "grado", "knot": "no", "knots": "no",
             "kn": "no", "mh2o": "mca", "watt": "w", "watts": "w", "joule": "j", "joules": "j", "byte": "b",
             "bytes": "b"}
# Unidades na lista de ajuda em inglês: "" esconde a que já aparece pelo nome inglês (pol = in, pe = ft...).
_UNIDADE_EN = {"pol": "", "pe": "", "jarda": "", "milha": "", "dia": "day", "semana": "week", "grau": "deg",
               "grado": "grad", "no": "kn", "mca": "mh2o"}


def _unidade(texto: str) -> str:
    u = texto.strip().lower().replace(" ", "")
    return _APELIDOS.get(u) or _APELIDOS.get(_sem_acentos(u)) or _sem_acentos(u)


def _lista_unidades() -> str:
    linhas = []
    for grupo, tabela in _UNIDADES.items():
        nomes = [_UNIDADE_EN.get(u, u) for u in tabela] if idioma.ingles() else list(tabela)
        linhas.append(f"- {trad(grupo)}: {', '.join(n for n in nomes if n)}")
    linhas.append(f"- {trad('temperatura')}: C, F, K")
    return "\n".join(linhas)


def t_converter(arg: str) -> str:
    if not arg:
        return (trad("**Conversor de unidades** — `/converter 12 kWh em MJ`, `/converter 3,5 pol em mm`, "
                     "`/converter 30 C em F`\n\n") + _lista_unidades())
    m = re.fullmatch(r"\s*(-?[\d.,]+)\s*(\S+?)\s+(?:em|para|p/|to|in|into|->|=)\s+(\S+)\s*", arg, re.I)
    if not m:
        return trad("Escreva assim: `/converter 12 kWh em MJ`.")
    try:
        valor = _ler_numero(m.group(1))
    except ValueError:
        return trad("Não entendi o número.")
    de, para = _unidade(m.group(2)), _unidade(m.group(3))
    if {de, para} <= {"c", "f", "k"}:
        kelvin = {"c": valor + 273.15, "f": (valor - 32) * 5 / 9 + 273.15, "k": valor}[de]
        r = {"c": kelvin - 273.15, "f": (kelvin - 273.15) * 9 / 5 + 32, "k": kelvin}[para]
        return f"{_num(valor)} °{de.upper()} = **{_num(r, 2)} °{para.upper()}**".replace("°K", "K")
    for grupo, tabela in _UNIDADES.items():
        if de in tabela and para in tabela:
            r = valor * tabela[de] / tabela[para]
            return f"{_num(valor)} {m.group(2)} = **{_num(r, 6)} {m.group(3)}** ({trad(grupo)})"
    return trad("Não sei converter `{de}` em `{para}` (ou não são do mesmo tipo). Veja as unidades com `/converter`.",
                de=m.group(2), para=m.group(3))


# ---------------------------------------------------------------- datas
def _data(texto: str) -> date:
    t = _sem_acentos(texto.strip())
    if t in ("hoje", "agora", "today", "now"):
        return date.today()
    if t in ("amanha", "tomorrow"):
        return date.today() + timedelta(days=1)
    if t in ("ontem", "yesterday"):
        return date.today() - timedelta(days=1)
    m = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{2,4}))?", t)
    if m:
        ano = int(m.group(3) or date.today().year)
        dia, mes = int(m.group(1)), int(m.group(2))
        if idioma.ingles() and dia <= 12:   # em inglês é mês/dia/ano; 25/12 (primeiro número > 12) segue dia/mês
            dia, mes = mes, dia
        return date(ano + 2000 if ano < 100 else ano, mes, dia)
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", t)
    if m:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    raise ValueError(texto)


def _data_txt(d: date) -> str:
    """pt 01/02/2027; en February 1, 2027 (por extenso, sem a dúvida entre dia/mês e mês/dia)."""
    if idioma.ingles():
        return f"{idioma.nome_mes(d.month)} {d.day}, {d.year}"
    return f"{d:%d/%m/%Y}"


def t_dias(arg: str) -> str:
    if not arg:
        return trad("**Datas** — `/dias 01/02/2027 a 15/03/2027` (intervalo), `/dias hoje + 45` (soma dias), "
                    "`/dias 10/01/2027 - 30`, `/dias 25/12/2027` (dia da semana e quanto falta).")
    try:
        m = re.fullmatch(r"(?:(?:between|from)\s+)?(.+?)\s+(?:a|ate|até|e|to|until|through|and)\s+(.+)", arg.strip(), re.I)
        if m:
            a, b = _data(m.group(1)), _data(m.group(2))
            dias = (b - a).days
            uteis = sum(1 for i in range(min(abs(dias), 36600)) if (min(a, b) + timedelta(days=i)).weekday() < 5)
            return trad("De {inicio} a {fim}: **{dias} dias** ({semanas} semanas), "
                        "{uteis} de segunda a sexta (sem descontar feriados).",
                        inicio=_data_txt(a), fim=_data_txt(b), dias=_num(dias), semanas=_num(abs(dias) / 7, 1),
                        uteis=_num(uteis))
        m = re.fullmatch(r"(.+?)\s*([+-])\s*(\d{1,5})\s*(dias?|semanas?|days?|weeks?|d|s|w)?", arg.strip(), re.I)
        if m:
            semanas = (m.group(4) or "d").lower().startswith(("s", "w"))
            n = int(m.group(3)) * (7 if semanas else 1)
            r = _data(m.group(1)) + timedelta(days=n if m.group(2) == "+" else -n)
            return f"**{_data_txt(r)}**, {idioma.dia_semana(r)}."
        d = _data(arg)
        falta = (d - date.today()).days
        if falta == 0:
            quando = trad("é hoje")
        elif abs(falta) == 1 and idioma.ingles():   # evita "1 days"; o português segue "faltam 1 dias" como sempre
            quando = trad("é amanhã") if falta > 0 else trad("foi ontem")
        elif falta > 0:
            quando = trad("faltam {n} dias", n=_num(falta))
        else:
            quando = trad("foi há {n} dias", n=_num(-falta))
        return trad("{data} é **{dia}**; {quando}.", data=_data_txt(d), dia=idioma.dia_semana(d), quando=quando)
    except (ValueError, OverflowError):
        return trad("Não entendi a data. Use dia/mês/ano, por exemplo `/dias 01/02/2027 a 15/03/2027`.")


# ---------------------------------------------------------------- texto e dados
def t_contar(arg: str) -> str:
    if not arg:
        return trad("**Contar texto** — `/contar <texto>`: caracteres, palavras, linhas e tempo de leitura.")
    palavras = len(re.findall(r"\w+", arg))
    sem_espacos = len("".join(arg.split()))
    return trad("**{caracteres} caracteres** ({sem_espacos} sem espaços), **{palavras} palavras**, "
                "{linhas} linha(s); leitura em voz alta: cerca de {minutos} min.",
                caracteres=_num(len(arg)), sem_espacos=_num(sem_espacos), palavras=_num(palavras),
                linhas=_num(arg.count(chr(10)) + 1), minutos=_num(max(1, round(palavras / 150))))


def t_json(arg: str) -> str:
    if not arg:
        return trad("**JSON** — `/json {\"a\":1,\"b\":[1,2]}`: confere se é válido e mostra formatado.")
    try:
        dados = json.loads(arg)
    except ValueError as exc:
        return trad("JSON inválido: {erro}", erro=exc)
    return trad("JSON válido.") + "\n\n```json\n" + json.dumps(dados, ensure_ascii=False, indent=2)[:6000] + "\n```"


def t_base64(arg: str) -> str:
    if not arg:
        return trad("**Base64** — `/base64 texto` codifica; `/base64 decodificar dGV4dG8=` decodifica.")
    m = re.match(r"^(decodificar|decode|d)\s+(.+)$", arg.strip(), re.I | re.S)
    if m:
        try:
            return "```\n" + base64.b64decode(m.group(2).strip(), validate=True).decode("utf-8")[:6000] + "\n```"
        except (ValueError, UnicodeDecodeError):
            return trad("Isso não é Base64 de um texto.")
    return "```\n" + base64.b64encode(arg.encode("utf-8")).decode("ascii")[:8000] + "\n```"


def t_uuid(arg: str) -> str:
    n = min(20, max(1, int(arg))) if arg.strip().isdigit() else 1
    return "```\n" + "\n".join(str(uuid.uuid4()) for _ in range(n)) + "\n```"


def _caminho_permitido(texto: str) -> Path | str:
    import arquivos

    caminho = Path(texto.strip().strip('"'))
    if not caminho.is_absolute():
        caminho = arquivos.SAIDA / caminho
    if not caminho.exists():
        return trad("Não achei `{caminho}`.", caminho=caminho)
    if not arquivos._dentro(caminho, arquivos._raizes()):
        return trad("Só leio o que está dentro de: {pastas}.",
                    pastas=", ".join(f"`{r}`" for r in arquivos._raizes()))
    return caminho


def t_hash(arg: str, canal: str = "pc") -> str:
    if not arg:
        return trad("**Hash SHA-256** — `/hash C:\\Projetos\\app\\setup.zip` (arquivo, para conferir se a cópia é idêntica) "
                    "ou `/hash texto: qualquer coisa`.")
    m = re.match(r"^(?:texto|text)\s*:\s*(.*)$", arg, re.I | re.S)
    if m:
        return trad("SHA-256 do texto:\n\n`{resumo}`", resumo=hashlib.sha256(m.group(1).encode("utf-8")).hexdigest())
    if canal != "pc":
        return trad("Hash de arquivo só pela janela do PC.")
    caminho = _caminho_permitido(arg)
    if isinstance(caminho, str):
        return caminho
    if not caminho.is_file():
        return trad("Isso é uma pasta; o hash é de um arquivo.")
    h = hashlib.sha256()
    with caminho.open("rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return trad("SHA-256 de `{nome}` ({tamanho} bytes):\n\n`{resumo}`",
                nome=caminho.name, tamanho=_num(caminho.stat().st_size), resumo=h.hexdigest())


def t_pasta(arg: str, canal: str = "pc") -> str:
    if not arg:
        return trad("**Resumo de pasta** — `/pasta C:\\Projetos\\MeuApp`: quantos arquivos, tamanho, tipos e os maiores.")
    if canal != "pc":
        return trad("Só pela janela do PC.")
    caminho = _caminho_permitido(arg)
    if isinstance(caminho, str):
        return caminho
    if not caminho.is_dir():
        return trad("Isso é um arquivo; use `/hash` para conferi-lo.")
    sem_extensao = trad("(sem extensão)")
    total = n = 0
    tipos: dict[str, list[int]] = {}
    maiores: list[tuple[int, str]] = []
    for atual, pastas, nomes in os.walk(caminho):
        pastas[:] = [p for p in pastas if p not in (".git", "node_modules", ".venv", "__pycache__", ".dart_tool")]
        for nome in nomes:
            try:
                tam = (Path(atual) / nome).stat().st_size
            except OSError:
                continue
            n += 1
            total += tam
            ext = Path(nome).suffix.lower() or sem_extensao
            tipos.setdefault(ext, [0, 0])
            tipos[ext][0] += 1
            tipos[ext][1] += tam
            maiores.append((tam, str((Path(atual) / nome).relative_to(caminho))))
            if n >= 200000:
                break
    maiores.sort(reverse=True)
    linhas = [trad("**{caminho}**: {n} arquivos, {mb} MB (sem `.git`, `node_modules`, `.venv`).",
                   caminho=caminho, n=_num(n), mb=_num(total / 1048576, 1)), ""]
    for ext, (q, t) in sorted(tipos.items(), key=lambda kv: -kv[1][1])[:8]:
        linhas.append(trad("- {ext}: {n} arquivo(s), {mb} MB", ext=ext, n=_num(q), mb=_num(t / 1048576, 1)))
    lista = "; ".join(f"`{nome}` ({_num(t / 1048576, 1)} MB)" for t, nome in maiores[:5])
    linhas += ["", trad("Maiores: {lista}", lista=lista)]
    return "\n".join(linhas)


# ---------------------------------------------------------------- elétrica e fotovoltaica
def t_ohm(arg: str) -> str:
    v, _ = _pares(arg)
    v = {k[0]: x for k, x in v.items() if k[0] in "virp"}
    if len(v) != 2:
        return trad("**Lei de Ohm e potência** — informe dois valores e eu calculo os outros: "
                    "`/ohm v=220 i=10`, `/ohm p=1500 v=127`, `/ohm r=47 i=0,2`. "
                    "(V em volts, I em ampères, R em ohms, P em watts.)")
    try:
        if "v" in v and "i" in v:
            V, I = v["v"], v["i"]; R, P = V / I, V * I
        elif "v" in v and "r" in v:
            V, R = v["v"], v["r"]; I = V / R; P = V * I
        elif "v" in v and "p" in v:
            V, P = v["v"], v["p"]; I = P / V; R = V / I
        elif "i" in v and "r" in v:
            I, R = v["i"], v["r"]; V = I * R; P = V * I
        elif "i" in v and "p" in v:
            I, P = v["i"], v["p"]; V = P / I; R = V / I
        else:
            R, P = v["r"], v["p"]; I = math.sqrt(P / R); V = I * R
    except (ZeroDivisionError, ValueError):
        return trad("Com esses valores a conta não fecha (divisão por zero ou raiz de número negativo).")
    return trad("V = **{v} V** · I = **{i} A** · R = **{r} Ω** · P = **{p} W** (corrente contínua ou carga resistiva).",
                v=_num(V, 3), i=_num(I, 3), r=_num(R, 3), p=_num(P, 2))


def t_queda(arg: str) -> str:
    v, soltas = _pares(arg)
    v = {k[0]: x for k, x in v.items()}
    if not {"v", "i", "l", "s"} <= set(v):
        return trad("**Queda de tensão em cabo** — `/queda v=220 i=32 l=25 s=6` (tensão em V, corrente em A, comprimento de ida em m, "
                    "seção em mm²). Acrescente `tri` para trifásico, `aluminio` para alumínio e `t=70` para a temperatura do condutor "
                    "(padrão 70 °C). Monofásico e corrente contínua usam ida e volta.")
    aluminio = any(p.startswith("alum") for p in soltas)
    tri = any(p.startswith(("tri", "three", "3ph", "3-ph")) for p in soltas)
    temp = v.get("t", 70.0)
    rho20, alfa = (0.0282, 0.00403) if aluminio else (0.0172, 0.00393)
    rho = rho20 * (1 + alfa * (temp - 20))
    fator = math.sqrt(3) if tri else 2
    try:
        dv = fator * rho * v["l"] * v["i"] / v["s"]
        pct = dv / v["v"] * 100
    except ZeroDivisionError:
        return trad("Tensão e seção precisam ser maiores que zero.")
    perda = (3 if tri else 2) * rho * v["l"] / v["s"] * v["i"] ** 2
    tipo = trad("trifásico") if tri else trad("monofásico ou CC, ida e volta")
    metal = trad("alumínio") if aluminio else trad("cobre")
    return trad("Queda de **{dv} V = {pct} %** ({tipo}, {metal} a {temp} °C, ρ = {rho} Ω·mm²/m). "
                "Tensão na carga: {carga} V; perda no cabo: {perda} W.\n\n"
                "Conta só resistiva (sem reatância, que pesa em cabos grossos e trechos longos). O limite aceito e a seção mínima "
                "vêm da norma e do projeto; confira também a capacidade de corrente do cabo.",
                dv=_num(dv, 2), pct=_num(pct, 2), tipo=tipo, metal=metal, temp=_num(temp, 0), rho=_num(rho, 5),
                carga=_num(v["v"] - dv, 1), perda=_num(perda, 1))


_APELIDOS_FV = {"consumption": "consumo", "usage": "consumo", "psh": "hsp", "module": "modulo", "panel": "modulo"}


def t_fv(arg: str) -> str:
    v = _com_apelidos(_pares(arg)[0], _APELIDOS_FV)
    if not {"consumo", "hsp", "modulo"} <= set(v):
        return trad("**Pré-dimensionamento fotovoltaico** — `/fv consumo=650 hsp=5,2 modulo=550` (consumo em kWh/mês, horas de sol "
                    "pleno em kWh/m²/dia, módulo em Wp). Opcional: `pr=0,78` (rendimento global; padrão 0,78).")
    pr = v.get("pr", 0.78)
    if not (0.3 <= pr <= 1) or min(v["consumo"], v["hsp"], v["modulo"]) <= 0:
        return trad("Confira os valores: todos maiores que zero e PR entre 0,3 e 1.")
    diario = v["consumo"] / 30
    kwp = diario / (v["hsp"] * pr)
    modulos = math.ceil(kwp * 1000 / v["modulo"])
    instalado = modulos * v["modulo"] / 1000
    geracao = instalado * v["hsp"] * pr * 30
    return trad("- Energia diária: {diario} kWh\n- Potência necessária: {kwp} kWp\n"
                "- Módulos de {wp} Wp: **{modulos}**\n- Potência instalada: **{instalado} kWp**\n"
                "- Geração estimada: {geracao} kWh/mês ({pct} % do consumo)\n\n"
                "Contas: {consumo} ÷ 30 = {diario}; {diario} ÷ ({hsp} × {pr}) = "
                "{kwp} kWp; arredondado para cima em módulos. HSP e PR são os que você informou; o arranjo em strings "
                "se confere com `/strings`.",
                diario=_num(diario, 2), kwp=_num(kwp, 2), wp=_num(v["modulo"], 0), modulos=modulos,
                instalado=_num(instalado, 2), geracao=_num(geracao, 0), pct=_num(geracao / v["consumo"] * 100, 0),
                consumo=_num(v["consumo"]), hsp=_num(v["hsp"], 2), pr=_num(pr, 2))


_APELIDOS_STRINGS = {"modules": "modulos"}


def t_strings(arg: str) -> str:
    v = _com_apelidos(_pares(arg)[0], _APELIDOS_STRINGS)
    precisa = {"voc", "vmp", "coef", "vmax", "mpptmin"}
    if not precisa <= set(v):
        return trad("**Módulos por string** — `/strings voc=49,5 vmp=41,2 coef=-0,26 vmax=1100 mpptmin=200`\n\n"
                    "Opcionais: `tmin=0` e `tmax=70` (temperatura da célula, °C), `isc=13,9` com `imax=30` (corrente por entrada), "
                    "`mpptmax=1000`, `modulos=24` (para sugerir a divisão). `coef` é o coeficiente de temperatura de Voc em %/°C, "
                    "com o sinal de menos.")
    tmin, tmax = v.get("tmin", 0.0), v.get("tmax", 70.0)
    coef = v["coef"] / 100
    voc_frio = v["voc"] * (1 + coef * (tmin - 25))
    vmp_quente = v["vmp"] * (1 + coef * (tmax - 25))
    if voc_frio <= 0 or vmp_quente <= 0:
        return trad("Com esse coeficiente e essas temperaturas a tensão dá zero ou negativa; confira o `coef` (algo como -0,26).")
    maximo = math.floor(v["vmax"] / voc_frio)
    if "mpptmax" in v:
        maximo = min(maximo, math.floor(v["mpptmax"] / (v["vmp"] * (1 + coef * (tmin - 25)))))
    minimo = math.ceil(v["mpptmin"] / vmp_quente)
    linhas = [trad("- Voc no frio ({tmin} °C): {voc} V\n"
                   "- Vmp no calor ({tmax} °C): {vmp} V\n- Máximo em série: **{maximo}**\n"
                   "- Mínimo em série: **{minimo}**\n",
                   tmin=_num(tmin, 0), voc=_num(voc_frio, 2), tmax=_num(tmax, 0), vmp=_num(vmp_quente, 2),
                   maximo=maximo, minimo=minimo)]
    if minimo > maximo:
        linhas.append(trad("\n**Não fecha:** o mínimo ficou maior que o máximo; este módulo não combina com este inversor "
                           "nessas temperaturas."))
    if "isc" in v and "imax" in v:
        paralelo = math.floor(v["imax"] / v["isc"])
        linhas.append(trad("\nCorrente: até **{paralelo}** string(s) em paralelo por entrada ({isc} A cada, limite {imax} A).",
                           paralelo=paralelo, isc=_num(v["isc"], 2), imax=_num(v["imax"], 1)))
    if "modulos" in v and minimo <= maximo:
        n = int(v["modulos"])
        opcoes = [f"{n // s} × {s}" for s in range(maximo, minimo - 1, -1) if n % s == 0]
        texto = ", ".join(opcoes[:5]) if opcoes else trad(
            "nenhuma divisão exata entre o mínimo e o máximo; mude a quantidade ou use strings de tamanhos diferentes "
            "em MPPTs separados")
        linhas.append(trad("\nPara {n} módulos (strings × módulos em série): {opcoes}.", n=n, opcoes=texto))
    linhas.append(trad("\nA tensão no calor usa o coeficiente de Voc como aproximação para Vmp. Confira com os dados do fabricante "
                       "e a temperatura mínima histórica do local antes de fechar o projeto."))
    return "".join(linhas[:1]) + "".join(linhas[1:])


# ---------------------------------------------------------------- catálogo
# (categoria, comando, nome, o que faz, exemplo, função ou None para recurso que já existia)
# Os textos são marcados com N_ e traduzidos na hora de mostrar: use categorias() e da_categoria().
CATALOGO = [
    (N_("Cálculo"), "/calc", N_("Calculadora"), N_("Conta exata, com porcentagem e funções."),
     N_("/calc 15% de 1.250,50"), t_calc),
    (N_("Cálculo"), "/converter", N_("Conversor de unidades"),
     N_("Comprimento, massa, área, volume, energia, potência, pressão, temperatura."),
     N_("/converter 12 kWh em MJ"), t_converter),
    (N_("Cálculo"), "/dias", N_("Datas e prazos"), N_("Dias entre datas, somar dias, dia da semana."),
     N_("/dias hoje + 45"), t_dias),
    (N_("Elétrica e solar"), "/fv", N_("Pré-dimensionamento fotovoltaico"),
     N_("Potência, número de módulos e geração a partir do consumo."), N_("/fv consumo=650 hsp=5,2 modulo=550"), t_fv),
    (N_("Elétrica e solar"), "/strings", N_("Módulos por string"),
     N_("Máximo e mínimo em série pela tensão do inversor e pela temperatura."),
     N_("/strings voc=49,5 vmp=41,2 coef=-0,26 vmax=1100 mpptmin=200"), t_strings),
    (N_("Elétrica e solar"), "/queda", N_("Queda de tensão"), N_("Queda em volts e em % num cabo de cobre ou alumínio."),
     N_("/queda v=220 i=32 l=25 s=6"), t_queda),
    (N_("Elétrica e solar"), "/ohm", N_("Lei de Ohm e potência"), N_("Com dois valores entre V, I, R e P, calcula os outros."),
     "/ohm v=220 i=10", t_ohm),
    (N_("Texto e dados"), "/contar", N_("Contar texto"), N_("Caracteres, palavras, linhas e tempo de leitura."),
     N_("/contar cole o texto aqui"), t_contar),
    (N_("Texto e dados"), "/json", N_("Conferir JSON"), N_("Valida e mostra formatado."), '/json {"a":1,"b":[1,2]}', t_json),
    (N_("Texto e dados"), "/base64", "Base64", N_("Codifica e decodifica texto."), N_("/base64 texto"), t_base64),
    (N_("Texto e dados"), "/uuid", N_("Gerar UUID"),
     N_("Identificadores únicos (para instaladores, bancos, chaves de registro)."), "/uuid 3", t_uuid),
    (N_("Arquivos"), "/hash", N_("Hash SHA-256"), N_("Confere se dois arquivos são idênticos."), N_("/hash texto: exemplo"), t_hash),
    (N_("Arquivos"), "/pasta", N_("Resumo de pasta"), N_("Quantos arquivos, tamanho, tipos e os maiores."),
     N_("/pasta C:\\Projetos\\MeuApp"), t_pasta),
    (N_("Arquivos"), "/salvar", N_("Gravar arquivos da resposta"), N_("Grava em arquivos os blocos de código da última resposta."),
     N_("/salvar"), None),
    (N_("Arquivos"), "/zip", N_("Criar zip"), N_("Compacta uma pasta de projeto ou a última pasta gravada."),
     N_("/zip projeto"), None),
    (N_("Arquivos"), "/exportar", N_("Exportar a conversa"), N_("Salva a conversa em Markdown."), N_("/exportar"), None),
    (N_("Recursos do LaLa"), "/skills", "Skills", N_("Instruções que ensinam um tipo de tarefa."), "/skills", None),
    (N_("Recursos do LaLa"), "/consultar", N_("Perguntar aos documentos"),
     N_("Responde com base nos documentos e no código do projeto ativo."),
     N_("/consultar onde o projeto lê a configuração?"), None),
    (N_("Recursos do LaLa"), "/codar", N_("Oficina de código"), N_("Altera o código do projeto numa cópia, com diff e backup."),
     N_("/codar "), None),
    (N_("Recursos do LaLa"), "/lembrete", N_("Lembretes e tarefas"), N_("Cria lembretes com data e hora."),
     N_("/lembrete amanhã às 9h ligar para o cliente"), None),
    (N_("Recursos do LaLa"), "/emails", N_("E-mail (só leitura)"), N_("Lista e resume os e-mails recentes."), "/emails", None),
    (N_("Recursos do LaLa"), "/nav", N_("Navegador do LaLa"),
     N_("Abre e lê páginas (com o interruptor Controlar o PC ligado)."), N_("/nav abrir "), None),
    (N_("Recursos do LaLa"), "/importar-memoria", N_("Importar memória"), N_("Traz o que outra IA sabe sobre você."),
     N_("/importar-memoria"), None),
    (N_("Recursos do LaLa"), "/voz", N_("Voz"), N_("Leitura em voz alta e conversa por voz (F2, F3)."), N_("/voz"), None),
]
_POR_COMANDO = {item[1]: item for item in CATALOGO if item[5]}
# Cartões de funções que o perfil tira (perfil.py): no painel e no /ferramentas só aparecem se a função existir.
# As de elétrica e solar são opcionais: fora do LaLa público, só com "solar" no extras.txt.
_FUNCAO_DO_CARTAO = {"/lembrete": "lembretes", "/emails": "email", "/nav": "navegador",
                     "/fv": "solar", "/strings": "solar", "/queda": "solar", "/ohm": "solar"}


def _catalogo() -> list[tuple]:
    """O CATALOGO sem os cartões das funções que não fazem parte do perfil instalado."""
    import perfil  # noqa: PLC0415

    return [item for item in CATALOGO if perfil.ativa(_FUNCAO_DO_CARTAO.get(item[1], ""))]
_SINONIMOS = {"/calcular": "/calc", "/calculadora": "/calc", "/conv": "/converter", "/data": "/dias", "/datas": "/dias",
              "/solar": "/fv", "/string": "/strings", "/b64": "/base64", "/sha": "/hash", "/sha256": "/hash", "/guid": "/uuid",
              # em inglês, além dos que o idioma.COMANDOS_EN já troca antes de chegar aqui (/convert, /days, /pv...)
              "/calculate": "/calc", "/calculator": "/calc", "/date": "/dias", "/dates": "/dias", "/count": "/contar"}
# Nome inglês mostrado para comandos que não estão em idioma.COMANDOS_EN (aceitos pelos _SINONIMOS acima).
_COMANDOS_EN_EXTRA = {"/contar": "/count"}


def _nome_comando(cmd: str) -> str:
    """Comando para mostrar: em inglês, o nome inglês que a janela aceita (/converter -> /convert)."""
    if not idioma.ingles():
        return cmd
    for ingles, portugues in idioma.COMANDOS_EN.items():
        if portugues == cmd:
            return ingles
    return _COMANDOS_EN_EXTRA.get(cmd, cmd)


def _categoria_original(categoria: str) -> str:
    """Chave em português de uma categoria dada em português ou em inglês (o painel guarda o nome que mostrou)."""
    ingles = idioma.catalogo()
    for item in CATALOGO:
        if categoria in (item[0], ingles.get(item[0], item[0]), trad(item[0])):
            return item[0]
    return categoria


def categorias() -> list[str]:
    """Categorias na ordem do catálogo, já no idioma atual (as abas do painel Ferramentas)."""
    vistas: list[str] = []
    for item in _catalogo():
        if item[0] not in vistas:
            vistas.append(item[0])
    return [trad(c) for c in vistas]


def da_categoria(categoria: str) -> list[dict]:
    """Ferramentas de uma categoria (nome em português ou traduzido), com comando, nome, descrição e
    exemplo já no idioma atual. O painel Ferramentas da janela mostra estes textos como vêm."""
    chave = _categoria_original(categoria)
    return [{"comando": _nome_comando(c), "nome": trad(n), "descricao": trad(d), "exemplo": trad(e),
             "nativa": f is not None}
            for cat, c, n, d, e, f in _catalogo() if cat == chave]


def comando(pedido: str, canal: str = "pc") -> str | None:
    s = pedido.strip()
    m = re.match(r"^(/[\w-]+)\s*(.*)$", s, re.S)
    if not m:
        return None
    cmd = _sem_acentos(m.group(1))
    if cmd in ("/ferramentas", "/ferramenta", "/tools"):
        linhas = [trad("**Biblioteca de ferramentas** (resultado exato, calculado pelo sistema, sem o modelo)")]
        for cat in categorias():
            linhas.append(f"\n**{cat}**")
            linhas += [trad("- `{comando}` — {nome}: {descricao} Ex.: `{exemplo}`", comando=t["comando"], nome=t["nome"],
                            descricao=t["descricao"], exemplo=t["exemplo"].strip()) for t in da_categoria(cat)]
        linhas.append(trad("\nDigite o comando sozinho para ver como usar. "
                           "Na janela, o botão **Ferramentas** (Ctrl+T) abre esta lista."))
        return "\n".join(linhas)
    item = _POR_COMANDO.get(_SINONIMOS.get(cmd, cmd))
    if item is None or item not in _catalogo():
        return None
    funcao, arg = item[5], m.group(2).strip()
    try:
        return funcao(arg, canal) if funcao in (t_hash, t_pasta) else funcao(arg)
    except Exception as exc:  # noqa: BLE001
        return trad("A ferramenta `{comando}` falhou: {tipo}: {erro}",
                    comando=_nome_comando(item[1]), tipo=type(exc).__name__, erro=exc)
