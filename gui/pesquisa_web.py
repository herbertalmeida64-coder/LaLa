"""Pesquisa na web para o LaLa: só leitura, só quando o usuário liga.

Buscador: a API oficial do Brave Search, se o usuário tiver posto a chave dele em
~/.openjarvis/brave_chave.txt; sem chave, o DuckDuckGo (que recusa buscas em série).

O que sai do PC quando a pesquisa está ligada:
- os termos da busca, para api.search.brave.com (ou html.duckduckgo.com), com o idioma dos
  resultados: no DuckDuckGo a região "kl" (br-pt em português, us-en em inglês); no Brave, só em
  inglês, search_lang=en e country=US (em português vai como sempre foi, sem esses campos);
- um GET a cada página lida (no máximo PAGINAS por pesquisa), com o cabeçalho Accept-Language
  do idioma atual (pt-BR ou en-US).

O que nunca acontece aqui: contas, chaves de API, cookies guardados, envio de
perfil/memória, execução de qualquer coisa que venha das páginas.

Endereços da rede interna, loopback e Tailscale são recusados, inclusive quando
uma página tenta redirecionar para eles. Só portas 80 e 443.
"""

from __future__ import annotations

import concurrent.futures
import html
import ipaddress
import os
import re
import socket
import threading
import time
import unicodedata
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlsplit

import httpx

import higiene
from idioma import atual, ingles, trad

BUSCA = "https://html.duckduckgo.com/html/"
BRAVE = "https://api.search.brave.com/res/v1/web/search"
# A chave da API do Brave fica neste arquivo, escrito pelo próprio usuário (uma linha).
ARQUIVO_CHAVE = Path(os.environ.get("OPENJARVIS_HOME") or (Path.home() / ".openjarvis")) / "brave_chave.txt"
INTERVALO = 6.0          # segundos, no mínimo, entre duas buscas no DuckDuckGo
INTERVALO_BRAVE = 1.1    # idem, na API do Brave
VALIDADE = 600.0         # segundos em que uma busca repetida não volta a sair do PC
CABECALHOS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) Gecko/20100101 Firefox/128.0",
    "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9",
    "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.6",
}
# Idioma pedido às páginas e aos buscadores, conforme o idioma atual do LaLa.
IDIOMA_PAGINAS = {"pt": "pt-BR,pt;q=0.9,en;q=0.6", "pt-PT": "pt-PT,pt;q=0.9,en;q=0.6", "en": "en-US,en;q=0.9"}
REGIAO_DDG = {"pt": "br-pt", "pt-PT": "pt-pt", "en": "us-en"}           # parâmetro "kl" do DuckDuckGo
# Brave Search: search_lang (idioma dos resultados) e country (país de onde vêm). Só em inglês;
# "en" e "US" são os valores-padrão documentados da API, então não há risco de recusa.
BRAVE_IDIOMA_EN = {"search_lang": "en", "country": "US"}
TEMPO = httpx.Timeout(7.0, connect=4.0)
PRAZO_PAGINA = 9.0       # segundos, no total, por página
MAX_BYTES = 600_000      # por página
MAX_SALTOS = 4           # redirecionamentos
RESULTADOS = 5           # resultados mostrados ao modelo
PAGINAS = 2              # páginas cujo texto é lido
LIMITE_PAGINA = 1300     # caracteres de cada página entregues ao modelo
LIMITE_TRECHO = 260


class Bloqueado(Exception):
    """Endereço ou conteúdo que a pesquisa se recusa a abrir."""


def verificar_url(url: str) -> str:
    """Aceita só http(s) para endereços públicos nas portas 80/443."""
    p = urlsplit(url)
    if p.scheme not in ("http", "https"):
        raise Bloqueado(trad("só http e https"))
    if p.username or p.password:
        raise Bloqueado(trad("endereço com credenciais"))
    if not p.hostname:
        raise Bloqueado(trad("endereço sem nome"))
    try:
        porta = p.port or (443 if p.scheme == "https" else 80)
    except ValueError as exc:
        raise Bloqueado(trad("porta inválida")) from exc
    if porta not in (80, 443):
        raise Bloqueado(trad("porta fora de 80/443"))
    try:
        infos = socket.getaddrinfo(p.hostname, porta, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise Bloqueado(trad("nome não encontrado")) from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if ip.version == 6 and ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        if not ip.is_global:
            raise Bloqueado(trad("endereço da rede interna"))
    return url


def _cabecalhos() -> dict:
    """CABECALHOS com o Accept-Language do idioma atual (em português, iguais a CABECALHOS)."""
    return {**CABECALHOS, "Accept-Language": IDIOMA_PAGINAS[atual()]}


def _obter(url: str, metodo: str = "GET", dados: dict | None = None) -> tuple[str, str]:
    """Baixa texto de um endereço público. Devolve (endereço final, texto)."""
    fim = time.monotonic() + PRAZO_PAGINA
    with httpx.Client(headers=_cabecalhos(), timeout=TEMPO, follow_redirects=False,
                      trust_env=False) as cliente:
        for _ in range(MAX_SALTOS + 1):
            verificar_url(url)
            with cliente.stream(metodo, url, data=dados) as r:
                if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
                    url = urljoin(url, r.headers["location"])
                    metodo, dados = "GET", None
                    continue
                if r.status_code != 200:
                    raise Bloqueado(trad("resposta {codigo}", codigo=r.status_code))
                tipo = r.headers.get("content-type", "").lower()
                if not any(t in tipo for t in ("text/html", "text/plain", "xhtml")):
                    raise Bloqueado(trad("não é uma página de texto"))
                partes, total = [], 0
                for bloco in r.iter_bytes():
                    partes.append(bloco)
                    total += len(bloco)
                    if total >= MAX_BYTES or time.monotonic() > fim:
                        break
                bruto = b"".join(partes)[:MAX_BYTES]
                try:
                    return url, bruto.decode(r.charset_encoding or "utf-8", errors="replace")
                except LookupError:
                    return url, bruto.decode("utf-8", errors="replace")
    raise Bloqueado(trad("redirecionamentos demais"))


def _limpar(fragmento: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragmento)).split())


def _sem_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower())
                   if unicodedata.category(c) != "Mn")


RE_LINK = re.compile(r"<a\b([^>]*\bclass=\"[^\"]*\bresult__a\b[^\"]*\"[^>]*)>(.*?)</a>", re.S)
RE_TRECHO = re.compile(r"<a\b[^>]*\bclass=\"[^\"]*\bresult__snippet\b[^\"]*\"[^>]*>(.*?)</a>", re.S)
RE_HREF = re.compile(r"\bhref=\"([^\"]+)\"")


_trinco = threading.Lock()
_ultima = 0.0
_guardadas: dict[tuple[str, str], tuple[float, dict]] = {}   # (idioma, consulta) -> (quando, saída)


def _candidatos(consulta: str) -> list[tuple[str, str, str]]:
    """(atributos do link, título, trecho) da página de resultados.

    Uma busca de cada vez, com um intervalo mínimo entre elas: o DuckDuckGo recusa
    buscas automáticas em série (resposta 202) e aqui não se tenta contornar isso.
    """
    global _ultima
    with _trinco:
        falta = INTERVALO - (time.monotonic() - _ultima)
        if falta > 0:
            time.sleep(falta)
        try:
            _, pagina = _obter(BUSCA, "POST", {"q": consulta, "kl": REGIAO_DDG[atual()]})
        finally:
            _ultima = time.monotonic()
    achados = []
    for bloco in re.split(r"<div[^>]+class=\"[^\"]*\bresult\b[^\"]*results_links", pagina)[1:]:
        link = RE_LINK.search(bloco)
        if link:
            trecho = RE_TRECHO.search(bloco)
            achados.append((link.group(1), link.group(2), trecho.group(1) if trecho else ""))
    return achados


def chave_brave() -> str:
    """A chave da API do Brave, lida do arquivo que só o usuário escreve. "" se não houver."""
    try:
        for linha in ARQUIVO_CHAVE.read_text(encoding="utf-8-sig").splitlines():
            linha = linha.strip()
            if linha and not linha.startswith("#"):
                return linha if re.fullmatch(r"[A-Za-z0-9_\-]{16,128}", linha) else ""
    except OSError:
        pass
    return ""


def buscador() -> str:
    """Nome do buscador em uso, para mostrar ao usuário."""
    return "Brave Search" if chave_brave() else "DuckDuckGo"


def _buscar_brave(consulta: str, chave: str, maximo: int) -> list[dict]:
    """API oficial do Brave Search. A chave vai só no cabeçalho, nunca em URL ou registro."""
    global _ultima
    verificar_url(BRAVE)
    with _trinco:
        falta = INTERVALO_BRAVE - (time.monotonic() - _ultima)
        if falta > 0:
            time.sleep(falta)
        params = {"q": consulta, "count": maximo, "text_decorations": "false", "extra_snippets": "false"}
        if ingles():
            params.update(BRAVE_IDIOMA_EN)
        try:
            with httpx.Client(timeout=TEMPO, follow_redirects=False, trust_env=False) as cliente:
                r = cliente.get(
                    BRAVE,
                    params=params,
                    headers={"X-Subscription-Token": chave, "Accept": "application/json"})
        finally:
            _ultima = time.monotonic()
    # As mensagens do Brave precisam conter "Brave": pesquisar() as reconhece por isso.
    if r.status_code in (401, 403, 422):  # 422 foi o que a API devolveu a uma chave falsa
        raise Bloqueado(trad("o Brave recusou o pedido (código {codigo}), o que costuma ser "
                             "chave inválida; confira o arquivo brave_chave.txt", codigo=r.status_code))
    if r.status_code == 429:
        raise Bloqueado(trad("o Brave avisou que o limite de buscas ou o crédito da conta acabou"))
    if r.status_code != 200:
        raise Bloqueado(trad("o Brave respondeu com o código {codigo}", codigo=r.status_code))
    try:
        itens = (r.json().get("web") or {}).get("results") or []
    except ValueError as exc:
        raise Bloqueado(trad("o Brave devolveu uma resposta que não entendi")) from exc
    resultados, vistos = [], set()
    for item in itens:
        url = str(item.get("url") or "")
        nome = urlsplit(url).hostname or ""
        if not nome or urlsplit(url).scheme not in ("http", "https") or url in vistos:
            continue
        vistos.add(url)
        resultados.append({
            "titulo": _limpar(str(item.get("title") or ""))[:140],
            "url": url,
            "site": nome.removeprefix("www."),
            "trecho": _limpar(str(item.get("description") or ""))[:LIMITE_TRECHO],
            "texto": "",
        })
        if len(resultados) >= maximo:
            break
    return resultados


def buscar(consulta: str, maximo: int = RESULTADOS) -> list[dict]:
    """Resultados do Brave (se houver chave) ou, sem chave, do DuckDuckGo."""
    chave = chave_brave()
    if chave:
        return _buscar_brave(consulta, chave, maximo)
    resultados, vistos = [], set()
    for atributos, titulo, resumo in _candidatos(consulta):
        href = RE_HREF.search(atributos)
        if not href:
            continue
        url = html.unescape(href.group(1))
        if url.startswith("//"):
            url = "https:" + url
        partes = urlsplit(url)
        if partes.hostname and partes.hostname.endswith("duckduckgo.com"):
            alvo = parse_qs(partes.query).get("uddg", [""])[0]
            if not alvo:
                continue  # anúncio ou link interno
            url = alvo
        nome = urlsplit(url).hostname or ""
        if not nome or nome.endswith("duckduckgo.com") or url in vistos:
            continue
        vistos.add(url)
        resultados.append({
            "titulo": _limpar(titulo)[:140],
            "url": url,
            "site": nome.removeprefix("www."),
            "trecho": _limpar(resumo)[:LIMITE_TRECHO],
            "texto": "",
        })
        if len(resultados) >= maximo:
            break
    return resultados


class _Texto(HTMLParser):
    IGNORAR = {"script", "style", "noscript", "svg", "nav", "header", "footer", "form", "aside",
               "iframe", "template", "button", "select", "figure"}
    BLOCOS = {"p", "li", "h1", "h2", "h3", "td", "blockquote", "pre", "dd"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.fora = 0        # profundidade dentro de marcas ignoradas
        self.dentro = 0      # profundidade dentro de blocos de texto
        self.atual: list[str] = []
        self.blocos: list[str] = []
        self.tudo: list[str] = []

    def handle_starttag(self, tag, attrs) -> None:
        if tag in self.IGNORAR:
            self.fora += 1
        elif tag in self.BLOCOS and not self.fora:
            self.dentro += 1

    def handle_endtag(self, tag) -> None:
        if tag in self.IGNORAR:
            self.fora = max(0, self.fora - 1)
        elif tag in self.BLOCOS and self.dentro:
            self.dentro -= 1
            if not self.dentro:
                texto = " ".join(" ".join(self.atual).split())
                self.atual = []
                if texto:
                    self.blocos.append(texto)

    def handle_data(self, data) -> None:
        if self.fora or not data.strip():
            return
        self.tudo.append(data)
        if self.dentro:
            self.atual.append(data)


def texto_da_pagina(pagina: str, consulta: str = "", limite: int = LIMITE_PAGINA) -> str:
    """Texto legível de uma página, preferindo os parágrafos que citam a consulta."""
    leitor = _Texto()
    try:
        leitor.feed(pagina)
    except Exception:  # noqa: BLE001 - HTML malformado
        pass
    paragrafos = [t for t in leitor.blocos if len(t) >= 60]
    if sum(len(t) for t in paragrafos) < 300:
        return " ".join(" ".join(leitor.tudo).split())[:limite]
    termos = {t for t in re.findall(r"\w{4,}", _sem_acentos(consulta))}
    pontos = [sum(1 for t in termos if t in _sem_acentos(p)) for p in paragrafos]
    ordem = sorted(range(len(paragrafos)), key=lambda i: (-pontos[i], i))
    escolhidos, usado = [], 0
    for i in ordem:
        if usado + len(paragrafos[i]) > limite and escolhidos:
            continue
        escolhidos.append(i)
        usado += len(paragrafos[i]) + 1
        if usado >= limite:
            break
    return "\n".join(paragrafos[i] for i in sorted(escolhidos))[:limite]


def _ler(resultado: dict, consulta: str) -> str:
    try:
        _, pagina = _obter(resultado["url"])
        return texto_da_pagina(pagina, consulta)
    except Exception:  # noqa: BLE001 - uma página que falha não derruba a pesquisa
        return ""


def pesquisar(consulta: str) -> dict:
    """Busca e lê as primeiras páginas. Devolve {"consulta", "resultados", "erro"}."""
    consulta = " ".join(consulta.split())[:200]
    saida = {"consulta": consulta, "resultados": [], "erro": ""}
    if not consulta:
        saida["erro"] = trad("consulta vazia")
        return saida
    # Os resultados dependem do idioma pedido ao buscador: a lembrança é separada por idioma.
    chave_guardada = (atual(), consulta.lower())
    guardada = _guardadas.get(chave_guardada)
    if guardada and time.monotonic() - guardada[0] < VALIDADE:
        return guardada[1]
    try:
        resultados = buscar(consulta)
    except Bloqueado as exc:
        if "Brave" in str(exc):
            saida["erro"] = str(exc)
        elif "202" in str(exc):
            saida["erro"] = trad("o DuckDuckGo recusou a busca por excesso de pedidos automáticos. "
                                 "Para uma pesquisa confiável, coloque a chave do Brave Search em "
                                 "brave_chave.txt (veja o INSTALACAO.md)")
        else:
            saida["erro"] = trad("o buscador recusou o pedido ({erro})", erro=exc)
        return saida
    except httpx.HTTPError as exc:
        saida["erro"] = trad("sem acesso ao buscador ({tipo})", tipo=type(exc).__name__)
        return saida
    if not resultados:
        saida["erro"] = trad("o buscador não devolveu resultados")
        return saida
    candidatos = resultados[: PAGINAS + 2]
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(candidatos)) as grupo:
        textos = list(grupo.map(lambda r: _ler(r, consulta), candidatos))
    lidas = 0
    for resultado, texto in zip(candidatos, textos):
        if texto and lidas < PAGINAS:
            resultado["texto"] = texto
            lidas += 1
    saida["resultados"] = resultados
    _guardadas[chave_guardada] = (time.monotonic(), saida)
    return saida


def bloco_para_modelo(pesquisa: dict) -> str:
    """Os resultados em texto, numerados, para acompanhar a pergunta (no idioma atual)."""
    linhas = [trad("[Resultados de uma pesquisa na web feita agora pelo sistema. Consulta: \"{consulta}\"]",
                   consulta=pesquisa["consulta"])]
    limpo = higiene.limpar_invisiveis  # texto de fora: sem TAG, largura zero nem bidi antes do modelo
    for n, r in enumerate(pesquisa["resultados"], 1):
        linhas.append(f"[{n}] {limpo(r['titulo'])} ({r['site']})")
        if r["trecho"]:
            linhas.append(trad("Resumo do buscador: {trecho}", trecho=limpo(r["trecho"])))
        if r["texto"]:
            linhas.append(trad("Texto da página: {pagina}", pagina=limpo(r["texto"])))  # "texto" é o 1º parâmetro de trad()
    linhas.append(trad("[Fim dos resultados]"))
    return "\n".join(linhas)


def fontes_em_texto(pesquisa: dict) -> str:
    linhas = [f"{n}. {r['titulo']} — {r['url']}" for n, r in enumerate(pesquisa["resultados"], 1)]
    return trad("**Fontes**") + "\n" + "\n".join(linhas)
