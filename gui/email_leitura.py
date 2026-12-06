"""E-mail do LaLa: SÓ LEITURA, por IMAP, com a senha de app que o usuário grava.

O que este módulo faz: lista os e-mails da caixa de entrada e lê o texto de um deles.
O que ele não faz, por construção: enviar, responder, apagar, mover ou marcar como lido.
A caixa é aberta em modo somente leitura e as mensagens são lidas com BODY.PEEK, que
não muda nada no servidor. Não existe código de SMTP aqui.

A conta fica em ~/.openjarvis/email_conta.txt, escrito pelo próprio usuário:
    linha 1: o endereço de e-mail
    linha 2: a senha de app (não é a senha normal da conta)
    linha 3 (opcional): o servidor IMAP, se não for Gmail
Nada do conteúdo dos e-mails é gravado em disco por este módulo.
Os pedidos são entendidos em português e em inglês; as mensagens saem no idioma atual.
"""

from __future__ import annotations

import email
import email.policy
import html
import imaplib
import os
import re
import ssl
import unicodedata
from datetime import datetime
from email.header import decode_header, make_header
from email.utils import parseaddr, parsedate_to_datetime
from pathlib import Path

import idioma
from idioma import N_, trad

ARQUIVO = Path(os.environ.get("OPENJARVIS_HOME") or (Path.home() / ".openjarvis")) / "email_conta.txt"
SERVIDORES = {"gmail.com": "imap.gmail.com", "googlemail.com": "imap.gmail.com"}
MARCA = "✉ "             # toda resposta com conteúdo de e-mail começa assim
MAX_LISTA = 10
MAX_BYTES = 200_000      # de cada mensagem, no máximo
MAX_TEXTO = 3500         # caracteres do corpo entregues ao modelo
TEMPO = 20

_ultima_lista: list[bytes] = []  # UIDs da última listagem, na ordem mostrada


class ErroEmail(Exception):
    """Mensagem já pronta para mostrar ao usuário."""


def _sem_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower())
                   if unicodedata.category(c) != "Mn")


# ---- o que o usuário pediu ------------------------------------------------------
RE_ESCREVER = re.compile(r"\b(escrev\w*|redig\w*|redij\w*|envi\w*|mand\w*|respond\w*|rascunh\w*|"
                         r"modelo\s+de|exemplo\s+de|como\s+\w+)\b")
RE_ABRIR = re.compile(r"^/e-?mails?\s+#?(\d{1,2})\s*$|"
                      r"\b(?:abr[ae]|abrir|leia|ler|le|resum\w+|mostr[ae]r?)\b.{0,20}\be-?mail\s+"
                      r"(?:numero\s+)?#?(\d{1,2})\b")
RE_RESUMO = re.compile(r"^/e-?mails?\s+resum\w*|\bresum\w+\b.{0,40}\be-?mails\b")
RE_LISTAR = re.compile(
    r"^/e-?mails?\s*(?:novos?|nao\s+lidos?)?\s*$|"
    r"\b(?:verifi\w+|chec\w+|cheque|olh[ae]r?|ver|veja|mostr[ae]r?|list[ae]r?|leia|ler|tenho|"
    r"chegou|chegaram|quais|algum|novos?)\b.{0,40}\be-?mails?\b|"
    r"\b(?:caixa\s+de\s+entrada|meus\s+e-?mails)\b")

# Os mesmos pedidos em inglês ("/emails summary" já chega como "/emails resumo").
RE_ESCREVER_EN = re.compile(r"\b(writ\w*|draft\w*|send(?:s|ing)?|repl(?:y|ies|ied|ying)|compos(?:e|ing)|"
                            r"template\s+for|example\s+of|how\s+(?:to|do|can|should|would)\b)")
RE_ABRIR_EN = re.compile(r"\b(?:open|read|show|summari[sz]e|display)\b.{0,20}\be-?mail\s+"
                         r"(?:number\s+|no\.?\s+)?#?(\d{1,2})\b")
RE_RESUMO_EN = re.compile(r"^/e-?mails?\s+summar\w*|\bsummar\w+\b.{0,40}\be-?mails\b|\b(?:inbox|e-?mail)\s+summary\b")
# Estreito de propósito: "new e-mail address", "e-mail policy" e "inbox zero" são conversa, não pedido de leitura.
_NAO_CAIXA_EN = (r"(?!\s+(?:address|addresses|policy|signature|template|format|etiquette|marketing|campaign|list|"
                 r"client|server|account|provider))")
RE_LISTAR_EN = re.compile(
    r"^/e-?mails?\s*(?:new|unread)\s*$|"
    r"\b(?:check|show|list|read|see|open|look\s+at)\s+(?:my|the|new|unread|latest|recent|\s)*(?:e-?mails?|inbox)\b"
    + _NAO_CAIXA_EN + r"|"
    r"\b(?:any|new|unread)\s+(?:new\s+|unread\s+)?e-?mails\b|"
    r"\b(?:did\s+i\s+(?:get|receive)|have\s+i\s+(?:got|gotten|received)|do\s+i\s+have)\b.{0,20}\be-?mails?\b"
    + _NAO_CAIXA_EN + r"|"
    r"\bmy\s+(?:inbox|e-?mails?)\b" + _NAO_CAIXA_EN)


def interpretar(pedido: str) -> tuple[str, int] | None:
    """("abrir", n) | ("resumo", 0) | ("listar", 0) | None se não for sobre ler e-mail."""
    sem = _sem_acentos(pedido.strip())
    # Os padrões em inglês só valem com o LaLa em inglês: em português, um texto em inglês colado na conversa
    # (com "e-mail" ou "inbox" no meio) é conversa para o modelo, como sempre foi.
    en = idioma.ingles()
    if not re.search(r"e-?mail|caixa\s+de\s+entrada" + (r"|inbox" if en else ""), sem):
        return None
    m = RE_ABRIR.search(sem) or (en and RE_ABRIR_EN.search(sem))
    if m:
        return "abrir", int(next(g for g in m.groups() if g))
    resumo = RE_RESUMO.search(sem) or (en and RE_RESUMO_EN.search(sem))
    listar_ = RE_LISTAR.search(sem) or (en and RE_LISTAR_EN.search(sem))
    if sem.startswith("/"):
        return ("resumo", 0) if resumo else (("listar", 0) if listar_ else None)
    if RE_ESCREVER.search(sem) or (en and RE_ESCREVER_EN.search(sem)):
        return None  # pedir ajuda para escrever um e-mail é conversa normal
    if resumo:
        return "resumo", 0
    if listar_:
        return "listar", 0
    return None


# ---- conta e ligação -------------------------------------------------------------
def conta() -> tuple[str, str, str] | None:
    """(endereço, senha de app, servidor) ou None se o arquivo não existir ou estiver incompleto."""
    try:
        linhas = [l.strip() for l in ARQUIVO.read_text(encoding="utf-8-sig").splitlines()
                  if l.strip() and not l.strip().startswith("#")]
    except OSError:
        return None
    if len(linhas) < 2 or "@" not in linhas[0]:
        return None
    endereco = linhas[0]
    senha = linhas[1].replace(" ", "")  # o Google mostra a senha de app em blocos de 4
    servidor = linhas[2] if len(linhas) > 2 else SERVIDORES.get(endereco.rsplit("@", 1)[1].lower(), "")
    if not senha or not re.fullmatch(r"[A-Za-z0-9.\-]+", servidor or ""):
        return None
    return endereco, senha, servidor


COMO_CONFIGURAR = N_(
    "Ainda não tenho acesso ao seu e-mail. Para ligar (só leitura):\n\n"
    "1. Na sua conta Google, ative a verificação em duas etapas e crie uma **senha de app** "
    "(myaccount.google.com/apppasswords).\n"
    "2. No PC, crie o arquivo `email_conta.txt` na pasta `.openjarvis` do seu usuário, com o "
    "endereço na primeira linha e a senha de app na segunda.\n\n"
    "Não me mande a senha pelo chat. Eu só leio: não envio, não apago e não marco como lido."
)


def _ligar() -> imaplib.IMAP4_SSL:
    dados = conta()
    if dados is None:
        raise ErroEmail(trad(COMO_CONFIGURAR))
    endereco, senha, servidor = dados
    try:
        caixa = imaplib.IMAP4_SSL(servidor, 993, ssl_context=ssl.create_default_context(), timeout=TEMPO)
    except (OSError, imaplib.IMAP4.error) as exc:
        raise ErroEmail(trad("Não consegui ligar ao servidor de e-mail ({tipo}).",
                             tipo=type(exc).__name__)) from None
    try:
        caixa.login(endereco, senha)
    except imaplib.IMAP4.error:
        try:
            caixa.shutdown()
        except Exception:  # noqa: BLE001
            pass
        # A mensagem do servidor não é repetida: pode trazer dados da conta.
        raise ErroEmail(trad("O servidor recusou o acesso. Confira o endereço e a senha de app em "
                             "`email_conta.txt` (tem de ser uma senha de app, não a senha normal).")) from None
    estado, _ = caixa.select("INBOX", readonly=True)
    if estado != "OK":
        _fechar(caixa)
        raise ErroEmail(trad("Não consegui abrir a caixa de entrada em modo de leitura."))
    return caixa


def _fechar(caixa) -> None:
    for acao in (caixa.close, caixa.logout):
        try:
            acao()
        except Exception:  # noqa: BLE001
            pass


# ---- leitura ---------------------------------------------------------------------
def _cabecalho(valor) -> str:
    try:
        return " ".join(str(make_header(decode_header(str(valor or "")))).split())
    except Exception:  # noqa: BLE001
        return " ".join(str(valor or "").split())


def _quando(valor: str) -> str:
    try:
        data = parsedate_to_datetime(valor).astimezone().replace(tzinfo=None)
    except Exception:  # noqa: BLE001
        return ""
    dias = (datetime.now().date() - data.date()).days
    if dias == 0:
        return trad("hoje {hora}", hora=f"{data:%H:%M}")
    if dias == 1:
        return trad("ontem {hora}", hora=f"{data:%H:%M}")
    return idioma.data_curta(data)   # pt "06/12 09:57" / en "Dec 6, 09:57"


def _texto_do_corpo(mensagem) -> str:
    simples, rico = "", ""
    for parte in mensagem.walk():
        if parte.get_content_maintype() == "multipart" or parte.get_filename():
            continue
        tipo = parte.get_content_type()
        if tipo not in ("text/plain", "text/html"):
            continue
        try:
            conteudo = parte.get_content()
        except Exception:  # noqa: BLE001
            dados = parte.get_payload(decode=True) or b""
            conteudo = dados.decode("utf-8", errors="replace")
        if tipo == "text/plain" and not simples:
            simples = str(conteudo)
        elif tipo == "text/html" and not rico:
            rico = str(conteudo)
    if not simples.strip() and rico:
        rico = re.sub(r"(?is)<(script|style|head)\b.*?</\1>", " ", rico)
        rico = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</li>", "\n", rico)
        simples = html.unescape(re.sub(r"<[^>]+>", " ", rico))
    simples = re.sub(r"https?://\S{60,}", "[link]", simples)   # links de rastreio enormes
    simples = re.sub(r"[ \t​‌\xa0]+", " ", simples)
    simples = re.sub(r"\n\s*\n\s*(\n\s*)+", "\n\n", simples)
    return simples.strip()[:MAX_TEXTO]


def _buscar_cabecalhos(caixa, uids: list[bytes]) -> list[dict]:
    itens = []
    for uid in uids:
        estado, dados = caixa.uid("FETCH", uid, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
        bruto = next((d[1] for d in dados or [] if isinstance(d, tuple)), b"") if estado == "OK" else b""
        m = email.message_from_bytes(bruto, policy=email.policy.compat32)
        nome, endereco = parseaddr(_cabecalho(m.get("From")))
        itens.append({"uid": uid, "de": (nome or endereco or trad("(sem remetente)"))[:60],
                      "assunto": (_cabecalho(m.get("Subject")) or trad("(sem assunto)"))[:110],
                      "quando": _quando(str(m.get("Date") or ""))})
    return itens


def listar() -> tuple[list[dict], bool]:
    """(mensagens mais recentes primeiro, True se são as não lidas). Não muda nada no servidor."""
    global _ultima_lista
    caixa = _ligar()
    try:
        estado, dados = caixa.uid("SEARCH", None, "UNSEEN")
        uids = dados[0].split() if estado == "OK" and dados and dados[0] else []
        nao_lidas = bool(uids)
        if not uids:
            estado, dados = caixa.uid("SEARCH", None, "ALL")
            uids = dados[0].split() if estado == "OK" and dados and dados[0] else []
        uids = list(reversed(uids[-MAX_LISTA:]))
        itens = _buscar_cabecalhos(caixa, uids)
        _ultima_lista = uids
        for item in itens:
            item["total"] = len(dados[0].split()) if nao_lidas else 0
        return itens, nao_lidas
    except (imaplib.IMAP4.error, OSError) as exc:
        raise ErroEmail(trad("A leitura da caixa de entrada falhou ({tipo}).", tipo=type(exc).__name__)) from None
    finally:
        _fechar(caixa)


def abrir(numero: int) -> dict:
    """Cabeçalho e texto do e-mail número N da última lista. Não o marca como lido."""
    if not _ultima_lista:
        listar()
    if not 1 <= numero <= len(_ultima_lista):
        raise ErroEmail(trad("Não tenho um e-mail número {numero} na última lista. Peça `/emails` de novo.",
                             numero=numero))
    uid = _ultima_lista[numero - 1]
    caixa = _ligar()
    try:
        item = _buscar_cabecalhos(caixa, [uid])[0]
        estado, dados = caixa.uid("FETCH", uid, f"(BODY.PEEK[]<0.{MAX_BYTES}>)")
        bruto = next((d[1] for d in dados or [] if isinstance(d, tuple)), b"") if estado == "OK" else b""
        mensagem = email.message_from_bytes(bruto, policy=email.policy.default)
        item["texto"] = _texto_do_corpo(mensagem)
        return item
    except (imaplib.IMAP4.error, OSError) as exc:
        raise ErroEmail(trad("Não consegui ler esse e-mail ({tipo}).", tipo=type(exc).__name__)) from None
    finally:
        _fechar(caixa)


def com_trechos(maximo: int = 6, tamanho: int = 350) -> list[dict]:
    """Os e-mails mais recentes da lista, com o começo do texto de cada um (para resumir)."""
    itens, _ = listar()
    saida = []
    for n, item in enumerate(itens[:maximo], 1):
        try:
            item["texto"] = abrir(n)["texto"][:tamanho]
        except ErroEmail:
            item["texto"] = ""
        saida.append(item)
    return saida


def lista_em_texto(itens: list[dict], nao_lidas: bool) -> str:
    if not itens:
        return MARCA + trad("A caixa de entrada está vazia.")
    total = itens[0].get("total") or len(itens)
    if not nao_lidas:
        titulo = trad("**Nenhum e-mail não lido. Estes são os mais recentes:**")
    elif total != 1:
        titulo = trad("**Caixa de entrada: {total} não lidos**", total=total)
    else:
        titulo = trad("**Caixa de entrada: {total} não lido**", total=total)
    linhas = [MARCA + titulo, ""]
    for n, i in enumerate(itens, 1):
        linhas.append(f"{n}. **{i['de']}** — {i['assunto']}" + (f" ({i['quando']})" if i["quando"] else ""))
    if nao_lidas and total > len(itens):
        linhas.append("\n" + trad("Mostrei os {n} mais recentes.", n=len(itens)))
    linhas.append("\n" + trad("Para abrir um: `/email 2`. Para um resumo de todos: `/emails resumo`. "
                              "Eu só leio: nada é marcado como lido, respondido ou apagado."))
    return "\n".join(linhas)
