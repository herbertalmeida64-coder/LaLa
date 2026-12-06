"""Lembretes e tarefas do LaLa: tudo local, num arquivo JSON, sem rede e sem serviço.

Os comandos são entendidos por regras (não pelo modelo), para a data nunca ser
"adivinhada": o LaLa sempre responde com a data e a hora que entendeu.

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

ARQUIVO = Path(os.environ.get("OPENJARVIS_HOME") or (Path.home() / ".openjarvis")) / "lembretes.json"
MAX_TEXTO = 300
DIAS = ["segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo"]
DIAS_BONITOS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira",
                "sábado", "domingo"]
MESES = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto",
         "setembro", "outubro", "novembro", "dezembro"]
PREP = r"(?:\b(?:as|a|ao|no|na|em|para|pra|ate|dia|de|la\s+pelas?|por\s+volta\s+d[ae]s?)\s+)*"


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


def extrair_data(texto: str, agora: datetime) -> tuple[datetime | None, str]:
    """(quando, texto sem as expressões de data e hora). quando=None se não havia data."""
    sem = _sem_acentos(texto)
    cortes: list[tuple[int, int]] = []
    dia: datetime | None = None
    hora: tuple[int, int] | None = None
    exato: datetime | None = None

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
        m = re.search(PREP + r"\b(depois\s+de\s+amanha|amanha|hoje)\b", sem)
        if m:
            cortes.append(m.span())
            dia = agora + timedelta(days={"hoje": 0, "amanha": 1}.get(m.group(1), 2))
    if exato is None and dia is None:
        m = re.search(PREP + r"\b(?:(?:n[oa]s?\s+)?proxim[oa]\s+)?(segunda|terca|quarta|quinta|sexta|"
                      r"sabado|domingo)(?:-feira|\s+feira)?\b(?:\s+que\s+vem)?", sem)
        if m:
            cortes.append(m.span())
            salto = (DIAS.index(m.group(1)) - agora.weekday()) % 7
            dia = agora + timedelta(days=salto)
            dia_e_hoje = salto == 0
        else:
            dia_e_hoje = False
    else:
        dia_e_hoje = False
    if exato is None and dia is None:
        m = re.search(PREP + r"\b(\d{1,2})\s*(?:/|\s+de\s+)\s*(\d{1,2}|" + "|".join(MESES) +
                      r")(?:\s*(?:/|\s+de\s+)\s*(\d{4}|\d{2}))?\b", sem)
        if m:
            mes = int(m.group(2)) if m.group(2).isdigit() else MESES.index(m.group(2)) + 1
            ano = int(m.group(3)) if m.group(3) else agora.year
            ano += 2000 if ano < 100 else 0
            try:
                dia = agora.replace(year=ano, month=mes, day=int(m.group(1)))
                if not m.group(3) and dia.date() < agora.date():
                    dia = dia.replace(year=ano + 1)
                cortes.append(m.span())
            except ValueError:
                dia = None
    if exato is None and dia is None:
        m = re.search(r"\b(?:no\s+|n[oa]\s+proximo\s+|para\s+o\s+|pra\s+o\s+)?dia\s+(\d{1,2})\b(?!\s*[/:h])", sem)
        if m and 1 <= int(m.group(1)) <= 31:
            alvo = int(m.group(1))
            for salto_mes in range(0, 3):
                mes = (agora.month - 1 + salto_mes) % 12 + 1
                ano = agora.year + (agora.month - 1 + salto_mes) // 12
                try:
                    candidato = agora.replace(year=ano, month=mes, day=alvo)
                except ValueError:
                    continue
                if candidato.date() >= agora.date():
                    dia = candidato
                    cortes.append(m.span())
                    break

    if exato is None:
        sem2 = sem
        for a, b in cortes:  # não ler a hora de dentro da data (ex.: "12/03")
            sem2 = sem2[:a] + " " * (b - a) + sem2[b:]
        periodo_re = r"(?:\s*(?:da|de|a)\s+(manha|tarde|noite|madrugada))?"
        m = re.search(PREP + r"\b(meio[- ]dia|meia[- ]noite)\b(?:\s+e\s+meia)?", sem2)
        if m:
            base = 12 if m.group(1).startswith("meio") else 0
            hora = (base, 30 if "e meia" in m.group(0) else 0)
            cortes.append(m.span())
        if hora is None:
            m = re.search(PREP + r"\b(\d{1,2})\s*(?::|h|hs|horas?)\s*(\d{2})?(?:\s*(?:min(?:utos)?|m)\b)?"
                          r"(\s+e\s+meia)?" + periodo_re, sem2)
            if m and (m.group(2) or re.search(r"\d\s*(?:h|hs|horas?)", m.group(0))):
                minuto = int(m.group(2)) if m.group(2) else (30 if m.group(3) else 0)
                hora = _hora(int(m.group(1)), minuto, m.group(4) or "")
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
    return quando, resto


def formatar(quando: datetime | None, agora: datetime | None = None) -> str:
    if quando is None:
        return "sem data"
    agora = agora or datetime.now()
    dias = (quando.date() - agora.date()).days
    rotulo = {0: "hoje", 1: "amanhã", -1: "ontem"}.get(dias)
    data = f"{DIAS_BONITOS[quando.weekday()]}, {quando:%d/%m/%Y}"
    return f"{rotulo + ', ' if rotulo else ''}{data} às {quando:%H:%M}"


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
AJUDA = ("Para ver tudo: `/lembretes`. Para concluir: `/feito 3`. Para apagar: `/apagar 3`.")


def listar(agora: datetime | None = None) -> str:
    agora = agora or datetime.now()
    itens = pendentes()
    if not itens:
        return ("Você não tem lembretes nem tarefas pendentes.\n\nPara criar: "
                "`/lembrete amanhã às 9h ligar para o cliente` ou `/tarefa comprar cabo solar`.")
    linhas = ["**Lembretes e tarefas pendentes**", ""]
    for i in itens:
        q = _quando(i)
        atraso = " (vencido)" if q and q <= agora else ""
        linhas.append(f"- **#{i['id']}** {i['texto']} — {formatar(q, agora)}{atraso}")
    return "\n".join(linhas) + "\n\n" + AJUDA


def tratar(pedido: str, agora: datetime | None = None) -> str | None:
    """Resposta pronta se o pedido for um comando de lembretes; None se não for."""
    agora = agora or datetime.now()
    pedido = pedido.strip()
    sem = _sem_acentos(pedido)
    if RE_LISTAR.search(sem):
        return listar(agora)
    for padrao, acao in ((RE_FEITO, "feito"), (RE_APAGAR, "apagar")):
        m = padrao.search(sem)
        if m:
            numero = int(next(g for g in m.groups() if g))
            itens = ler()
            alvo = next((i for i in itens if i["id"] == numero and not i.get("feito")), None)
            if alvo is None:
                return f"Não achei o item #{numero} entre os pendentes.\n\n" + listar(agora)
            if acao == "feito":
                alvo["feito"] = agora.isoformat(timespec="seconds")
                gravar(itens)
                return f"Concluído: **#{numero}** {alvo['texto']}"
            gravar([i for i in itens if i is not alvo])
            return f"Apagado: **#{numero}** {alvo['texto']}"
    m = RE_CRIAR_SEMPRE.search(sem)
    com_data = None if m else RE_CRIAR_COM_DATA.search(sem)
    if not m and not com_data:
        return None
    corpo = pedido[(m or com_data).end():]
    # "marca um lembrete pra mim, vai" não diz o quê: tirar o enchimento antes de olhar.
    corpo = re.sub(r"^(?:(?:para|pra|a)\s+)?mim\b[\s,]*", "", corpo, flags=re.I)
    corpo = re.sub(r"^(?:vai|ai|aí|por\s+favor)\b[\s,.!]*|[\s,]*\bpor\s+favor[.!]*$", "", corpo, flags=re.I)
    quando, texto = extrair_data(corpo, agora)
    if com_data and quando is None:
        return None  # "me lembra o que é X": é pergunta, vai para o modelo
    texto = texto[:MAX_TEXTO].strip()
    if not texto:
        return ("Faltou dizer o quê. Exemplos: `/lembrete amanhã às 9h ligar para o cliente` "
                "ou `/tarefa comprar cabo solar`.")
    itens = ler()
    novo = {"id": max([i["id"] for i in itens], default=0) + 1, "texto": texto,
            "quando": quando.isoformat(timespec="minutes") if quando else None,
            "criado": agora.isoformat(timespec="seconds"), "feito": None, "avisado": []}
    itens.append(novo)
    gravar(itens)
    if quando is None:
        return f"Tarefa anotada: **#{novo['id']}** {texto} (sem data).\n\n{AJUDA}"
    aviso = ("\n\nO aviso aparece na janela do LaLa no PC, se ela estiver aberta, e como "
             "notificação no celular, se o app tiver sido aberto depois de criado o lembrete.")
    if quando <= agora:
        aviso = "\n\nEssa data já passou; confira se entendi certo."
    return f"Lembrete criado: **#{novo['id']}** {texto}\n\nQuando: **{formatar(quando, agora)}**{aviso}"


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
    """Lista curta dos pendentes, para o modelo responder "o que tenho para amanhã?"."""
    agora = agora or datetime.now()
    itens = pendentes()[:maximo]
    return "\n".join(f"- #{i['id']} {i['texto']} — {formatar(_quando(i), agora)}" for i in itens)
