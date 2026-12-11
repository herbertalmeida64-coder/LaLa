"""Lembretes e tarefas do LaLa: tudo local, num arquivo JSON, sem rede e sem serviço.

Os comandos são entendidos por regras (não pelo modelo), para a data nunca ser
"adivinhada": o LaLa sempre responde com a data e a hora que entendeu.
Datas e horas são entendidas em português e em inglês, qualquer que seja o idioma
da janela; as respostas saem no idioma atual.

Importante: não existe serviço nem tarefa agendada do Windows. O aviso na hora só
aparece enquanto a janela do LaLa estiver aberta; pelo celular, os lembretes
vencidos aparecem junto da próxima resposta.
"""

from __future__ import annotations

import json
import os
import re
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path

import idioma
from idioma import N_, trad

ARQUIVO = Path(os.environ.get("OPENJARVIS_HOME") or (Path.home() / ".openjarvis")) / "lembretes.json"
MAX_TEXTO = 300
DIAS = ["segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo"]
MESES = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto",
         "setembro", "outubro", "novembro", "dezembro"]
PREP = r"(?:\b(?:as|a|ao|no|na|em|para|pra|ate|dia|de|la\s+pelas?|por\s+volta\s+d[ae]s?)\s+)*"

# ---- vocabulário em inglês (procurado no texto em minúsculas e sem acentos) ------------
DIAS_EN = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
DIAS_EN_CURTOS = {"mon": 0, "tue": 1, "tues": 1, "wed": 2, "weds": 2, "thu": 3, "thur": 3, "thurs": 3,
                  "fri": 4, "sat": 5, "sun": 6}
MESES_EN = ["january", "february", "march", "april", "may", "june", "july", "august",
            "september", "october", "november", "december"]
MESES_EN_3 = [m[:3] for m in MESES_EN]
NUMEROS_EN = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
              "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20,
              "thirty": 30, "forty": 40, "forty-five": 45, "fifty": 50, "sixty": 60, "ninety": 90}
HORA_PERIODO_EN = {"morning": (9, 0), "afternoon": (15, 0), "evening": (19, 0), "night": (20, 0), "early": (8, 0)}
PREP_EN = r"(?:\b(?:at|on|in|by|for|around|about|before|until|till|this|the)\s+)*"
_NUM_EN = "|".join(sorted((re.escape(n) for n in NUMEROS_EN), key=len, reverse=True))
_UNIDADE_EN = r"(min(?:ute)?s?|h(?:(?:ou)?r)?s?|days?|weeks?)\b(?:\s+and\s+a\s+half)?"
# "mar" sozinho é "mar" em português: em inglês só vale "march" ou "mar." com ponto.
_MES_EN = (r"(january|february|march|april|may|june|july|august|september|october|november|december|"
           r"jan|feb|mar(?=\.)|apr|jun|jul|aug|sept|sep|oct|nov|dec)\b\.?")
# Depois do número do dia: não pode ser uma hora nem uma quantidade ("dec 10 hours").
_NAO_HORA = r"(?![:.]?\d)(?!\s*(?:h|hs|hrs?|hours?|min\w*|am|pm|a\.m|p\.m|o['’]?clock)\b)"
# "at 2 sites" é quantidade, não hora: palavra seguinte no plural (exceto "this", "is"...) ou unidade.
_NAO_CONTAGEM = (r"(?![\d/%])(?!\s*(?:hours?|hrs?|min\w*|days?|weeks?|months?|years?|percent|times|of|"
                 r"kwh?|kwp|kg|km|cm|mm)\b)(?!\s+(?!this\b|is\b|was\b|has\b|as\b|its\b|plus\b|us\b)[a-z]*[a-rt-z]s\b)")

RE_REL_EN = re.compile(PREP_EN + r"\b(?:in|within|after)\s+(" + _NUM_EN + r"|\d{1,3}|half\s+an?)\s*" + _UNIDADE_EN)
RE_REL_EN2 = re.compile(r"\b(" + _NUM_EN + r"|\d{1,3}|half\s+an?)\s*" + _UNIDADE_EN + r"\s+from\s+now\b")
RE_DIA_EN = re.compile(PREP_EN + r"\b(?:(early)\s+)?(?:the\s+)?(day\s+after\s+tomorrow|tomorrow|today|tonight|tmrw|tmr)\b"
                       r"(?:\s+(morning|afternoon|evening|night|early))?")
RE_SEMANA_EN = re.compile(PREP_EN + r"\b(?:(next|this\s+coming|coming|this)\s+)?(" + "|".join(DIAS_EN) + r")\b"
                          r"(?:\s+(morning|afternoon|evening|night))?(\s+next\s+week)?")
RE_SEMANA_EN_CURTO = re.compile(r"\b(on|next|this)\s+(mon|tues?|weds?|thu(?:rs?)?|fri|sat|sun)\b\.?"
                                r"(?:\s+(morning|afternoon|evening|night))?")
RE_DATA_EN1 = re.compile(PREP_EN + r"\b" + _MES_EN + r"\s+(\d{1,2})(?:st|nd|rd|th)?\b" + _NAO_HORA
                         + r"(?:,?\s+(\d{4})\b)?")
RE_DATA_EN2 = re.compile(PREP_EN + r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?" + _MES_EN + r"(?:,?\s+(\d{4})\b)?")
RE_ON_THE_EN = re.compile(r"\b(?:on|by)\s+the\s+(\d{1,2})\b" + _NAO_HORA + r"(?!\s+of\b)")
RE_ORDINAL_EN = re.compile(
    PREP_EN + r"\b(\d{1,2})(?:st|nd|rd|th)\b(?!\s+(?:floor|place|time|times|row|line|grade|edition|version|"
    r"step|item|attempt|try|round|lap|generation|gen|century|anniversary|birthday|street|st|avenue|ave|"
    r"level|stage|phase|page|chapter|person|position|quarter|half|week|month|year|day|of\s+(?:the|my|our|a|an))\b)")
RE_PERIODO_EN = re.compile(r"\b(?:in\s+the|this|at)\s+(morning|afternoon|evening|night)\b|\b(tonight)\b")
RE_MEIODIA_EN = re.compile(PREP_EN + r"\b(noon|midday|midnight)\b")
RE_PASSADO_EN = re.compile(PREP_EN + r"\b(half\s+past|quarter\s+past|quarter\s+to)\s+(\d{1,2}|noon|midnight)\b"
                           r"(?:\s*([ap])\.?m\b\.?)?")
RE_AMPM_EN = re.compile(PREP_EN + r"\b(\d{1,2})(?:[:.](\d{2}))?\s*([ap])\.?m\b\.?")
RE_OCLOCK_EN = re.compile(PREP_EN + r"\b(\d{1,2})\s*o['’]?clock\b")
RE_AS_EN = re.compile(r"\b(?:at|around)\s+(\d{1,2})(?:[:h.](\d{2}))?" + _NAO_CONTAGEM)
MASCARA_EN = re.compile(r"\b\d{1,3}\s*(?:hours?|hrs?)\b")   # "2 hours" é duração, não "2h"


def _sem_acentos(texto: str) -> str:
    """Minúsculas sem acentos, com o MESMO comprimento do original (posições coincidem)."""
    saida = []
    for c in texto:
        base = unicodedata.normalize("NFD", c)[0]
        saida.append(base.lower() if len(base.lower()) == 1 else base)
    return "".join(saida)


# ---- arquivo ---------------------------------------------------------------
def ler() -> list[dict]:
    try:
        dados = json.loads(ARQUIVO.read_text(encoding="utf-8"))
        return [d for d in dados if isinstance(d, dict) and "id" in d and "texto" in d]
    except (OSError, ValueError):
        return []


def gravar(itens: list[dict]) -> None:
    ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
    provisorio = ARQUIVO.with_suffix(".tmp")
    provisorio.write_text(json.dumps(itens, ensure_ascii=False, indent=1), encoding="utf-8")
    provisorio.replace(ARQUIVO)


def _quando(item: dict) -> datetime | None:
    try:
        return datetime.fromisoformat(item["quando"]) if item.get("quando") else None
    except ValueError:
        return None


def pendentes() -> list[dict]:
    itens = [i for i in ler() if not i.get("feito")]
    return sorted(itens, key=lambda i: (_quando(i) is None, _quando(i) or datetime.max, i["id"]))


# ---- datas em português -------------------------------------------------------
def _hora(h: int, m: int, periodo: str) -> tuple[int, int] | None:
    if periodo in ("tarde", "noite") and h < 12:
        h += 12
    if periodo == "madrugada" and h == 12:
        h = 0
    return (h, m) if 0 <= h <= 23 and 0 <= m <= 59 else None


def _proximo_dia(agora: datetime, alvo: int) -> datetime | None:
    """Próxima data (hoje ou adiante, até 3 meses) com o dia do mês pedido."""
    for salto_mes in range(0, 3):
        mes = (agora.month - 1 + salto_mes) % 12 + 1
        ano = agora.year + (agora.month - 1 + salto_mes) // 12
        try:
            candidato = agora.replace(year=ano, month=mes, day=alvo)
        except ValueError:
            continue
        if candidato.date() >= agora.date():
            return candidato
    return None


def _apagar(texto: str, a: int, b: int) -> str:
    return texto[:a] + " " * (b - a) + texto[b:]


# ---- datas em inglês ------------------------------------------------------------
def _hora_en_valor(h: int, m: int, ampm: str | None, periodo: str | None) -> tuple[int, int] | None:
    """Hora em inglês: am/pm manda; sem am/pm, o período ("evening", "night") ajusta."""
    if ampm:
        if not 1 <= h <= 12:
            return None
        h = h % 12 + (12 if ampm == "p" else 0)
    elif periodo in ("afternoon", "evening") and h < 12:
        h += 12
    elif periodo == "night":
        h = 0 if h == 12 else (h + 12 if 6 <= h < 12 else h)
    return (h, m) if 0 <= h <= 23 and 0 <= m <= 59 else None


def _relativo_en(sem: str, agora: datetime) -> tuple[tuple[int, int], datetime | None, datetime | None] | None:
    """"in 2 hours", "in 30 minutes", "in a week", "2 days from now" -> (trecho, exato, dia)."""
    m = RE_REL_EN.search(sem) or RE_REL_EN2.search(sem)
    if not m:
        return None
    qtd, unidade = m.group(1), m.group(2)
    if qtd.startswith("half"):
        if not unidade.startswith("h"):
            return None
        delta = timedelta(minutes=30)
    else:
        n = NUMEROS_EN.get(qtd)
        n = n if n is not None else int(qtd)
        delta = (timedelta(minutes=n) if unidade.startswith("min") else
                 timedelta(hours=n) if unidade.startswith("h") else
                 timedelta(days=n) if unidade.startswith("day") else timedelta(weeks=n))
        if "and a half" in m.group(0) and unidade.startswith("h"):
            delta += timedelta(minutes=30)
    if unidade.startswith(("min", "h")):
        return m.span(), (agora + delta).replace(second=0, microsecond=0), None
    return m.span(), None, agora + delta


def _semana_en(sem: str, agora: datetime) -> tuple[tuple[int, int], datetime, bool, str | None] | None:
    """"on Monday", "next Friday", "Monday next week", "next Tue" -> (trecho, dia, é hoje, período)."""
    m = RE_SEMANA_EN.search(sem)
    if m:
        qual, alvo, periodo, semana_que_vem = m.group(1), DIAS_EN.index(m.group(2)), m.group(3), m.group(4)
    else:
        m = RE_SEMANA_EN_CURTO.search(sem)
        if not m:
            return None
        qual, alvo, periodo, semana_que_vem = m.group(1), DIAS_EN_CURTOS[m.group(2)], m.group(3), None
    if semana_que_vem:
        salto = 7 - agora.weekday() + alvo
    else:
        salto = (alvo - agora.weekday()) % 7
        if salto == 0 and qual == "next":
            salto = 7                      # "next Monday" dito numa segunda: a da semana que vem
    return m.span(), agora + timedelta(days=salto), salto == 0, periodo


def _data_en(sem: str, agora: datetime) -> tuple[tuple[int, int], datetime] | None:
    """"Dec 10", "December 10th, 2027", "10 December", "the 10th of Dec" -> (trecho, dia)."""
    for regex, g_dia, g_mes in ((RE_DATA_EN1, 2, 1), (RE_DATA_EN2, 1, 2)):
        m = regex.search(sem)
        if not m:
            continue
        mes = MESES_EN_3.index(m.group(g_mes)[:3]) + 1
        ano = int(m.group(3)) if m.group(3) else agora.year
        try:
            dia = agora.replace(year=ano, month=mes, day=int(m.group(g_dia)))
            if not m.group(3) and dia.date() < agora.date():
                dia = dia.replace(year=ano + 1)
        except ValueError:
            continue
        return m.span(), dia
    return None


def _hora_en(sem2: str, periodo: str | None) -> tuple[tuple[int, int], tuple[int, int]] | None:
    """"noon", "half past 9", "9:30pm", "9 o'clock", "at 14:00" -> ((h, m), trecho)."""
    m = RE_MEIODIA_EN.search(sem2)
    if m:
        return ((0, 0) if m.group(1) == "midnight" else (12, 0)), m.span()
    m = RE_PASSADO_EN.search(sem2)
    if m:
        base = {"noon": 12, "midnight": 0}.get(m.group(2))
        hora = (base, 0) if base is not None else _hora_en_valor(int(m.group(2)), 0, m.group(3), periodo)
        if hora:
            minutos = 30 if m.group(1).startswith("half") else 15
            if m.group(1).endswith("to"):
                return ((hora[0] - 1) % 24, 60 - minutos), m.span()
            return (hora[0], minutos), m.span()
    m = RE_AMPM_EN.search(sem2)
    if m:
        hora = _hora_en_valor(int(m.group(1)), int(m.group(2) or 0), m.group(3), None)
        if hora:
            return hora, m.span()
    for regex in (RE_OCLOCK_EN, RE_AS_EN):
        m = regex.search(sem2)
        if m:
            minuto = int(m.group(2)) if regex is RE_AS_EN and m.group(2) else 0
            hora = _hora_en_valor(int(m.group(1)), minuto, None, periodo)
            if hora:
                return hora, m.span()
    return None


def extrair_data(texto: str, agora: datetime) -> tuple[datetime | None, str]:
    """(quando, texto sem as expressões de data e hora). quando=None se não havia data."""
    sem = _sem_acentos(texto)
    cortes: list[tuple[int, int]] = []
    dia: datetime | None = None
    hora: tuple[int, int] | None = None
    exato: datetime | None = None
    dia_e_hoje = False
    periodo_en: str | None = None   # "morning", "evening"... de "tomorrow evening", "tonight"
    usou_en = False                 # alguma expressão em inglês foi entendida

    m = re.search(PREP + r"\b(?:daqui\s+a|dentro\s+de|em)\s+(\d{1,3}|um|uma|meia|duas|dois)\s*"
                  r"(min(?:uto)?s?|h(?:ora)?s?|dias?|semanas?)\b(?:\s+e\s+meia)?", sem)
    if m:
        n = {"um": 1, "uma": 1, "dois": 2, "duas": 2}.get(m.group(1))
        unidade = m.group(2)
        if m.group(1) == "meia":
            delta = timedelta(minutes=30) if unidade.startswith("h") else None
        else:
            n = n if n is not None else int(m.group(1))
            delta = (timedelta(minutes=n) if unidade.startswith("min") else
                     timedelta(hours=n) if unidade.startswith("h") else
                     timedelta(days=n) if unidade.startswith("dia") else timedelta(weeks=n))
            if "e meia" in m.group(0) and unidade.startswith("h"):
                delta += timedelta(minutes=30)
        if delta is not None:
            cortes.append(m.span())
            if unidade.startswith(("min", "h")):
                exato = (agora + delta).replace(second=0, microsecond=0)
            else:
                dia = agora + delta
    if exato is None and dia is None:
        achado = _relativo_en(sem, agora)
        if achado:
            cortes.append(achado[0])
            exato, dia, usou_en = achado[1], achado[2], True

    if exato is None and dia is None:
        m = re.search(PREP + r"\b(depois\s+de\s+amanha|amanha|hoje)\b", sem)
        if m:
            cortes.append(m.span())
            dia = agora + timedelta(days={"hoje": 0, "amanha": 1}.get(m.group(1), 2))
    if exato is None and dia is None:
        m = RE_DIA_EN.search(sem)
        if m:
            cortes.append(m.span())
            dia = agora + timedelta(days={"today": 0, "tonight": 0, "tomorrow": 1, "tmrw": 1, "tmr": 1}
                                    .get(m.group(2), 2))
            periodo_en = m.group(1) or m.group(3) or ("night" if m.group(2) == "tonight" else None)
            usou_en = True
    if exato is None and dia is None:
        m = re.search(PREP + r"\b(?:(?:n[oa]s?\s+)?proxim[oa]\s+)?(segunda|terca|quarta|quinta|sexta|"
                      r"sabado|domingo)(?:-feira|\s+feira)?\b(?:\s+que\s+vem)?", sem)
        if m:
            cortes.append(m.span())
            salto = (DIAS.index(m.group(1)) - agora.weekday()) % 7
            dia = agora + timedelta(days=salto)
            dia_e_hoje = salto == 0
    if exato is None and dia is None:
        achado = _semana_en(sem, agora)
        if achado:
            cortes.append(achado[0])
            dia, dia_e_hoje, periodo_en, usou_en = achado[1], achado[2], achado[3], True
    if exato is None and dia is None:
        m = re.search(PREP + r"\b(\d{1,2})\s*(?:/|\s+de\s+)\s*(\d{1,2}|" + "|".join(MESES) +
                      r")(?:\s*(?:/|\s+de\s+)\s*(\d{4}|\d{2}))?\b", sem)
        if m:
            primeiro, segundo = int(m.group(1)), m.group(2)
            if idioma.ingles() and segundo.isdigit() and "/" in m.group(0) and primeiro <= 12:
                # Em inglês, data com barra é mês/dia, como nos EUA e no /dias: 12/10 = 10 de dezembro.
                # Com o primeiro número acima de 12 (25/12) só pode ser dia/mês. A resposta mostra o mês por extenso.
                mes, dia_do_mes = primeiro, int(segundo)
            else:
                mes = int(segundo) if segundo.isdigit() else MESES.index(segundo) + 1
                dia_do_mes = primeiro
            ano = int(m.group(3)) if m.group(3) else agora.year
            ano += 2000 if ano < 100 else 0
            try:
                dia = agora.replace(year=ano, month=mes, day=dia_do_mes)
                if not m.group(3) and dia.date() < agora.date():
                    dia = dia.replace(year=ano + 1)
                cortes.append(m.span())
            except ValueError:
                dia = None
    if exato is None and dia is None:
        achado = _data_en(sem, agora)
        if achado:
            cortes.append(achado[0])
            dia, usou_en = achado[1], True
    if exato is None and dia is None:
        m = re.search(r"\b(?:no\s+|n[oa]\s+proximo\s+|para\s+o\s+|pra\s+o\s+)?dia\s+(\d{1,2})\b(?!\s*[/:h])", sem)
        if m and 1 <= int(m.group(1)) <= 31:
            dia = _proximo_dia(agora, int(m.group(1)))
            if dia is not None:
                cortes.append(m.span())
    if exato is None and dia is None:
        m = RE_ON_THE_EN.search(sem) or RE_ORDINAL_EN.search(sem)
        if m and 1 <= int(m.group(1)) <= 31:
            dia = _proximo_dia(agora, int(m.group(1)))
            if dia is not None:
                cortes.append(m.span())
                usou_en = True

    if exato is None:
        sem2 = sem
        for a, b in cortes:  # não ler a hora de dentro da data (ex.: "12/03")
            sem2 = _apagar(sem2, a, b)
        m = RE_PERIODO_EN.search(sem2)
        if m:
            periodo_en = periodo_en or m.group(1) or "night"
            cortes.append(m.span())
            sem2 = _apagar(sem2, *m.span())
            usou_en = True
        periodo_re = r"(?:\s*(?:da|de|a)\s+(manha|tarde|noite|madrugada))?"
        m = re.search(PREP + r"\b(meio[- ]dia|meia[- ]noite)\b(?:\s+e\s+meia)?", sem2)
        if m:
            base = 12 if m.group(1).startswith("meio") else 0
            hora = (base, 30 if "e meia" in m.group(0) else 0)
            cortes.append(m.span())
        if hora is None:
            achado = _hora_en(sem2, periodo_en)
            if achado:
                hora = achado[0]
                cortes.append(achado[1])
                usou_en = True
        if hora is None:
            sem3 = MASCARA_EN.sub(lambda x: " " * len(x.group(0)), sem2)
            m = re.search(PREP + r"\b(\d{1,2})\s*(?::|h|hs|horas?)\s*(\d{2})?(?:\s*(?:min(?:utos)?|m)\b)?"
                          r"(\s+e\s+meia)?" + periodo_re, sem3)
            if m and (m.group(2) or re.search(r"\d\s*(?:h|hs|horas?)", m.group(0))):
                minuto = int(m.group(2)) if m.group(2) else (30 if m.group(3) else 0)
                hora = _hora(int(m.group(1)), minuto, m.group(4) or "")
                if hora and periodo_en and not m.group(4):
                    hora = _hora_en_valor(hora[0], hora[1], None, periodo_en) or hora   # "9:30 tonight"
                if hora:
                    cortes.append(m.span())
        if hora is None:
            m = re.search(r"\b(?:as|a|ao|pelas?|la\s+pelas?)\s+(\d{1,2})\b(?!\s*[/\d])(\s+e\s+meia)?"
                          + periodo_re, sem2)
            if m and (m.group(0).lstrip().startswith(("as", "pel", "la")) or m.group(3)):
                hora = _hora(int(m.group(1)), 30 if m.group(2) else 0, m.group(3) or "")
                if hora:
                    cortes.append(m.span())
        if hora is None:
            m = re.search(r"\b(?:(?:de|pela|a|na|no\s+fim\s+da)\s+)(manha|tarde|noite)\b|\b(cedo)\b", sem2)
            if m:
                hora = {"manha": (9, 0), "tarde": (15, 0), "noite": (20, 0), None: (8, 0)}[m.group(1)]
                cortes.append(m.span())
        if hora is None and periodo_en:
            hora = HORA_PERIODO_EN[periodo_en]   # "tomorrow morning", "tonight": hora típica do período

    if exato is not None:
        quando = exato
    elif dia is None and hora is None:
        quando = None
    else:
        base = dia or agora
        h, mi = hora or (9, 0)
        quando = base.replace(hour=h, minute=mi, second=0, microsecond=0)
        if dia is None and quando <= agora:
            quando += timedelta(days=1)          # "às 8h" já passou hoje: amanhã
        elif dia_e_hoje and quando <= agora:
            quando += timedelta(days=7)          # "sexta" dita numa sexta, hora já passada
    resto = texto
    for a, b in sorted(cortes, reverse=True):
        resto = resto[:a] + " " + resto[b:]
    resto = re.sub(r"\s+", " ", resto).strip(" ,.;:-")
    resto = re.sub(r"\s+(?:às|as|a|ao|no|na|em|para|pra|até|dia|de|e)$", "", resto, flags=re.I).strip(" ,.;:-")
    if usou_en:  # sobras de ligação em inglês: "to call John", "call John at"
        resto = re.sub(r"^(?:to|that|about)\s+", "", resto, flags=re.I)
        resto = re.sub(r"\s+(?:at|on|in|by|for|the|and|to|this|around|until|till)$", "", resto,
                       flags=re.I).strip(" ,.;:-")
    return quando, resto


def formatar(quando: datetime | None, agora: datetime | None = None) -> str:
    """pt "amanhã, segunda-feira, 07/12/2026 às 09:00" / en "tomorrow, Monday, Dec 7, 2026 at 09:00"."""
    if quando is None:
        return trad("sem data")
    agora = agora or datetime.now()
    dias = (quando.date() - agora.date()).days
    rotulo = {0: N_("hoje"), 1: N_("amanhã"), -1: N_("ontem")}.get(dias)
    if idioma.ingles():
        data = f"{idioma.dia_semana(quando)}, {idioma.nome_mes(quando.month)[:3]} {quando.day}, {quando.year}"
    else:
        data = f"{idioma.dia_semana(quando)}, {quando:%d/%m/%Y}"
    return trad("{rotulo}{data} às {hora}", rotulo=(trad(rotulo) + ", ") if rotulo else "", data=data,
                hora=f"{quando:%H:%M}")


# ---- comandos -----------------------------------------------------------------
RE_CRIAR_SEMPRE = re.compile(
    r"^(?:/lembrete|/tarefa)\b[:\s]*|"
    r"^(?:por\s+favor,?\s*)?(?:cri[ae]r?|adicion[ae]r?|anot[ae]r?|coloc(?:a|ar|que)|agend[ae]r?|"
    r"marc(?:a|ar|que)|nov[ao])\s+(?:um\s+|uma\s+|a\s+|o\s+|ai\s+)?(?:nov[ao]\s+)?"
    r"(?:lembrete|tarefa)\s*(?:de\s+que\s+|de\s+|para\s+|pra\s+|que\s+|:)?\s*|"
    r"^(?:lembrete|tarefa)\s*:\s*")
RE_CRIAR_COM_DATA = re.compile(
    r"^(?:por\s+favor,?\s*)?(?:(?:jarvis|lala|la\s+la),?\s*)?(?:me\s+lembr[ae]r?|lembr[ae][- ]me|lembrar[- ]me|"
    r"nao\s+(?:me\s+)?deix[ae]\s+(?:eu\s+)?esquecer)\s*(?:de\s+que\s+|de\s+|que\s+|para\s+|pra\s+)?")
RE_LISTAR = re.compile(
    r"^/(?:lembretes|tarefas|agenda)\b|"
    r"^(?:quais|qual|mostr[ae]r?|list[ae]r?|ver|me\s+mostr[ae]|o\s+que\s+tenho|tenho)\b.{0,30}"
    r"\b(?:lembretes?|tarefas?|pendencias?|pendentes?|agenda|compromissos?)\b|"
    r"^(?:meus\s+lembretes|minhas\s+tarefas|minha\s+agenda)\b")
RE_FEITO = re.compile(
    r"^/(?:feito|feita|concluir|concluido|concluida|ok)\s+#?(\d+)\b|"
    r"^(?:conclu\w+|marc\w+|finaliz\w+|termin\w+|ja\s+fiz)\s+(?:o\s+|a\s+)?(?:lembrete|tarefa)\s+#?(\d+)\b")
RE_APAGAR = re.compile(
    r"^/(?:apagar|remover|excluir|cancelar)\s+#?(\d+)\b|"
    r"^(?:apag\w+|remov\w+|exclu\w+|cancel\w+)\s+(?:o\s+|a\s+)?(?:lembrete|tarefa)\s+#?(\d+)\b")

# Os mesmos pedidos em inglês (os comandos /reminder, /task, /reminders, /done, /delete já chegam
# trocados pelos nomes em português).
_COMPOSTO_EN = (r"(?!\s*(?:apps?|application|scheduler|list|lists|manager|system|service|tracker|feature|"
                r"function|class|script|program|bot|module|widget|api|screen|page|table|queue|runner)\b)")
RE_CRIAR_SEMPRE_EN = re.compile(
    r"^(?:please\s*,?\s*)?(?:(?:lala|la\s+la),?\s*)?(?:(?:can|could|would)\s+you\s+)?(?:please\s+)?"
    r"(?:create|add|make|set(?:\s+up)?|schedule|put|new|note\s+down|jot\s+down|write\s+down)\s+"
    r"(?:me\s+)?(?:a\s+|an\s+|the\s+)?(?:new\s+)?(?:reminder|task|to-?do)\b" + _COMPOSTO_EN +
    r"\s*(?:for\s+me\s+)?(?:to\s+|that\s+|for\s+|about\s+|:)?\s*|"
    r"^(?:reminder|task|to-?do)\s*:\s*")
RE_CRIAR_COM_DATA_EN = re.compile(
    r"^(?:please\s*,?\s*)?(?:(?:hey\s+)?(?:lala|la\s+la|jarvis),?\s*)?(?:(?:can|could|would)\s+you\s+)?"
    r"(?:please\s+)?(?:remind\s+me|don['’]?t\s+let\s+me\s+forget|do\s+not\s+let\s+me\s+forget)\s*"
    r"(?:to\s+|that\s+|about\s+|of\s+)?")
RE_LISTAR_EN = re.compile(
    r"^/tasks\b|"
    r"^(?:please\s+)?(?:show|list|see|view|display|check|read|tell)\s+(?:me\s+)?(?:all\s+)?(?:of\s+)?my\s+"
    r"(?:pending\s+|upcoming\s+|open\s+|current\s+)?(?:reminders|tasks|to-?dos|agenda|schedule)\b|"
    r"^(?:please\s+)?(?:show|list)\s+(?:me\s+)?(?:all\s+)?(?:the\s+)?(?:pending\s+|upcoming\s+|open\s+)?"
    r"(?:reminders|tasks|to-?dos)(?=\s*(?:$|[?.!,]|please\b|today\b|tomorrow\b|for\s+(?:today|tomorrow)\b))|"
    r"^what(?:['’]s|\s+is|\s+are)?\s+(?:on\s+|in\s+)?my\s+(?:reminders|tasks|agenda|schedule|to-?do|list)\b|"
    r"^(?:what|which|any)\s+(?:pending\s+)?(?:reminders|tasks|to-?dos)\s+(?:do\s+i\s+have|have\s+i\s+got|"
    r"are\s+(?:pending|due|left|open))\b|"
    r"^do\s+i\s+have\s+(?:any\s+)?(?:pending\s+|upcoming\s+)?(?:reminders|tasks|to-?dos)\b|"
    r"^my\s+(?:reminders|tasks|agenda|to-?dos)\b")
RE_FEITO_EN = re.compile(
    r"^(?:mark|check\s+off|tick\s+off|complete|finish|close|done\s+with|i\s+(?:did|finished|completed))\s+"
    r"(?:the\s+)?(?:reminder|task|to-?do|item)\s+(?:number\s+|no\.?\s+)?#?(\d+)\b|"
    r"^(?:reminder|task|to-?do|item)\s+#?(\d+)\s+(?:is\s+)?(?:done|completed?|finished)\b")
RE_APAGAR_EN = re.compile(
    r"^/(?:remove|cancel)\s+#?(\d+)\b|"
    r"^(?:delete|remove|cancel|erase|drop)\s+(?:the\s+)?(?:reminder|task|to-?do|item)\s+"
    r"(?:number\s+|no\.?\s+)?#?(\d+)\b")
AJUDA = N_("Para ver tudo: `/lembretes`. Para concluir: `/feito 3`. Para apagar: `/apagar 3`.")


def listar(agora: datetime | None = None) -> str:
    agora = agora or datetime.now()
    itens = pendentes()
    if not itens:
        return trad("Você não tem lembretes nem tarefas pendentes.\n\nPara criar: "
                    "`/lembrete amanhã às 9h ligar para o cliente` ou `/tarefa revisar o pull request`.")
    linhas = [trad("**Lembretes e tarefas pendentes**"), ""]
    for i in itens:
        q = _quando(i)
        atraso = " (" + trad("vencido") + ")" if q and q <= agora else ""
        linhas.append(f"- **#{i['id']}** {i['texto']} — {formatar(q, agora)}{atraso}")
    return "\n".join(linhas) + "\n\n" + trad(AJUDA)


def tratar(pedido: str, agora: datetime | None = None) -> str | None:
    """Resposta pronta se o pedido for um comando de lembretes; None se não for."""
    agora = agora or datetime.now()
    pedido = pedido.strip()
    sem = _sem_acentos(pedido)
    if RE_LISTAR.search(sem) or RE_LISTAR_EN.search(sem):
        return listar(agora)
    for (padrao, padrao_en), acao in (((RE_FEITO, RE_FEITO_EN), "feito"), ((RE_APAGAR, RE_APAGAR_EN), "apagar")):
        m = padrao.search(sem) or padrao_en.search(sem)
        if m:
            numero = int(next(g for g in m.groups() if g))
            itens = ler()
            alvo = next((i for i in itens if i["id"] == numero and not i.get("feito")), None)
            if alvo is None:
                return trad("Não achei o item #{numero} entre os pendentes.", numero=numero) + "\n\n" + listar(agora)
            if acao == "feito":
                alvo["feito"] = agora.isoformat(timespec="seconds")
                gravar(itens)
                return trad("Concluído: **#{numero}** {texto}", numero=numero, texto=alvo["texto"])
            gravar([i for i in itens if i is not alvo])
            return trad("Apagado: **#{numero}** {texto}", numero=numero, texto=alvo["texto"])
    m = RE_CRIAR_SEMPRE.search(sem)
    com_data = None if m else RE_CRIAR_COM_DATA.search(sem)
    m_en = None if (m or com_data) else RE_CRIAR_SEMPRE_EN.search(sem)
    com_data_en = None if (m or com_data or m_en) else RE_CRIAR_COM_DATA_EN.search(sem)
    achado = m or com_data or m_en or com_data_en
    if not achado:
        return None
    corpo = pedido[achado.end():]
    # "marca um lembrete pra mim, vai" não diz o quê: tirar o enchimento antes de olhar.
    corpo = re.sub(r"^(?:(?:para|pra|a)\s+)?mim\b[\s,]*", "", corpo, flags=re.I)
    corpo = re.sub(r"^(?:vai|ai|aí|por\s+favor)\b[\s,.!]*|[\s,]*\bpor\s+favor[.!]*$", "", corpo, flags=re.I)
    if m_en or com_data_en:
        corpo = re.sub(r"^(?:for\s+me|please)\b[\s,.!]*|[\s,]*\bplease[.!]*$", "", corpo, flags=re.I)
    quando, texto = extrair_data(corpo, agora)
    if (com_data or com_data_en) and quando is None:
        return None  # "me lembra o que é X" / "remind me what X is": é pergunta, vai para o modelo
    texto = texto[:MAX_TEXTO].strip()
    if not texto:
        return trad("Faltou dizer o quê. Exemplos: `/lembrete amanhã às 9h ligar para o cliente` "
                    "ou `/tarefa revisar o pull request`.")
    itens = ler()
    novo = {"id": max([i["id"] for i in itens], default=0) + 1, "texto": texto,
            "quando": quando.isoformat(timespec="minutes") if quando else None,
            "criado": agora.isoformat(timespec="seconds"), "feito": None, "avisado": []}
    itens.append(novo)
    gravar(itens)
    if quando is None:
        return trad("Tarefa anotada: **#{numero}** {texto} (sem data).\n\n{ajuda}",
                    numero=novo["id"], texto=texto, ajuda=trad(AJUDA))
    aviso = "\n\n" + trad("O aviso aparece na janela do LaLa no PC, se ela estiver aberta, e como "
                          "notificação no celular, se o app tiver sido aberto depois de criado o lembrete.")
    if quando <= agora:
        aviso = "\n\n" + trad("Essa data já passou; confira se entendi certo.")
    return trad("Lembrete criado: **#{numero}** {texto}\n\nQuando: **{quando}**",
                numero=novo["id"], texto=texto, quando=formatar(quando, agora)) + aviso


# ---- avisos e contexto ----------------------------------------------------------
def vencidos(canal: str, agora: datetime | None = None) -> list[dict]:
    """Lembretes vencidos ainda não avisados neste canal ("pc" ou "celular"); marca-os."""
    agora = agora or datetime.now()
    itens = ler()
    achados = []
    for i in itens:
        q = _quando(i)
        if q and q <= agora and not i.get("feito") and canal not in (i.get("avisado") or []):
            i["avisado"] = list(i.get("avisado") or []) + [canal]
            achados.append(i)
    if achados:
        gravar(itens)
    return achados


def adiar(numero: int, minutos: int, agora: datetime | None = None) -> None:
    agora = agora or datetime.now()
    itens = ler()
    for i in itens:
        if i["id"] == numero:
            i["quando"] = (agora + timedelta(minutes=minutos)).isoformat(timespec="minutes")
            i["avisado"] = []
    gravar(itens)


def concluir(numero: int, agora: datetime | None = None) -> None:
    agora = agora or datetime.now()
    itens = ler()
    for i in itens:
        if i["id"] == numero:
            i["feito"] = agora.isoformat(timespec="seconds")
    gravar(itens)


def resumo_para_modelo(agora: datetime | None = None, maximo: int = 10) -> str:
    """Lista curta dos pendentes, para o modelo responder "o que tenho para amanhã?" (no idioma atual)."""
    agora = agora or datetime.now()
    itens = pendentes()[:maximo]
    return "\n".join(f"- #{i['id']} {i['texto']} — {formatar(_quando(i), agora)}" for i in itens)
