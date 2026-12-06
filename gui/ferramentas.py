"""Biblioteca de ferramentas do LaLa: cálculos e utilitários resolvidos pelo sistema, sem o modelo.

Cada ferramenta é um comando com resultado exato (o modelo de linguagem erra contas; o sistema não).
Só biblioteca padrão do Python, sem rede e sem executar nada. As que leem arquivos só entram nas
pastas dos projetos e na pasta de saída.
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


def _sem_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")


def _num(valor: float, casas: int = 4) -> str:
    """Número no formato brasileiro, sem zeros sobrando."""
    if isinstance(valor, int) or (isinstance(valor, float) and valor.is_integer() and abs(valor) < 1e15):
        return f"{int(valor):,}".replace(",", ".")
    if valor != 0 and (abs(valor) >= 1e15 or abs(valor) < 10 ** -casas):
        return f"{valor:.6g}".replace(".", ",")
    texto = f"{valor:,.{casas}f}".rstrip("0").rstrip(".")
    return texto.replace(",", "§").replace(".", ",").replace("§", ".")


def _ler_numero(texto: str) -> float:
    t = texto.strip().replace(" ", "")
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


# ---------------------------------------------------------------- calculadora
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow,
        ast.USub: operator.neg, ast.UAdd: operator.pos}
_FUNCOES = {"raiz": math.sqrt, "sqrt": math.sqrt, "sen": lambda g: math.sin(math.radians(g)),
            "sin": lambda g: math.sin(math.radians(g)), "cos": lambda g: math.cos(math.radians(g)),
            "tan": lambda g: math.tan(math.radians(g)), "tg": lambda g: math.tan(math.radians(g)),
            "asen": lambda x: math.degrees(math.asin(x)), "acos": lambda x: math.degrees(math.acos(x)),
            "atan": lambda x: math.degrees(math.atan(x)), "log": math.log10, "ln": math.log, "exp": math.exp,
            "abs": abs, "arred": round, "round": round, "min": min, "max": max, "teto": math.ceil, "piso": math.floor}
_CONSTANTES = {"pi": math.pi, "e": math.e}


def _avaliar(no):
    if isinstance(no, ast.Expression):
        return _avaliar(no.body)
    if isinstance(no, ast.Constant) and isinstance(no.value, (int, float)) and not isinstance(no.value, bool):
        return no.value
    if isinstance(no, ast.BinOp) and type(no.op) in _OPS:
        a, b = _avaliar(no.left), _avaliar(no.right)
        if isinstance(no.op, ast.Pow) and (abs(b) > 300 or abs(a) > 1e100):
            raise ValueError("potência grande demais")
        return _OPS[type(no.op)](a, b)
    if isinstance(no, ast.UnaryOp) and type(no.op) in _OPS:
        return _OPS[type(no.op)](_avaliar(no.operand))
    if isinstance(no, ast.Name) and no.id in _CONSTANTES:
        return _CONSTANTES[no.id]
    if isinstance(no, ast.Call) and isinstance(no.func, ast.Name) and no.func.id in _FUNCOES and not no.keywords:
        return _FUNCOES[no.func.id](*[_avaliar(a) for a in no.args])
    raise ValueError("só aceito números, + - * / ^ %, parênteses e as funções da ajuda")


def calcular(expressao: str) -> float:
    e = _sem_acentos(expressao).strip().rstrip("=").strip()
    e = e.replace("×", "*").replace("÷", "/").replace("^", "**").replace("−", "-")
    e = re.sub(r"(\d)\s*x\s*(\d)", r"\1*\2", e)
    e = re.sub(r"(\d)\.(?=\d{3}(?:\D|$))", r"\1", e)          # 1.500 -> 1500 (milhar)
    e = re.sub(r"(\d),(\d)", r"\1.\2", e).replace(";", ",")    # 3,5 -> 3.5 ; separa argumentos
    e = re.sub(r"([\d.]+)\s*%\s*de\s*", r"(\1/100)*", e)       # 15% de 200
    e = re.sub(r"([\d.]+)\s*%", r"(\1/100)", e)
    if len(e) > 300:
        raise ValueError("expressão longa demais")
    return _avaliar(ast.parse(e, mode="eval"))


def t_calc(arg: str) -> str:
    if not arg:
        return ("**Calculadora** — `/calc 1.250,50 * 12`, `/calc 15% de 380`, `/calc raiz(2) * 220`, `/calc (3+4)^2`\n\n"
                "Funções: raiz, sen, cos, tan (em graus), asen, acos, atan, log, ln, exp, abs, arred, min, max, teto, piso; "
                "constantes pi e e. Vírgula é decimal; separe argumentos com ponto e vírgula: `max(3; 7)`.")
    try:
        r = calcular(arg)
    except ZeroDivisionError:
        return "Divisão por zero."
    except (ValueError, SyntaxError, TypeError, OverflowError) as exc:
        return f"Não consegui calcular `{arg}`: {exc if isinstance(exc, ValueError) else 'expressão inválida'}. Veja `/calc`."
    return f"`{arg.strip()}` = **{_num(r, 6)}**"


# ---------------------------------------------------------------- conversor
_UNIDADES = {
    "comprimento": {"mm": 0.001, "cm": 0.01, "m": 1, "km": 1000, "pol": 0.0254, "in": 0.0254, "pe": 0.3048, "ft": 0.3048,
                    "jarda": 0.9144, "yd": 0.9144, "mi": 1609.344, "milha": 1609.344},
    "massa": {"mg": 1e-6, "g": 0.001, "kg": 1, "t": 1000, "lb": 0.45359237, "oz": 0.028349523125, "arroba": 15},
    "área": {"mm2": 1e-6, "cm2": 1e-4, "m2": 1, "km2": 1e6, "ha": 1e4, "alqueire": 24200, "acre": 4046.8564224, "ft2": 0.09290304},
    "volume": {"ml": 1e-6, "l": 0.001, "m3": 1, "cm3": 1e-6, "gal": 0.003785411784, "ft3": 0.028316846592},
    "energia": {"j": 1, "kj": 1000, "mj": 1e6, "wh": 3600, "kwh": 3.6e6, "mwh": 3.6e9, "gwh": 3.6e12, "cal": 4.184,
                "kcal": 4184, "btu": 1055.05585262},
    "potência": {"w": 1, "kw": 1000, "mw": 1e6, "cv": 735.49875, "hp": 745.699872, "btu/h": 0.29307107},
    "pressão": {"pa": 1, "kpa": 1000, "mpa": 1e6, "bar": 1e5, "mbar": 100, "psi": 6894.757293168, "atm": 101325,
                "mca": 9806.65, "kgf/cm2": 98066.5, "mmhg": 133.322387415},
    "velocidade": {"m/s": 1, "km/h": 1 / 3.6, "mph": 0.44704, "no": 0.514444},
    "tempo": {"s": 1, "min": 60, "h": 3600, "dia": 86400, "semana": 604800},
    "dados": {"b": 1, "kb": 1024, "mb": 1024 ** 2, "gb": 1024 ** 3, "tb": 1024 ** 4},
    "ângulo": {"grau": 1, "rad": 180 / math.pi, "grado": 0.9},
}
_APELIDOS = {"metros": "m", "metro": "m", "quilometros": "km", "quilometro": "km", "polegada": "pol", "polegadas": "pol",
             "pes": "pe", "milhas": "mi", "quilos": "kg", "quilo": "kg", "gramas": "g", "grama": "g", "toneladas": "t",
             "tonelada": "t", "libras": "lb", "libra": "lb", "litros": "l", "litro": "l", "hectare": "ha", "hectares": "ha",
             "m²": "m2", "m³": "m3", "cm²": "cm2", "mm²": "mm2", "km²": "km2", "horas": "h", "hora": "h", "minutos": "min",
             "minuto": "min", "segundos": "s", "segundo": "s", "dias": "dia", "semanas": "semana", "graus": "grau",
             "kmh": "km/h", "celsius": "c", "fahrenheit": "f", "kelvin": "k", "°c": "c", "°f": "f", "ºc": "c", "ºf": "f"}


def _unidade(texto: str) -> str:
    u = texto.strip().lower().replace(" ", "")
    return _APELIDOS.get(u) or _APELIDOS.get(_sem_acentos(u)) or _sem_acentos(u)


def t_converter(arg: str) -> str:
    if not arg:
        grupos = "\n".join(f"- {g}: {', '.join(us)}" for g, us in _UNIDADES.items())
        return ("**Conversor de unidades** — `/converter 12 kWh em MJ`, `/converter 3,5 pol em mm`, `/converter 30 C em F`\n\n"
                + grupos + "\n- temperatura: C, F, K")
    m = re.fullmatch(r"\s*(-?[\d.,]+)\s*(\S+?)\s+(?:em|para|p/|to|->|=)\s+(\S+)\s*", arg, re.I)
    if not m:
        return "Escreva assim: `/converter 12 kWh em MJ`."
    try:
        valor = _ler_numero(m.group(1))
    except ValueError:
        return "Não entendi o número."
    de, para = _unidade(m.group(2)), _unidade(m.group(3))
    if {de, para} <= {"c", "f", "k"}:
        kelvin = {"c": valor + 273.15, "f": (valor - 32) * 5 / 9 + 273.15, "k": valor}[de]
        r = {"c": kelvin - 273.15, "f": (kelvin - 273.15) * 9 / 5 + 32, "k": kelvin}[para]
        return f"{_num(valor)} °{de.upper()} = **{_num(r, 2)} °{para.upper()}**".replace("°K", "K")
    for grupo, tabela in _UNIDADES.items():
        if de in tabela and para in tabela:
            r = valor * tabela[de] / tabela[para]
            return f"{_num(valor)} {m.group(2)} = **{_num(r, 6)} {m.group(3)}** ({grupo})"
    return f"Não sei converter `{m.group(2)}` em `{m.group(3)}` (ou não são do mesmo tipo). Veja as unidades com `/converter`."


# ---------------------------------------------------------------- datas
_SEMANA = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]


def _data(texto: str) -> date:
    t = _sem_acentos(texto.strip())
    if t in ("hoje", "agora"):
        return date.today()
    if t == "amanha":
        return date.today() + timedelta(days=1)
    if t == "ontem":
        return date.today() - timedelta(days=1)
    m = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{2,4}))?", t)
    if m:
        ano = int(m.group(3) or date.today().year)
        return date(ano + 2000 if ano < 100 else ano, int(m.group(2)), int(m.group(1)))
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", t)
    if m:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    raise ValueError(texto)


def t_dias(arg: str) -> str:
    if not arg:
        return ("**Datas** — `/dias 01/02/2027 a 15/03/2027` (intervalo), `/dias hoje + 45` (soma dias), "
                "`/dias 10/01/2027 - 30`, `/dias 25/12/2027` (dia da semana e quanto falta).")
    try:
        m = re.fullmatch(r"(.+?)\s+(?:a|ate|até|e)\s+(.+)", arg.strip(), re.I)
        if m:
            a, b = _data(m.group(1)), _data(m.group(2))
            dias = (b - a).days
            uteis = sum(1 for i in range(min(abs(dias), 36600)) if (min(a, b) + timedelta(days=i)).weekday() < 5)
            return (f"De {a:%d/%m/%Y} a {b:%d/%m/%Y}: **{_num(dias)} dias** ({_num(abs(dias) / 7, 1)} semanas), "
                    f"{_num(uteis)} de segunda a sexta (sem descontar feriados).")
        m = re.fullmatch(r"(.+?)\s*([+-])\s*(\d{1,5})\s*(dias?|semanas?|d|s)?", arg.strip(), re.I)
        if m:
            n = int(m.group(3)) * (7 if (m.group(4) or "d").lower().startswith("s") else 1)
            r = _data(m.group(1)) + timedelta(days=n if m.group(2) == "+" else -n)
            return f"**{r:%d/%m/%Y}**, {_SEMANA[r.weekday()]}."
        d = _data(arg)
        falta = (d - date.today()).days
        quando = "é hoje" if falta == 0 else (f"faltam {_num(falta)} dias" if falta > 0 else f"foi há {_num(-falta)} dias")
        return f"{d:%d/%m/%Y} é **{_SEMANA[d.weekday()]}**; {quando}."
    except (ValueError, OverflowError):
        return "Não entendi a data. Use dia/mês/ano, por exemplo `/dias 01/02/2027 a 15/03/2027`."


# ---------------------------------------------------------------- texto e dados
def t_contar(arg: str) -> str:
    if not arg:
        return "**Contar texto** — `/contar <texto>`: caracteres, palavras, linhas e tempo de leitura."
    palavras = len(re.findall(r"\w+", arg))
    sem_espacos = len("".join(arg.split()))
    return (f"**{_num(len(arg))} caracteres** ({_num(sem_espacos)} sem espaços), **{_num(palavras)} palavras**, "
            f"{_num(arg.count(chr(10)) + 1)} linha(s); leitura em voz alta: cerca de {_num(max(1, round(palavras / 150)))} min.")


def t_json(arg: str) -> str:
    if not arg:
        return "**JSON** — `/json {\"a\":1,\"b\":[1,2]}`: confere se é válido e mostra formatado."
    try:
        dados = json.loads(arg)
    except ValueError as exc:
        return f"JSON inválido: {exc}"
    return "JSON válido.\n\n```json\n" + json.dumps(dados, ensure_ascii=False, indent=2)[:6000] + "\n```"


def t_base64(arg: str) -> str:
    if not arg:
        return "**Base64** — `/base64 texto` codifica; `/base64 decodificar dGV4dG8=` decodifica."
    m = re.match(r"^(decodificar|decode|d)\s+(.+)$", arg.strip(), re.I | re.S)
    if m:
        try:
            return "```\n" + base64.b64decode(m.group(2).strip(), validate=True).decode("utf-8")[:6000] + "\n```"
        except (ValueError, UnicodeDecodeError):
            return "Isso não é Base64 de um texto."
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
        return f"Não achei `{caminho}`."
    if not arquivos._dentro(caminho, arquivos._raizes()):
        return "Só leio o que está dentro de: " + ", ".join(f"`{r}`" for r in arquivos._raizes()) + "."
    return caminho


def t_hash(arg: str, canal: str = "pc") -> str:
    if not arg:
        return ("**Hash SHA-256** — `/hash C:\\Projetos\\app\\setup.zip` (arquivo, para conferir se a cópia é idêntica) "
                "ou `/hash texto: qualquer coisa`.")
    m = re.match(r"^texto\s*:\s*(.*)$", arg, re.I | re.S)
    if m:
        return f"SHA-256 do texto:\n\n`{hashlib.sha256(m.group(1).encode('utf-8')).hexdigest()}`"
    if canal != "pc":
        return "Hash de arquivo só pela janela do PC."
    caminho = _caminho_permitido(arg)
    if isinstance(caminho, str):
        return caminho
    if not caminho.is_file():
        return "Isso é uma pasta; o hash é de um arquivo."
    h = hashlib.sha256()
    with caminho.open("rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return f"SHA-256 de `{caminho.name}` ({_num(caminho.stat().st_size)} bytes):\n\n`{h.hexdigest()}`"


def t_pasta(arg: str, canal: str = "pc") -> str:
    if not arg:
        return "**Resumo de pasta** — `/pasta C:\\Projetos\\MeuApp`: quantos arquivos, tamanho, tipos e os maiores."
    if canal != "pc":
        return "Só pela janela do PC."
    caminho = _caminho_permitido(arg)
    if isinstance(caminho, str):
        return caminho
    if not caminho.is_dir():
        return "Isso é um arquivo; use `/hash` para conferi-lo."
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
            ext = Path(nome).suffix.lower() or "(sem extensão)"
            tipos.setdefault(ext, [0, 0])
            tipos[ext][0] += 1
            tipos[ext][1] += tam
            maiores.append((tam, str((Path(atual) / nome).relative_to(caminho))))
            if n >= 200000:
                break
    maiores.sort(reverse=True)
    linhas = [f"**{caminho}**: {_num(n)} arquivos, {_num(total / 1048576, 1)} MB (sem `.git`, `node_modules`, `.venv`).", ""]
    for ext, (q, t) in sorted(tipos.items(), key=lambda kv: -kv[1][1])[:8]:
        linhas.append(f"- {ext}: {_num(q)} arquivo(s), {_num(t / 1048576, 1)} MB")
    linhas += ["", "Maiores: " + "; ".join(f"`{nome}` ({_num(t / 1048576, 1)} MB)" for t, nome in maiores[:5])]
    return "\n".join(linhas)


# ---------------------------------------------------------------- elétrica e fotovoltaica
def t_ohm(arg: str) -> str:
    v, _ = _pares(arg)
    v = {k[0]: x for k, x in v.items() if k[0] in "virp"}
    if len(v) != 2:
        return ("**Lei de Ohm e potência** — informe dois valores e eu calculo os outros: "
                "`/ohm v=220 i=10`, `/ohm p=1500 v=127`, `/ohm r=47 i=0,2`. (V em volts, I em ampères, R em ohms, P em watts.)")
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
        return "Com esses valores a conta não fecha (divisão por zero ou raiz de número negativo)."
    return f"V = **{_num(V, 3)} V** · I = **{_num(I, 3)} A** · R = **{_num(R, 3)} Ω** · P = **{_num(P, 2)} W** (corrente contínua ou carga resistiva)."


def t_queda(arg: str) -> str:
    v, soltas = _pares(arg)
    v = {k[0]: x for k, x in v.items()}
    if not {"v", "i", "l", "s"} <= set(v):
        return ("**Queda de tensão em cabo** — `/queda v=220 i=32 l=25 s=6` (tensão em V, corrente em A, comprimento de ida em m, "
                "seção em mm²). Acrescente `tri` para trifásico, `aluminio` para alumínio e `t=70` para a temperatura do condutor "
                "(padrão 70 °C). Monofásico e corrente contínua usam ida e volta.")
    aluminio = any(p.startswith("alum") for p in soltas)
    tri = any(p.startswith("tri") for p in soltas)
    temp = v.get("t", 70.0)
    rho20, alfa = (0.0282, 0.00403) if aluminio else (0.0172, 0.00393)
    rho = rho20 * (1 + alfa * (temp - 20))
    fator = math.sqrt(3) if tri else 2
    try:
        dv = fator * rho * v["l"] * v["i"] / v["s"]
        pct = dv / v["v"] * 100
    except ZeroDivisionError:
        return "Tensão e seção precisam ser maiores que zero."
    perda = (3 if tri else 2) * rho * v["l"] / v["s"] * v["i"] ** 2
    return (f"Queda de **{_num(dv, 2)} V = {_num(pct, 2)} %** ({'trifásico' if tri else 'monofásico ou CC, ida e volta'}, "
            f"{'alumínio' if aluminio else 'cobre'} a {_num(temp, 0)} °C, ρ = {_num(rho, 5)} Ω·mm²/m). "
            f"Tensão na carga: {_num(v['v'] - dv, 1)} V; perda no cabo: {_num(perda, 1)} W.\n\n"
            "Conta só resistiva (sem reatância, que pesa em cabos grossos e trechos longos). O limite aceito e a seção mínima "
            "vêm da norma e do projeto; confira também a capacidade de corrente do cabo.")


def t_fv(arg: str) -> str:
    v, _ = _pares(arg)
    if not {"consumo", "hsp", "modulo"} <= set(v):
        return ("**Pré-dimensionamento fotovoltaico** — `/fv consumo=650 hsp=5,2 modulo=550` (consumo em kWh/mês, horas de sol "
                "pleno em kWh/m²/dia, módulo em Wp). Opcional: `pr=0,78` (rendimento global; padrão 0,78).")
    pr = v.get("pr", 0.78)
    if not (0.3 <= pr <= 1) or min(v["consumo"], v["hsp"], v["modulo"]) <= 0:
        return "Confira os valores: todos maiores que zero e PR entre 0,3 e 1."
    diario = v["consumo"] / 30
    kwp = diario / (v["hsp"] * pr)
    modulos = math.ceil(kwp * 1000 / v["modulo"])
    instalado = modulos * v["modulo"] / 1000
    geracao = instalado * v["hsp"] * pr * 30
    return (f"- Energia diária: {_num(diario, 2)} kWh\n- Potência necessária: {_num(kwp, 2)} kWp\n"
            f"- Módulos de {_num(v['modulo'], 0)} Wp: **{modulos}**\n- Potência instalada: **{_num(instalado, 2)} kWp**\n"
            f"- Geração estimada: {_num(geracao, 0)} kWh/mês ({_num(geracao / v['consumo'] * 100, 0)} % do consumo)\n\n"
            f"Contas: {_num(v['consumo'])} ÷ 30 = {_num(diario, 2)}; {_num(diario, 2)} ÷ ({_num(v['hsp'], 2)} × {_num(pr, 2)}) = "
            f"{_num(kwp, 2)} kWp; arredondado para cima em módulos. HSP e PR são os que você informou; o arranjo em strings "
            "se confere com `/strings`.")


def t_strings(arg: str) -> str:
    v, _ = _pares(arg)
    precisa = {"voc", "vmp", "coef", "vmax", "mpptmin"}
    if not precisa <= set(v):
        return ("**Módulos por string** — `/strings voc=49,5 vmp=41,2 coef=-0,26 vmax=1100 mpptmin=200`\n\n"
                "Opcionais: `tmin=0` e `tmax=70` (temperatura da célula, °C), `isc=13,9` com `imax=30` (corrente por entrada), "
                "`mpptmax=1000`, `modulos=24` (para sugerir a divisão). `coef` é o coeficiente de temperatura de Voc em %/°C, "
                "com o sinal de menos.")
    tmin, tmax = v.get("tmin", 0.0), v.get("tmax", 70.0)
    coef = v["coef"] / 100
    voc_frio = v["voc"] * (1 + coef * (tmin - 25))
    vmp_quente = v["vmp"] * (1 + coef * (tmax - 25))
    if voc_frio <= 0 or vmp_quente <= 0:
        return "Com esse coeficiente e essas temperaturas a tensão dá zero ou negativa; confira o `coef` (algo como -0,26)."
    maximo = math.floor(v["vmax"] / voc_frio)
    if "mpptmax" in v:
        maximo = min(maximo, math.floor(v["mpptmax"] / (v["vmp"] * (1 + coef * (tmin - 25)))))
    minimo = math.ceil(v["mpptmin"] / vmp_quente)
    linhas = [f"- Voc no frio ({_num(tmin, 0)} °C): {_num(voc_frio, 2)} V\n"
              f"- Vmp no calor ({_num(tmax, 0)} °C): {_num(vmp_quente, 2)} V\n- Máximo em série: **{maximo}**\n"
              f"- Mínimo em série: **{minimo}**\n"]
    if minimo > maximo:
        linhas.append("\n**Não fecha:** o mínimo ficou maior que o máximo; este módulo não combina com este inversor nessas temperaturas.")
    if "isc" in v and "imax" in v:
        paralelo = math.floor(v["imax"] / v["isc"])
        linhas.append(f"\nCorrente: até **{paralelo}** string(s) em paralelo por entrada ({_num(v['isc'], 2)} A cada, limite {_num(v['imax'], 1)} A).")
    if "modulos" in v and minimo <= maximo:
        n = int(v["modulos"])
        opcoes = [f"{n // s} × {s}" for s in range(maximo, minimo - 1, -1) if n % s == 0]
        linhas.append(f"\nPara {n} módulos (strings × módulos em série): " + (", ".join(opcoes[:5]) if opcoes else
                      "nenhuma divisão exata entre o mínimo e o máximo; mude a quantidade ou use strings de tamanhos diferentes em MPPTs separados") + ".")
    linhas.append("\nA tensão no calor usa o coeficiente de Voc como aproximação para Vmp. Confira com os dados do fabricante "
                  "e a temperatura mínima histórica do local antes de fechar o projeto.")
    return "".join(linhas[:1]) + "".join(linhas[1:])


# ---------------------------------------------------------------- catálogo
# (categoria, comando, nome, o que faz, exemplo, função ou None para recurso que já existia)
CATALOGO = [
    ("Cálculo", "/calc", "Calculadora", "Conta exata, com porcentagem e funções.", "/calc 15% de 1.250,50", t_calc),
    ("Cálculo", "/converter", "Conversor de unidades", "Comprimento, massa, área, volume, energia, potência, pressão, temperatura.", "/converter 12 kWh em MJ", t_converter),
    ("Cálculo", "/dias", "Datas e prazos", "Dias entre datas, somar dias, dia da semana.", "/dias hoje + 45", t_dias),
    ("Elétrica e solar", "/fv", "Pré-dimensionamento fotovoltaico", "Potência, número de módulos e geração a partir do consumo.", "/fv consumo=650 hsp=5,2 modulo=550", t_fv),
    ("Elétrica e solar", "/strings", "Módulos por string", "Máximo e mínimo em série pela tensão do inversor e pela temperatura.", "/strings voc=49,5 vmp=41,2 coef=-0,26 vmax=1100 mpptmin=200", t_strings),
    ("Elétrica e solar", "/queda", "Queda de tensão", "Queda em volts e em % num cabo de cobre ou alumínio.", "/queda v=220 i=32 l=25 s=6", t_queda),
    ("Elétrica e solar", "/ohm", "Lei de Ohm e potência", "Com dois valores entre V, I, R e P, calcula os outros.", "/ohm v=220 i=10", t_ohm),
    ("Texto e dados", "/contar", "Contar texto", "Caracteres, palavras, linhas e tempo de leitura.", "/contar cole o texto aqui", t_contar),
    ("Texto e dados", "/json", "Conferir JSON", "Valida e mostra formatado.", '/json {"a":1,"b":[1,2]}', t_json),
    ("Texto e dados", "/base64", "Base64", "Codifica e decodifica texto.", "/base64 texto", t_base64),
    ("Texto e dados", "/uuid", "Gerar UUID", "Identificadores únicos (para instaladores, bancos, chaves de registro).", "/uuid 3", t_uuid),
    ("Arquivos", "/hash", "Hash SHA-256", "Confere se dois arquivos são idênticos.", "/hash texto: exemplo", t_hash),
    ("Arquivos", "/pasta", "Resumo de pasta", "Quantos arquivos, tamanho, tipos e os maiores.", "/pasta C:\\Projetos\\MeuApp", t_pasta),
    ("Arquivos", "/salvar", "Gravar arquivos da resposta", "Grava em arquivos os blocos de código da última resposta.", "/salvar", None),
    ("Arquivos", "/zip", "Criar zip", "Compacta uma pasta de projeto ou a última pasta gravada.", "/zip projeto", None),
    ("Arquivos", "/exportar", "Exportar a conversa", "Salva a conversa em Markdown.", "/exportar", None),
    ("Recursos do LaLa", "/skills", "Skills", "Instruções que ensinam um tipo de tarefa.", "/skills", None),
    ("Recursos do LaLa", "/consultar", "Perguntar aos documentos", "Responde com base nos documentos e no código do projeto ativo.", "/consultar qual a tensão máxima do inversor?", None),
    ("Recursos do LaLa", "/codar", "Oficina de código", "Altera o código do projeto numa cópia, com diff e backup.", "/codar ", None),
    ("Recursos do LaLa", "/lembrete", "Lembretes e tarefas", "Cria lembretes com data e hora.", "/lembrete amanhã às 9h ligar para o cliente", None),
    ("Recursos do LaLa", "/emails", "E-mail (só leitura)", "Lista e resume os e-mails recentes.", "/emails", None),
    ("Recursos do LaLa", "/nav", "Navegador do LaLa", "Abre e lê páginas (com o interruptor Controlar o PC ligado).", "/nav abrir ", None),
    ("Recursos do LaLa", "/importar-memoria", "Importar memória", "Traz o que outra IA sabe sobre você.", "/importar-memoria", None),
    ("Recursos do LaLa", "/voz", "Voz", "Leitura em voz alta e conversa por voz (F2, F3).", "/voz", None),
]
_POR_COMANDO = {item[1]: item for item in CATALOGO if item[5]}
_SINONIMOS = {"/calcular": "/calc", "/calculadora": "/calc", "/conv": "/converter", "/data": "/dias", "/datas": "/dias",
              "/solar": "/fv", "/string": "/strings", "/b64": "/base64", "/sha": "/hash", "/sha256": "/hash", "/guid": "/uuid"}


def categorias() -> list[str]:
    vistas: list[str] = []
    for item in CATALOGO:
        if item[0] not in vistas:
            vistas.append(item[0])
    return vistas


def da_categoria(categoria: str) -> list[dict]:
    return [{"comando": c, "nome": n, "descricao": d, "exemplo": e, "nativa": f is not None}
            for cat, c, n, d, e, f in CATALOGO if cat == categoria]


def comando(pedido: str, canal: str = "pc") -> str | None:
    s = pedido.strip()
    m = re.match(r"^(/[\w-]+)\s*(.*)$", s, re.S)
    if not m:
        return None
    cmd = _sem_acentos(m.group(1))
    if cmd in ("/ferramentas", "/ferramenta", "/tools"):
        linhas = ["**Biblioteca de ferramentas** (resultado exato, calculado pelo sistema, sem o modelo)"]
        for cat in categorias():
            linhas.append(f"\n**{cat}**")
            linhas += [f"- `{t['comando']}` — {t['nome']}: {t['descricao']} Ex.: `{t['exemplo'].strip()}`" for t in da_categoria(cat)]
        linhas.append("\nDigite o comando sozinho para ver como usar. Na janela, o botão **Ferramentas** (Ctrl+T) abre esta lista.")
        return "\n".join(linhas)
    item = _POR_COMANDO.get(_SINONIMOS.get(cmd, cmd))
    if item is None:
        return None
    funcao, arg = item[5], m.group(2).strip()
    try:
        return funcao(arg, canal) if funcao in (t_hash, t_pasta) else funcao(arg)
    except Exception as exc:  # noqa: BLE001
        return f"A ferramenta `{item[1]}` falhou: {type(exc).__name__}: {exc}"
