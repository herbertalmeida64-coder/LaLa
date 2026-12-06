"""Controle do PC pelo LaLa: uma lista FECHADA de ações, entendidas por regras.

Princípios (ver INSTALACAO.md):
- Quem dispara uma ação é só a mensagem que o usuário escreveu. O texto do modelo, de uma
  página da web ou de um e-mail nunca passa por aqui, então não consegue mandar no PC.
- Não existe terminal livre, nem mouse/teclado livres, nem linha de comando montada com
  texto do usuário: cada ação chama uma função fixa do Windows.
- Desligado por omissão. O interruptor fica na janela do LaLa no PC (o celular não o liga).
- Ações que atrapalham (bloquear, suspender, desligar, reiniciar, fechar janela) pedem "sim".
- Tudo o que é executado fica em ~/.openjarvis/acoes.log.
"""

from __future__ import annotations

import ctypes
import difflib
import json
import os
import re
import shutil
import subprocess
import time
import unicodedata
import webbrowser
from ctypes import wintypes
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus

PASTA = Path(os.environ.get("OPENJARVIS_HOME") or (Path.home() / ".openjarvis"))
ARQUIVO_CONFIG = PASTA / "controle_pc.json"
ARQUIVO_LOG = PASTA / "acoes.log"
VALIDADE_CONFIRMACAO = 90  # segundos
SIMULAR = False            # os testes ligam isto: nada é executado, só descrito

_pendente: dict | None = None


def _sem_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower())
                   if unicodedata.category(c) != "Mn")


# ---- interruptor -------------------------------------------------------------
def ativo() -> bool:
    try:
        return bool(json.loads(ARQUIVO_CONFIG.read_text(encoding="utf-8")).get("ativo"))
    except (OSError, ValueError):
        return False


def definir_ativo(valor: bool) -> None:
    PASTA.mkdir(parents=True, exist_ok=True)
    ARQUIVO_CONFIG.write_text(json.dumps({"ativo": bool(valor)}), encoding="utf-8")


def _registrar(texto: str) -> None:
    try:
        with open(ARQUIVO_LOG, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}\t{'SIMULADO ' if SIMULAR else ''}{texto}\n")
    except OSError:
        pass


# ---- catálogo: programas, pastas e sites ---------------------------------------
PROGRAMAS_FIXOS = {
    "calculadora": "calc.exe", "bloco de notas": "notepad.exe", "notepad": "notepad.exe",
    "paint": "mspaint.exe", "explorador de arquivos": "explorer.exe", "explorador": "explorer.exe",
    "gerenciador de tarefas": "taskmgr.exe", "configuracoes": "ms-settings:",
    "configuracoes do windows": "ms-settings:", "ferramenta de captura": "ms-screenclip:",
    "terminal": "wt.exe", "relogio": "ms-clock:", "calendario": "outlookcal:",
    "loja": "ms-windows-store:", "fotos": "ms-photos:", "camera": "microsoft.windows.camera:",
}
APELIDOS = {"calc": "calculadora", "notas": "bloco de notas", "bloco": "bloco de notas",
            "arquivos": "explorador de arquivos", "explorer": "explorador de arquivos",
            "ajustes": "configuracoes", "definicoes": "configuracoes", "vscode": "visual studio code",
            "vs code": "visual studio code", "code": "visual studio code", "chrome": "google chrome",
            "edge": "microsoft edge", "powerpoint": "powerpoint",
            "ppt": "powerpoint", "word": "word", "excel": "excel", "zap": "whatsapp"}
IGNORAR_ATALHO = re.compile(r"uninstall|desinstal|remov|readme|leia-?me|license|licenca|help|ajuda|"
                            r"website|site\b|manual|documenta|release notes|changelog|update|"
                            r"repair|report|debug|safe mode|command prompt|prompt de comando")
PASTAS = {
    "documentos": "Documents", "meus documentos": "Documents", "downloads": "Downloads",
    "transferencias": "Downloads", "area de trabalho": "Desktop", "desktop": "Desktop",
    "imagens": "Pictures", "fotos": "Pictures", "musicas": "Music", "musica": "Music",
    "videos": "Videos", "onedrive": "OneDrive", "usuario": "",
}
SITES = {
    "youtube": "https://www.youtube.com", "google": "https://www.google.com",
    "gmail": "https://mail.google.com", "whatsapp web": "https://web.whatsapp.com",
    "github": "https://github.com", "netflix": "https://www.netflix.com",
    "spotify web": "https://open.spotify.com", "google maps": "https://maps.google.com",
    "maps": "https://maps.google.com", "google drive": "https://drive.google.com",
    "drive": "https://drive.google.com", "google agenda": "https://calendar.google.com",
    "tradutor": "https://translate.google.com", "wikipedia": "https://pt.wikipedia.org",
    "navegador": "https://www.google.com", "internet": "https://www.google.com",
}
_atalhos: dict[str, str] | None = None


def atalhos() -> dict[str, str]:
    """Programas do Menu Iniciar: nome sem acentos -> caminho do atalho (.lnk)."""
    global _atalhos
    if _atalhos is None:
        achados: dict[str, str] = {}
        raizes = [Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Microsoft/Windows/Start Menu/Programs",
                  Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs"]
        for raiz in raizes:
            try:
                for lnk in raiz.rglob("*.lnk"):
                    nome = _sem_acentos(lnk.stem).strip()
                    if nome and not IGNORAR_ATALHO.search(nome):
                        achados.setdefault(nome, str(lnk))
            except OSError:
                pass
        _atalhos = achados
    return _atalhos


def achar_programa(nome: str) -> tuple[str, str] | list[str] | None:
    """(nome, alvo) se achou um só; lista de nomes se ficou em dúvida; None se nada."""
    nome = re.sub(r"^(?:o|a|os|as|meu|minha|programa|aplicativo|app)\s+", "", _sem_acentos(nome).strip())
    nome = re.sub(r"^(?:o|a|programa|aplicativo|app)\s+", "", nome).strip(" .!?")
    if not nome:
        return None
    nome = APELIDOS.get(nome, nome)
    if nome in PROGRAMAS_FIXOS:
        return nome, PROGRAMAS_FIXOS[nome]
    todos = atalhos()
    if nome in todos:
        return nome, todos[nome]
    palavra = [n for n in todos if re.search(r"(?<!\w)" + re.escape(nome) + r"(?!\w)", n)]
    if len(palavra) == 1:
        return palavra[0], todos[palavra[0]]
    if len(palavra) > 1:
        curtos = sorted(palavra, key=len)
        # "excel" -> "excel" e "excel 2016 tools": o nome mais curto que começa igual ganha.
        if curtos[0].startswith(nome) and (len(curtos) == 1 or len(curtos[0]) < len(curtos[1])):
            return curtos[0], todos[curtos[0]]
        return curtos[:5]
    # Só erros de digitação ("exel"): com corte mais frouxo, "visual studio code" abria o "visual studio".
    perto = difflib.get_close_matches(nome, list(todos) + list(PROGRAMAS_FIXOS), n=3, cutoff=0.86)
    if len(perto) == 1:
        return perto[0], PROGRAMAS_FIXOS.get(perto[0]) or todos[perto[0]]
    return perto or None


def achar_pasta(nome: str) -> tuple[str, Path] | None:
    nome = re.sub(r"^(?:de|do|da|dos|das|meus|minhas|os|as|o|a)\s+", "", _sem_acentos(nome).strip(" .!?"))
    if re.fullmatch(r"(?:pasta\s+d[ae]s?\s+)?planilhas?(?:\s+d[oa]\s+(?:jarvis|lala))?", nome):
        return "planilhas do LaLa", PASTA / "planilhas"
    if nome in ("jarvis", "do jarvis", "openjarvis"):
        return "pasta do LaLa", PASTA
    if nome not in PASTAS:
        return None
    base = Path.home()
    if nome == "onedrive":
        caminho = Path(os.environ.get("OneDrive") or base / "OneDrive")
    else:
        caminho = base / PASTAS[nome] if PASTAS[nome] else base
        um = Path(os.environ.get("OneDrive") or "") / PASTAS[nome] if PASTAS[nome] else None
        if not caminho.is_dir() and um and um.is_dir():
            caminho = um
    return nome, caminho


# ---- executores: funções fixas do Windows ---------------------------------------
VK = {"vol_mais": 0xAF, "vol_menos": 0xAE, "mudo": 0xAD, "tocar": 0xB3, "proxima": 0xB0,
      "anterior": 0xB1}


def _tecla(codigo: int, vezes: int = 1) -> None:
    if SIMULAR:
        return
    for _ in range(vezes):
        ctypes.windll.user32.keybd_event(codigo, 0, 0, 0)
        ctypes.windll.user32.keybd_event(codigo, 0, 2, 0)
        time.sleep(0.012)


def _abrir(alvo: str) -> None:
    if not SIMULAR:
        os.startfile(alvo)  # noqa: S606 - alvo vem só do catálogo acima


def _janelas(trecho: str) -> list[tuple[int, str]]:
    """Janelas visíveis cujo título contém o trecho (sem acentos)."""
    achadas: list[tuple[int, str]] = []
    user32 = ctypes.windll.user32
    tipo = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cada(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            n = user32.GetWindowTextLengthW(hwnd)
            if n:
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                if trecho in _sem_acentos(buf.value):
                    achadas.append((hwnd, buf.value))
        return True

    user32.EnumWindows(tipo(cada), 0)
    return achadas


def _estado_do_pc() -> str:
    linhas = []

    class Energia(ctypes.Structure):
        _fields_ = [("ac", ctypes.c_byte), ("flag", ctypes.c_byte), ("pct", ctypes.c_byte),
                    ("res", ctypes.c_byte), ("vida", wintypes.DWORD), ("total", wintypes.DWORD)]

    class Memoria(ctypes.Structure):
        _fields_ = [("tam", wintypes.DWORD), ("carga", wintypes.DWORD)] + [
            (n, ctypes.c_ulonglong) for n in ("total", "livre", "pt", "pl", "vt", "vl", "ve")]

    e = Energia()
    if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(e)) and 0 <= e.pct <= 100:
        linhas.append(f"- **Bateria:** {e.pct}% ({'na tomada' if e.ac == 1 else 'na bateria'})")
    m = Memoria()
    m.tam = ctypes.sizeof(m)
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        usado = (m.total - m.livre) / 2**30
        linhas.append(f"- **Memória:** {usado:.1f} de {m.total / 2**30:.1f} GB em uso ({m.carga}%)")
    try:
        d = shutil.disk_usage(Path.home().anchor)
        linhas.append(f"- **Disco {Path.home().anchor[:2]}** {d.free / 2**30:.0f} GB livres de {d.total / 2**30:.0f} GB")
    except OSError:
        pass
    try:
        saida = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu",
             "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=6,
            creationflags=0x08000000).stdout.strip().splitlines()
        if saida:
            nome, uso, usada, total, temp = [p.strip() for p in saida[0].split(",")]
            linhas.append(f"- **Placa de vídeo:** {nome}, {uso}% de uso, "
                          f"{int(usada) / 1024:.1f} de {int(total) / 1024:.1f} GB de VRAM, {temp} °C")
    except Exception:  # noqa: BLE001
        pass
    return "**Estado do PC**\n\n" + "\n".join(linhas)


def executar(acao: str, **a) -> str:
    """Executa UMA ação do catálogo e devolve a frase de resposta."""
    _registrar(f"{acao} {json.dumps(a, ensure_ascii=False, default=str)}")
    if acao == "abrir_programa":
        _abrir(a["alvo"])
        return f"Abri **{a['nome']}**."
    if acao == "abrir_pasta":
        if not SIMULAR and not Path(a["caminho"]).is_dir():
            return f"A pasta {a['nome']} não existe neste PC."
        _abrir(str(a["caminho"]))
        return f"Abri a pasta **{a['nome']}**."
    if acao == "abrir_site":
        if not SIMULAR:
            webbrowser.open(a["url"])
        return f"Abri no navegador: {a['url']}"
    if acao == "volume":
        if a["modo"] == "definir":
            _tecla(VK["vol_menos"], 50)
            _tecla(VK["vol_mais"], round(a["valor"] / 2))
            return f"Volume em {round(a['valor'] / 2) * 2}%."
        if a["modo"] == "mudo":
            _tecla(VK["mudo"])
            return "Alternei o mudo (com som ↔ sem som)."
        passos = max(1, min(25, round(a.get("valor", 10) / 2)))
        _tecla(VK["vol_mais" if a["modo"] == "mais" else "vol_menos"], passos)
        return f"Volume {'aumentado' if a['modo'] == 'mais' else 'diminuído'} em {passos * 2}%."
    if acao == "midia":
        _tecla(VK[a["tecla"]])
        return {"tocar": "Alternei tocar/pausar.", "proxima": "Próxima faixa.",
                "anterior": "Faixa anterior."}[a["tecla"]]
    if acao == "estado":
        return _estado_do_pc()
    if acao == "bloquear":
        if not SIMULAR:
            ctypes.windll.user32.LockWorkStation()
        return "Tela bloqueada."
    if acao == "suspender":
        if not SIMULAR:
            ctypes.windll.powrprof.SetSuspendState(0, 0, 0)
        return "Suspendendo o PC. O LaLa fica fora do ar até ele acordar."
    if acao in ("desligar", "reiniciar"):
        if not SIMULAR:
            subprocess.run(["shutdown", "/s" if acao == "desligar" else "/r", "/t", "60"],
                           creationflags=0x08000000, timeout=10, check=False)
        return (f"O PC vai {acao} em 60 segundos. Para desistir, escreva **cancelar desligamento**. "
                "Depois disso o LaLa fica fora do ar até alguém ligar o PC.")
    if acao == "cancelar_desligamento":
        if not SIMULAR:
            subprocess.run(["shutdown", "/a"], creationflags=0x08000000, timeout=10, check=False)
        return "Desligamento cancelado (se havia um marcado)."
    if acao == "fechar_janela":
        if not SIMULAR:
            for hwnd, _ in a["janelas"]:
                ctypes.windll.user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE: fecha com educação
        return ("Pedi para fechar: " + "; ".join(t for _, t in a["janelas"]) +
                ". Se houver algo sem salvar, o programa pergunta antes.")
    return "Ação desconhecida."


# ---- entender o pedido ---------------------------------------------------------
PREFIXO = (r"^(?:/pc\s+)?(?:(?:jarvis|lala|la\s+la)[,:]?\s+)?(?:por\s+favor[,:]?\s+)?(?:(?:voce\s+)?(?:pode|consegue|poderia)\s+)?"
           r"(?:quero\s+que\s+(?:voce\s+)?)?(?:me\s+)?")
ALVO_PC = r"(?:pc|computador|notebook|laptop|maquina|windows)"
AJUDA = (
    "**O que eu sei fazer no PC**\n\n"
    "- Abrir programas: `abra a calculadora`, `abre o Excel`\n"
    "- Abrir pastas: `abra a pasta Downloads`, `abra as planilhas do LaLa`\n"
    "- Abrir sites: `abra o YouTube`, `abra o site exemplo.com`, `pesquise cabo solar no Google`\n"
    "- Som: `aumenta o volume`, `volume em 30`, `silencia`\n"
    "- Mídia: `pausa a música`, `próxima música`\n"
    "- Estado: `como está o PC?`, `quanta bateria tem?`\n"
    "- Com confirmação: `bloqueia a tela`, `suspende o PC`, `desliga o PC`, `reinicia o PC`, "
    "`fecha o Bloco de Notas`\n\n"
    "Não faço sozinho: digitar ou clicar por você, mexer em arquivos, instalar programas, rodar "
    "comandos. Para acionar botões de um aplicativo liberado, com a sua aprovação: `/fazer`."
)
DESLIGADO = ("O controle do PC está desligado. Para ligar, use o interruptor **Controlar o PC** "
             "na janela do LaLa, no computador. (Do celular não dá para ligar, de propósito.)")
RE_PERGUNTA = re.compile(r"^(?:como|por\s*que|porque|o\s+que|qual|quais|quando|onde|quem|"
                         r"sera\s+que|e\s+possivel|da\s+para|da\s+pra|existe|voce\s+sabe)\b")
SENSIVEIS = {"bloquear": "bloquear a tela", "suspender": "suspender o PC", "desligar": "desligar o PC",
             "reiniciar": "reiniciar o PC"}


def interpretar(pedido: str) -> tuple[str, dict] | str | None:
    """(ação, argumentos) | texto pronto (ajuda, dúvida) | None se não é um pedido para o PC."""
    s = _sem_acentos(pedido.strip()).rstrip(" .!?")
    if s in ("/pc", "/pc ajuda", "o que voce sabe fazer no pc", "o que voce consegue fazer no pc"):
        return AJUDA
    forcado = s.startswith("/pc ")
    s = re.sub(PREFIXO, "", s).strip()
    if not s or len(s) > 140:
        return None

    # estado do PC (perguntas são bem-vindas aqui, menos as que são sobre outra coisa)
    fora = re.search(r"\b(?:cust\w+|preco|compr\w+|vale|carro|moto|celular|telefone|litio|kwh|ddr\d?|"
                     r"melhor|pior|diferenca|funciona|serve|significa)\b", s)
    if not fora and re.search(r"\b(?:bateria|memoria\s+ram|\bram\b|espaco\s+(?:em|no|de)\s+disco|espaco\s+livre|"
                 r"placa\s+de\s+video|\bgpu\b|\bvram\b)\b", s) and re.search(
                     r"\b(?:quant[oa]s?|como\s+(?:esta|ta|anda)|qual|nivel|uso|tem|sobr\w+|status|estado|mostr\w+|ver)\b", s):
        return "estado", {}
    if re.search(r"\b(?:como\s+(?:esta|ta|anda)|status|estado|situacao)\b.{0,12}\b(?:d?o\s+)?" + ALVO_PC + r"\b", s):
        return "estado", {}
    if (RE_PERGUNTA.search(s) or re.search(r"\blembr\w+\b|\bentender\b|\bsaber\b|\baprender\b", s)) and not forcado:
        return None  # "como abro o Excel?" é dúvida, não ordem

    # energia e tela: só quando a frase COMEÇA pelo verbo (ordem direta)
    if re.search(r"^cancel\w*\b.{0,20}\b(?:desligamento|reinicio|reinicializacao|desligar|reiniciar)\b", s):
        return "cancelar_desligamento", {}
    if re.search(r"^(?:bloque\w+|tranc\w+)\b.{0,20}\b(?:tela|sessao|" + ALVO_PC + r")$", s):
        return "bloquear", {}
    if re.search(r"^(?:suspend\w+|hibern\w+|adormec\w+)\b.{0,20}\b" + ALVO_PC + r"$|"
                 r"^(?:coloc\w+|bot\w+|poe|ponha)\b.{0,12}\b" + ALVO_PC + r"\b.{0,12}\b(?:dormir|suspens\w+|repouso)$", s):
        return "suspender", {}
    if re.search(r"^reinici\w+\b.{0,14}\b" + ALVO_PC + r"$", s):
        return "reiniciar", {}
    if re.search(r"^deslig\w+\b.{0,14}\b" + ALVO_PC + r"$", s):
        return "desligar", {}

    # som: "em 20" depois de aumentar/diminuir é relativo; "para 20" é o valor final
    relativo = re.search(r"\b(?:aument\w+|sub[ai]\w*|sobe|levant\w+|diminu\w+|abaix\w+|baix\w+|reduz\w*)\b", s) \
        and not re.search(r"\b(?:para|pra|ate)\s+(?:os?\s+)?\d", s)
    m = None if relativo else re.search(
        r"\b(?:volume|som)\b.{0,12}?\b(?:em|para|pra|a|no|ate)\s+(\d{1,3})\b|"
        r"\b(?:coloc\w+|bot\w+|poe|ponha|defin\w+|ajust\w+|deix\w+|aument\w+|diminu\w+|abaix\w+|sobe|sub[ai]\w*)\b"
        r".{0,10}\b(?:volume|som)\b.{0,12}?(\d{1,3})\b", s)
    if m:
        return "volume", {"modo": "definir", "valor": max(0, min(100, int(m.group(1) or m.group(2))))}
    if re.search(r"\b(?:silenci\w+|mut[ae]r?|desmut\w+)\b|\bsem\s+som\b|\b(?:tir\w+|deslig\w+|cort\w+|lig\w+|ativ\w+|"
                 r"volt\w+)\b.{0,8}\b(?:o\s+)?(?:som|audio)\b", s):
        return "volume", {"modo": "mudo"}
    m = re.search(r"\b(aument\w+|sub[ai]\w*|sobe|levant\w+|mais\s+alto)\b.{0,16}\b(?:volume|som)\b|"
                  r"\b(?:volume|som)\b.{0,10}\b(mais\s+alto|pra\s+cima|para\s+cima)\b|^mais\s+alto$", s)
    if m:
        n = re.search(r"\b(\d{1,2})\b", s)
        return "volume", {"modo": "mais", "valor": int(n.group(1)) if n else 10}
    m = re.search(r"\b(diminu\w+|abaix\w+|baix\w+|reduz\w*|menos)\b.{0,16}\b(?:volume|som)\b|"
                  r"\b(?:volume|som)\b.{0,10}\b(mais\s+baixo|pra\s+baixo|para\s+baixo)\b|^mais\s+baixo$", s)
    if m:
        n = re.search(r"\b(\d{1,2})\b", s)
        return "volume", {"modo": "menos", "valor": int(n.group(1)) if n else 10}

    # mídia
    if re.search(r"\b(?:proxim[ao]|pul[ae]r?|avanc\w+)\b.{0,12}\b(?:musica|faixa|video)\b|^proxima$", s):
        return "midia", {"tecla": "proxima"}
    if re.search(r"\b(?:musica|faixa)\s+anterior\b|\bvolt\w+\b.{0,10}\b(?:musica|faixa)\b|^anterior$", s):
        return "midia", {"tecla": "anterior"}
    if re.search(r"^(?:paus[ae]r?|pause|para|parar|pare|toc[ae]r?|toque|play|continu[ae]r?|retom[ae]r?|da\s+play)"
                 r"(?:\s+(?:a|o|essa|esse))?(?:\s+(?:musica|video|faixa|som|reproducao))?$", s):
        return "midia", {"tecla": "tocar"}

    # pesquisar num site
    m = re.search(r"^(?:pesquis\w+|procur\w+|busc\w+)\s+(?:por\s+)?(.{2,80}?)\s+n[oa]\s+(google|youtube)$", s)
    if m:
        consulta = pedido.strip().rstrip(" .!?")
        corte = re.search(r"(?i)\s+n[oa]\s+(?:google|youtube)$", consulta)
        termo = re.sub(r"(?i)^.*?(?:pesquis\w+|procur\w+|busc\w+)\s+(?:por\s+)?", "", consulta[:corte.start()] if corte else m.group(1))
        base = ("https://www.youtube.com/results?search_query=" if m.group(2) == "youtube"
                else "https://www.google.com/search?q=")
        return "abrir_site", {"url": base + quote_plus(termo.strip())}

    # fechar
    m = re.search(r"^(?:fech\w+|encerr\w+)\s+(?:(?:o|a|os|as|meu|minha|janela\s+d[oae])\s+)?(.{2,40})$", s)
    if m and len(m.group(1).split()) <= 4 and not re.search(
            r"[,;:]|^(?:com|de|em|por|para|pra|sem|essa|esse|isso)\b|\b(?:conversa|assunto|tarefa|lembrete|conta|negocio|contrato|pedido|aspas|parenteses|"
            r"resumo|texto|frase|ciclo|ideia)\b", m.group(1)):
        alvo = APELIDOS.get(m.group(1).strip(), m.group(1).strip())
        if alvo in ("jarvis", "openjarvis"):
            return "Não fecho a mim mesmo. Para isso, feche a janela do LaLa no PC."
        janelas = [] if SIMULAR else _janelas(alvo)
        if SIMULAR:
            janelas = [(0, f"(janelas com '{alvo}')")]
        if not janelas:
            return f"Não achei nenhuma janela aberta com \"{m.group(1).strip()}\" no título."
        return "fechar_janela", {"janelas": janelas[:5]}

    # abrir: pasta, site ou programa
    m = re.search(r"^(?:abr[aei]r?|abre|inici[ae]r?|execut[ae]r?|rod[ae]r?|lanc[ae]r?|"
                  r"mostr[ae]r?|entr[ae]r?\s+n[oa])\s+(.{2,70})$", s)
    if not m:
        return None
    alvo = re.sub(r"\s+(?:pra|para)\s+mim$|\s+a[ií]$|\s+agora$", "", m.group(1)).strip()
    if re.search(r"^(?:o\s+|a\s+|os\s+|as\s+|meus?\s+|minhas?\s+)?(?:lista\s+de\s+)?(?:e-?mails?|lembretes?|tarefas?)\b|"
                 r"\bplanilha\s+(?!s?\s*d[oa]\s+(?:jarvis|lala))\w", alvo):
        return None  # isso é dos outros módulos
    alvo_limpo = re.sub(r"^(?:o|a|os|as|meu|minha)\s+", "", alvo)
    pasta = re.search(r"^(?:a\s+|as\s+|minha\s+|minhas\s+)?(?:pasta\s+(?:de\s+|do\s+|da\s+|dos\s+)?)(.+)$", alvo)
    achada = achar_pasta(pasta.group(1) if pasta else alvo)
    if achada:
        return "abrir_pasta", {"nome": achada[0], "caminho": achada[1]}
    if pasta:
        return (f"Não conheço a pasta \"{pasta.group(1)}\". Conheço: Documentos, Downloads, Área de "
                "Trabalho, Imagens, Músicas, Vídeos, OneDrive e as planilhas do LaLa.")
    site = re.sub(r"^(?:o\s+|a\s+)?(?:site\s+|pagina\s+)?(?:d[oae]\s+)?", "", alvo).strip()
    if site in SITES:
        return "abrir_site", {"url": SITES[site]}
    dominio = re.fullmatch(r"(?:https?://)?((?:[a-z0-9-]+\.)+[a-z]{2,10})(/[\w\-./%?=&+#]*)?", site)
    if dominio:
        return "abrir_site", {"url": "https://" + dominio.group(1) + (dominio.group(2) or "")}
    programa = achar_programa(alvo)
    if isinstance(programa, tuple):
        return "abrir_programa", {"nome": programa[0], "alvo": programa[1]}
    if isinstance(programa, list):
        return "Fiquei em dúvida entre: " + ", ".join(programa) + ". Diga o nome mais completo."
    if forcado or (len(alvo_limpo.split()) <= 2 and not re.search(r"[,;:]", alvo)):
        return (f"Não achei um programa, pasta ou site chamado \"{alvo_limpo}\". "
                "Escreva `/pc` para ver o que eu sei fazer.")
    return None


def tratar(pedido: str) -> str | None:
    """Resposta pronta se o pedido for para o PC; None se for conversa normal."""
    global _pendente
    s = _sem_acentos(pedido.strip()).strip(" .!")
    if _pendente is not None:
        pendente, _pendente = _pendente, None
        if time.time() <= pendente["expira"]:
            if s in ("sim", "s", "confirmo", "confirma", "pode", "ok", "isso", "sim pode", "pode sim"):
                return executar(pendente["acao"], **pendente["args"]) if ativo() else DESLIGADO
            if s in ("nao", "n", "cancela", "cancelar", "deixa", "deixa pra la", "esquece"):
                return "Cancelado. Não fiz nada."
    resultado = interpretar(pedido)
    if resultado is None:
        return None
    if isinstance(resultado, str):
        return resultado + ("" if ativo() or resultado != AJUDA else "\n\n" + DESLIGADO)
    acao, args = resultado
    if not ativo():
        return DESLIGADO
    if acao in SENSIVEIS or acao == "fechar_janela":
        _pendente = {"acao": acao, "args": args, "expira": time.time() + VALIDADE_CONFIRMACAO}
        if acao == "fechar_janela":
            return ("Vou pedir para fechar: " + "; ".join(t for _, t in args["janelas"]) +
                    ".\n\nConfirma? Responda **sim** ou **não**.")
        extra = (" O LaLa fica fora do ar e só volta quando alguém ligar ou acordar o PC."
                 if acao != "bloquear" else "")
        return f"Você pediu para **{SENSIVEIS[acao]}**.{extra}\n\nConfirma? Responda **sim** ou **não**."
    try:
        return executar(acao, **args)
    except Exception as exc:  # noqa: BLE001
        return f"Não consegui: {type(exc).__name__}: {exc}"
