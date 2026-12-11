"""Controle do PC pelo LaLa: uma lista FECHADA de ações, entendidas por regras.

Princípios (ver INSTALACAO.md):
- Quem dispara uma ação é só a mensagem que o usuário escreveu. O texto do modelo, de uma
  página da web ou de um e-mail nunca passa por aqui, então não consegue mandar no PC.
- Não existe terminal livre, nem mouse/teclado livres, nem linha de comando montada com
  texto do usuário: cada ação chama uma função fixa do Windows.
- Desligado por omissão. O interruptor fica na janela do LaLa no PC (o celular não o liga).
- Ações que atrapalham (bloquear, suspender, desligar, reiniciar, fechar janela) pedem "sim".
- Tudo o que é executado fica em ~/.openjarvis/acoes.log.
- Com o LaLa em inglês, as regras em inglês (mesma lista, mesmas travas) são tentadas antes
  das regras em português; com o LaLa em português só as regras em português rodam.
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

from idioma import N_, ingles, trad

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
# Nomes em inglês para os MESMOS alvos (só valem com o LaLa em inglês).
APELIDOS_EN = {  # nome em inglês -> chave do catálogo acima
    "calculator": "calculadora", "calc": "calculadora", "notepad": "bloco de notas",
    "file explorer": "explorador de arquivos", "explorer": "explorador de arquivos",
    "files": "explorador de arquivos", "task manager": "gerenciador de tarefas",
    "settings": "configuracoes", "windows settings": "configuracoes do windows",
    "snipping tool": "ferramenta de captura", "clock": "relogio", "calendar": "calendario",
    "store": "loja", "microsoft store": "loja", "photos": "fotos", "camera": "camera",
}
NOMES_EN = {  # chave do catálogo -> nome mostrado em inglês
    "calculadora": "Calculator", "bloco de notas": "Notepad", "notepad": "Notepad", "paint": "Paint",
    "explorador de arquivos": "File Explorer", "explorador": "File Explorer",
    "gerenciador de tarefas": "Task Manager", "configuracoes": "Settings",
    "configuracoes do windows": "Windows Settings", "ferramenta de captura": "Snipping Tool",
    "terminal": "Terminal", "relogio": "Clock", "calendario": "Calendar", "loja": "Microsoft Store",
    "fotos": "Photos", "camera": "Camera",
}
JANELAS_EN = {"calc": "calculator", "vscode": "visual studio code", "vs code": "visual studio code",
              "code": "visual studio code", "chrome": "google chrome", "edge": "microsoft edge",
              "ppt": "powerpoint", "explorer": "file explorer", "zap": "whatsapp"}
PASTAS_EN = {"documents": "documentos", "my documents": "documentos", "downloads": "downloads",
             "desktop": "desktop", "pictures": "imagens", "images": "imagens", "photos": "fotos",
             "music": "musica", "videos": "videos", "onedrive": "onedrive", "user": "usuario",
             "home": "usuario"}
NOMES_PASTAS_EN = {"documentos": "Documents", "meus documentos": "Documents", "downloads": "Downloads",
                   "transferencias": "Downloads", "area de trabalho": "Desktop", "desktop": "Desktop",
                   "imagens": "Pictures", "fotos": "Pictures", "musica": "Music", "musicas": "Music",
                   "videos": "Videos", "onedrive": "OneDrive", "usuario": "user",
                   "planilhas do LaLa": "LaLa spreadsheets", "pasta do LaLa": "LaLa"}
SITES_EN = {"wikipedia": "https://en.wikipedia.org", "google calendar": "https://calendar.google.com",
            "google translate": "https://translate.google.com", "translate": "https://translate.google.com",
            "translator": "https://translate.google.com", "browser": "https://www.google.com",
            "web browser": "https://www.google.com", "web": "https://www.google.com"}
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


def achar_programa_en(nome: str) -> tuple[str, str] | list[str] | None:
    """Como achar_programa, aceitando nomes em inglês ("the calculator app" -> Calculadora)."""
    nome = re.sub(r"^(?:the|my|a|an)\s+", "", _sem_acentos(nome).strip())
    nome = re.sub(r"^(?:program|application|app)\s+|\s+(?:program|application|app)$", "", nome).strip(" .!?")
    if not nome:
        return None
    achado = achar_programa(APELIDOS_EN.get(nome, nome))
    if isinstance(achado, tuple):
        return NOMES_EN.get(achado[0], achado[0]), achado[1]
    return achado


def achar_pasta(nome: str) -> tuple[str, Path] | None:
    nome = re.sub(r"^(?:de|do|da|dos|das|meus|minhas|os|as|o|a)\s+", "", _sem_acentos(nome).strip(" .!?"))
    if re.fullmatch(r"(?:pasta\s+d[ae]s?\s+)?planilhas?(?:\s+d[oa]\s+(?:jarvis|lala))?", nome):
        return "planilhas do LaLa", PASTA / "planilhas"
    if nome in ("lala", "do lala", "jarvis", "do jarvis", "openjarvis"):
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


def achar_pasta_en(nome: str) -> tuple[str, Path] | None:
    """Pastas pelo nome em inglês: as mesmas de achar_pasta, com o nome mostrado em inglês."""
    nome = re.sub(r"^(?:(?:of|the|my)\s+)+", "", _sem_acentos(nome).strip(" .!?"))
    if re.fullmatch(r"(?:(?:lala|jarvis)(?:'s)?\s+)?spreadsheets?(?:\s+(?:of|from)\s+(?:the\s+)?(?:lala|jarvis))?", nome):
        return "LaLa spreadsheets", PASTA / "planilhas"
    if nome in ("lala", "lala's", "jarvis", "openjarvis"):
        return "LaLa", PASTA
    chave = PASTAS_EN.get(nome)
    achada = achar_pasta(chave) if chave else None
    return (NOMES_PASTAS_EN[chave], achada[1]) if achada else None


# ---- executores: funções fixas do Windows ---------------------------------------
VK = {"vol_mais": 0xAF, "vol_menos": 0xAE, "mudo": 0xAD, "tocar": 0xB3, "proxima": 0xB0,
      "anterior": 0xB1}
MIDIA = {"tocar": N_("Alternei tocar/pausar."), "proxima": N_("Próxima faixa."),
         "anterior": N_("Faixa anterior.")}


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
        linhas.append(trad("- **Bateria:** {pct}% ({fonte})", pct=e.pct,
                           fonte=trad("na tomada") if e.ac == 1 else trad("na bateria")))
    m = Memoria()
    m.tam = ctypes.sizeof(m)
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        usado = (m.total - m.livre) / 2**30
        linhas.append(trad("- **Memória:** {usado} de {total} GB em uso ({carga}%)",
                           usado=f"{usado:.1f}", total=f"{m.total / 2**30:.1f}", carga=m.carga))
    try:
        d = shutil.disk_usage(Path.home().anchor)
        linhas.append(trad("- **Disco {unidade}** {livre} GB livres de {total} GB", unidade=Path.home().anchor[:2],
                           livre=f"{d.free / 2**30:.0f}", total=f"{d.total / 2**30:.0f}"))
    except OSError:
        pass
    try:
        saida = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu",
             "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=6,
            creationflags=0x08000000).stdout.strip().splitlines()
        if saida:
            nome, uso, usada, total, temp = [p.strip() for p in saida[0].split(",")]
            linhas.append(trad("- **Placa de vídeo:** {nome}, {uso}% de uso, {usada} de {total} GB de VRAM, {temp} °C",
                               nome=nome, uso=uso, usada=f"{int(usada) / 1024:.1f}",
                               total=f"{int(total) / 1024:.1f}", temp=temp))
    except Exception:  # noqa: BLE001
        pass
    return trad("**Estado do PC**") + "\n\n" + "\n".join(linhas)


def executar(acao: str, **a) -> str:
    """Executa UMA ação do catálogo e devolve a frase de resposta."""
    _registrar(f"{acao} {json.dumps(a, ensure_ascii=False, default=str)}")
    if acao == "abrir_programa":
        _abrir(a["alvo"])
        return trad("Abri **{nome}**.", nome=a["nome"])
    if acao == "abrir_pasta":
        if not SIMULAR and not Path(a["caminho"]).is_dir():
            return trad("A pasta {nome} não existe neste PC.", nome=a["nome"])
        _abrir(str(a["caminho"]))
        return trad("Abri a pasta **{nome}**.", nome=a["nome"])
    if acao == "abrir_site":
        if not SIMULAR:
            webbrowser.open(a["url"])
        return trad("Abri no navegador: {url}", url=a["url"])
    if acao == "volume":
        return _executar_volume(a)
    if acao == "midia":
        _tecla(VK[a["tecla"]])
        return trad(MIDIA[a["tecla"]])
    if acao == "estado":
        return _estado_do_pc()
    if acao == "bloquear":
        if not SIMULAR:
            ctypes.windll.user32.LockWorkStation()
        return trad("Tela bloqueada.")
    if acao == "suspender":
        if not SIMULAR:
            ctypes.windll.powrprof.SetSuspendState(0, 0, 0)
        return trad("Suspendendo o PC. O LaLa fica fora do ar até ele acordar.")
    if acao in ("desligar", "reiniciar"):
        if not SIMULAR:
            subprocess.run(["shutdown", "/s" if acao == "desligar" else "/r", "/t", "60"],
                           creationflags=0x08000000, timeout=10, check=False)
        if acao == "desligar":
            return trad("O PC vai desligar em 60 segundos. Para desistir, escreva **cancelar desligamento**. "
                        "Depois disso o LaLa fica fora do ar até alguém ligar o PC.")
        return trad("O PC vai reiniciar em 60 segundos. Para desistir, escreva **cancelar desligamento**. "
                    "Depois disso o LaLa fica fora do ar até alguém ligar o PC.")
    if acao == "cancelar_desligamento":
        if not SIMULAR:
            subprocess.run(["shutdown", "/a"], creationflags=0x08000000, timeout=10, check=False)
        return trad("Desligamento cancelado (se havia um marcado).")
    if acao == "fechar_janela":
        if not SIMULAR:
            for hwnd, _ in a["janelas"]:
                ctypes.windll.user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE: fecha com educação
        return trad("Pedi para fechar: {janelas}. Se houver algo sem salvar, o programa pergunta antes.",
                    janelas="; ".join(t for _, t in a["janelas"]))
    return trad("Ação desconhecida.")


def _executar_volume(a: dict) -> str:
    if a["modo"] == "definir":
        _tecla(VK["vol_menos"], 50)
        _tecla(VK["vol_mais"], round(a["valor"] / 2))
        return trad("Volume em {valor}%.", valor=round(a["valor"] / 2) * 2)
    if a["modo"] == "mudo":
        _tecla(VK["mudo"])
        return trad("Alternei o mudo (com som ↔ sem som).")
    passos = max(1, min(25, round(a.get("valor", 10) / 2)))
    _tecla(VK["vol_mais" if a["modo"] == "mais" else "vol_menos"], passos)
    if a["modo"] == "mais":
        return trad("Volume aumentado em {valor}%.", valor=passos * 2)
    return trad("Volume diminuído em {valor}%.", valor=passos * 2)


# ---- entender o pedido ---------------------------------------------------------
PREFIXO = (r"^(?:/pc\s+)?(?:(?:jarvis|lala|la\s+la)[,:]?\s+)?(?:por\s+favor[,:]?\s+)?(?:(?:voce\s+)?(?:pode|consegue|poderia)\s+)?"
           r"(?:quero\s+que\s+(?:voce\s+)?)?(?:me\s+)?")
ALVO_PC = r"(?:pc|computador|notebook|laptop|maquina|windows)"
AJUDA = N_(
    "**O que eu sei fazer no PC**\n\n"
    "- Abrir programas: `abra a calculadora`, `abre o Excel`\n"
    "- Abrir pastas: `abra a pasta Downloads`, `abra as planilhas do LaLa`\n"
    "- Abrir sites: `abra o YouTube`, `abra o site exemplo.com`, `pesquise Flutter riverpod no Google`\n"
    "- Som: `aumenta o volume`, `volume em 30`, `silencia`\n"
    "- Mídia: `pausa a música`, `próxima música`\n"
    "- Estado: `como está o PC?`, `quanta bateria tem?`\n"
    "- Com confirmação: `bloqueia a tela`, `suspende o PC`, `desliga o PC`, `reinicia o PC`, "
    "`fecha o Bloco de Notas`\n\n"
    "Não faço sozinho: digitar ou clicar por você, mexer em arquivos, instalar programas, rodar "
    "comandos. Para acionar botões de um aplicativo liberado, com a sua aprovação: `/fazer`."
)
DESLIGADO = N_("O controle do PC está desligado. Para ligar, use o interruptor **Controlar o PC** "
               "na janela do LaLa, no computador. (Do celular não dá para ligar, de propósito.)")
RE_PERGUNTA = re.compile(r"^(?:como|por\s*que|porque|o\s+que|qual|quais|quando|onde|quem|"
                         r"sera\s+que|e\s+possivel|da\s+para|da\s+pra|existe|voce\s+sabe)\b")
SENSIVEIS = {"bloquear": N_("bloquear a tela"), "suspender": N_("suspender o PC"), "desligar": N_("desligar o PC"),
             "reiniciar": N_("reiniciar o PC")}
# Respostas a "Confirma?". As em inglês só valem com o LaLa em inglês.
CONFIRMA_EN = ("yes", "y", "yeah", "yep", "sure", "confirm", "confirmed", "ok", "okay", "go ahead", "do it", "yes please")
CANCELA_EN = ("no", "n", "nope", "cancel", "don't", "dont", "never mind", "nevermind", "forget it", "no thanks")


def desligado() -> str:
    """Aviso de "controle desligado" no idioma atual (use no lugar da constante DESLIGADO)."""
    return trad(DESLIGADO)


def interpretar(pedido: str) -> tuple[str, dict] | str | None:
    """(ação, argumentos) | texto pronto (ajuda, dúvida) | None se não é um pedido para o PC."""
    if ingles():
        resultado = _interpretar_en(pedido)
        if resultado is not _SEGUIR:
            return resultado
        return _nomes_em_ingles(_interpretar_pt(pedido))
    return _interpretar_pt(pedido)


def _nomes_em_ingles(resultado: tuple[str, dict] | str | None) -> tuple[str, dict] | str | None:
    """Pedido em português com o LaLa em inglês: a ação é a mesma, só o nome mostrado muda."""
    if not isinstance(resultado, tuple) or resultado[0] not in ("abrir_pasta", "abrir_programa"):
        return resultado
    acao, args = resultado
    nomes = NOMES_PASTAS_EN if acao == "abrir_pasta" else NOMES_EN
    return acao, {**args, "nome": nomes.get(args["nome"], args["nome"])}


def _interpretar_pt(pedido: str) -> tuple[str, dict] | str | None:
    """As regras em português (o comportamento original, sem mudança)."""
    s = _sem_acentos(pedido.strip()).rstrip(" .!?")
    if s in ("/pc", "/pc ajuda", "o que voce sabe fazer no pc", "o que voce consegue fazer no pc"):
        return trad(AJUDA)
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
        if alvo in ("lala", "o lala", "jarvis", "openjarvis"):
            return trad("Não fecho a mim mesmo. Para isso, feche a janela do LaLa no PC.")
        janelas = [] if SIMULAR else _janelas(alvo)
        if SIMULAR:
            janelas = [(0, trad("(janelas com '{alvo}')", alvo=alvo))]
        if not janelas:
            return trad("Não achei nenhuma janela aberta com \"{nome}\" no título.", nome=m.group(1).strip())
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
        return trad("Não conheço a pasta \"{nome}\". Conheço: Documentos, Downloads, Área de "
                    "Trabalho, Imagens, Músicas, Vídeos, OneDrive e as planilhas do LaLa.", nome=pasta.group(1))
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
        return trad("Fiquei em dúvida entre: {nomes}. Diga o nome mais completo.", nomes=", ".join(programa))
    if forcado or (len(alvo_limpo.split()) <= 2 and not re.search(r"[,;:]", alvo)):
        return trad("Não achei um programa, pasta ou site chamado \"{nome}\". "
                    "Escreva `/pc` para ver o que eu sei fazer.", nome=alvo_limpo)
    return None


# ---- entender o pedido em inglês (só com o LaLa em inglês) ---------------------------
# A MESMA lista fechada de ações e as MESMAS travas: cada regra espelha uma de _interpretar_pt
# (energia só com o verbo no começo e o alvo PC no fim, confirmação para o que atrapalha,
# perguntas não viram ordem, e-mails/lembretes/planilhas ficam com os outros módulos).
_SEGUIR = object()  # "não reconheci em inglês": tenta as regras em português
PREFIXO_EN = (r"^(?:/pc\s+)?(?:(?:hey|hi|ok|okay)[,]?\s+)?(?:(?:jarvis|lala|la\s+la)[,:]?\s+)?"
              r"(?:(?:please|pls)[,:]?\s+)?(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?)?"
              r"(?:i\s+(?:want|need)\s+you\s+to\s+|i(?:'d|\s+would)\s+like\s+you\s+to\s+)?(?:please\s+)?"
              r"(?:(?:go\s+ahead\s+and|just)\s+)?")
SUFIXO_EN = r"(?:[,\s]+(?:please|pls|thanks|thank\s+you))+$"
ALVO_PC_EN = r"(?:pc|computer|notebook|laptop|machine|windows)"
AJUDA_PEDIDOS_EN = ("/pc help", "what can you do on the pc", "what can you do on my pc",
                    "what can you do on the computer", "what can you do on my computer")
RE_PERGUNTA_EN = re.compile(r"^(?:how|why|what|which|when|where|who|whose|is\s+it\s+possible|is\s+there|"
                            r"are\s+there|do\s+you\s+know|do\s+(?:i|we)|does|should|is|are|can\s+(?:i|we)|"
                            r"could\s+(?:i|we)|did|was|were)\b")
# Palavras soltas comuns na conversa em inglês ("continue" também casaria a regra de mídia em português).
RE_CONVERSA_EN = re.compile(r"^(?:continue|go\s+on|keep\s+going|next|stop|back)$")
RE_DUVIDA_EN = re.compile(r"\bremember\w*\b|\bremind\w*\b|\bunderstand\w*\b|\bknow\b|\blearn\w*\b")
RE_FORA_EN = re.compile(r"\b(?:cost\w*|pric\w+|buy\w*|bought|worth|cars?|motorcycles?|bikes?|phones?|cellphones?|"
                        r"lithium|kwh|ddr\d?|best|better|worse|worst|difference|works?|working|mean\w*|"
                        r"used\s+for|for\s+what)\b")
RE_RECURSO_EN = re.compile(r"\b(?:batter(?:y|ies)|ram|disk\s+space|space\s+(?:on|in)\s+(?:the\s+)?(?:disk|drive)|"
                           r"free\s+space|graphics\s+card|video\s+card|gpu|vram)\b")
RE_CONSULTA_EN = re.compile(r"\b(?:how\s+(?:much|many|is|are)|how'?s|what(?:'?s|\s+is|\s+are)?\s+(?:my|the|this)|"
                            r"which|level|usage|in\s+use|left|remaining|status|state|show\w*|check\w*|have|has|see)\b")
RE_ESTADO_PC_EN = re.compile(r"\b(?:how\s+is|how'?s|status|state|condition|health)\b.{0,12}\b(?:of\s+)?"
                             r"(?:my\s+|the\s+|this\s+)?" + ALVO_PC_EN + r"\b|\b" + ALVO_PC_EN + r"\s+status\b")
RE_FECHAR_NAO_EN = re.compile(
    r"[,;:]|^(?:with|of|in|on|at|by|for|to|without|this|that|these|those|it|out|up|down|all|every\w*)\b|"
    r"\b(?:conversation|chat|subject|topic|task(?!\s+manager)|reminder|account|deal|business|contract|order|"
    r"quotes?|quotation|parenthes[ie]s|brackets?|summary|text|sentence|phrase|cycle|loop|idea|gap|door|eyes?)\b")


def _no_original(pedido: str, trecho: str) -> str:
    """O trecho (minúsculo e sem acentos) como foi escrito no pedido; o próprio trecho se não achar."""
    mapa, limpo = [], []
    for i, c in enumerate(pedido):
        for d in _sem_acentos(c):
            limpo.append(d)
            mapa.append(i)
    pos = "".join(limpo).rfind(trecho)
    if not trecho or pos < 0:
        return trecho
    return pedido[mapa[pos]:mapa[pos + len(trecho) - 1] + 1]


def _interpretar_en(pedido: str) -> tuple[str, dict] | str | None | object:
    """Regras em inglês. _SEGUIR quando nada bateu (aí valem as regras em português)."""
    s = _sem_acentos(pedido.strip()).replace("\u2019", "'").rstrip(" .!?")
    if s in AJUDA_PEDIDOS_EN:
        return trad(AJUDA)
    forcado = s.startswith("/pc ")
    s = re.sub(SUFIXO_EN, "", re.sub(PREFIXO_EN, "", s)).strip()
    if not s or len(s) > 140 or RE_CONVERSA_EN.search(s):
        return None
    if not RE_FORA_EN.search(s) and RE_RECURSO_EN.search(s) and RE_CONSULTA_EN.search(s):
        return "estado", {}
    if RE_ESTADO_PC_EN.search(s):
        return "estado", {}
    if (RE_PERGUNTA_EN.search(s) or RE_DUVIDA_EN.search(s)) and not forcado:
        return None  # "how do I open Excel?" é dúvida, não ordem
    for regra in (_en_energia, _en_som, _en_midia):
        achado = regra(s)
        if achado:
            return achado
    achado = _en_pesquisa(s, pedido) or _en_fechar(s)
    if achado:
        return achado
    return _en_abrir(s, forcado)


def _en_energia(s: str) -> tuple[str, dict] | None:
    """Só quando a frase COMEÇA pelo verbo e termina no PC, como em português."""
    if re.search(r"^(?:cancel\w*|abort\w*)\b.{0,20}\b(?:shutdown|shut\s+down|shutting\s+down|restart\w*|"
                 r"reboot\w*|turn\s*off|power\s*off)\b", s):
        return "cancelar_desligamento", {}
    if re.search(r"^lock\w*\b.{0,20}\b(?:screen|session|" + ALVO_PC_EN + r")$", s):
        return "bloquear", {}
    if re.search(r"^(?:suspend\w*|hibernat\w+|sleep)\b.{0,20}\b" + ALVO_PC_EN + r"$|"
                 r"^(?:put|send|set)\b.{0,12}\b" + ALVO_PC_EN + r"\b.{0,12}\b(?:sleep|standby|suspend\w*|hibernat\w+)$", s):
        return "suspender", {}
    if re.search(r"^(?:restart\w*|reboot\w*)\b.{0,14}\b" + ALVO_PC_EN + r"$", s):
        return "reiniciar", {}
    if re.search(r"^(?:shut\s*down|turn\s+off|power\s+off|switch\s+off)\b.{0,14}\b" + ALVO_PC_EN + r"$|"
                 r"^(?:shut|turn|power|switch)\s+(?:(?:the|my|this)\s+)?" + ALVO_PC_EN + r"\s+(?:off|down)$", s):
        return "desligar", {}
    return None


def _en_som(s: str) -> tuple[str, dict] | None:
    """Som. Com "up/down by 20" o número é relativo; com "to 20" é o valor final."""
    relativo = re.search(r"\b(?:turn\w*|rais\w+|increas\w+|boost\w*|pump\w*|lower\w*|decreas\w+|reduc\w+|drop\w*|"
                         r"up|down|louder|quieter|softer)\b", s) and not re.search(r"\b(?:to|until|till)\s+\d", s)
    m = None if relativo else re.search(
        r"\b(?:volume|sound)\b.{0,12}?\b(?:at|to|on)\s+(\d{1,3})\b|"
        r"\b(?:set\w*|put|make|adjust\w*|leave|turn\w*|rais\w+|increas\w+|lower\w*|decreas\w+|bring)\b"
        r".{0,10}\b(?:volume|sound)\b.{0,12}?(\d{1,3})\b|^(?:volume|sound)\s+(\d{1,3})\s*%?$", s)
    if m:
        return "volume", {"modo": "definir", "valor": max(0, min(100, int(next(g for g in m.groups() if g))))}
    if re.search(r"^(?:mute|unmute|silence)(?:\s+(?:the\s+|my\s+)?(?:pc|computer|sound|audio|volume|speakers?|it))?$|"
                 r"^no\s+sound$|^(?:sound|audio)\s+(?:on|off)$|"
                 r"^(?:turn\w*|switch\w*)\s+(?:on|off|back\s+on)\s+(?:the\s+)?(?:sound|audio)$|"
                 r"^(?:turn\w*|switch\w*)\s+(?:the\s+)?(?:sound|audio)\s+(?:on|off|back\s+on)$|"
                 r"^(?:cut|kill|bring\s+back|restore)\b.{0,8}\b(?:the\s+)?(?:sound|audio)$", s):
        return "volume", {"modo": "mudo"}
    if re.search(r"\b(?:turn\w*\s+up|rais\w+|increas\w+|boost\w*|pump\w*\s+up)\b.{0,16}\b(?:volume|sound)\b|"
                 r"\b(?:volume|sound)\b.{0,10}\b(?:up|louder|higher)\b|^louder$", s):
        n = re.search(r"\b(\d{1,2})\b", s)
        return "volume", {"modo": "mais", "valor": int(n.group(1)) if n else 10}
    if re.search(r"\b(?:turn\w*\s+down|lower\w*|decreas\w+|reduc\w+|drop\w*)\b.{0,16}\b(?:volume|sound)\b|"
                 r"\b(?:volume|sound)\b.{0,10}\b(?:down|lower|quieter|softer)\b|^(?:quieter|softer)$", s):
        n = re.search(r"\b(\d{1,2})\b", s)
        return "volume", {"modo": "menos", "valor": int(n.group(1)) if n else 10}
    return None


def _en_midia(s: str) -> tuple[str, dict] | None:
    """Mídia. As palavras "next", "stop" e "continue" sozinhas ficam de fora: são comuns na conversa."""
    if re.search(r"^(?:play\s+(?:the\s+)?)?(?:next|skip\w*)\b.{0,12}\b(?:song|track|music|video)$", s):
        return "midia", {"tecla": "proxima"}
    if re.search(r"^(?:play\s+(?:the\s+)?)?previous\s+(?:song|track|video)$|^go\s+back\b.{0,10}\b(?:song|track)$|"
                 r"^previous$", s):
        return "midia", {"tecla": "anterior"}
    if re.search(r"^(?:pause|play|unpause|resume)(?:\s+(?:the|this|my))?(?:\s+(?:music|song|video|track|sound|playback))?$|"
                 r"^(?:stop|continue)\s+(?:(?:the|this|my)\s+)?(?:music|song|video|track|playback)$", s):
        return "midia", {"tecla": "tocar"}
    return None


def _en_pesquisa(s: str, pedido: str) -> tuple[str, dict] | None:
    """Pesquisa: "search X on Google/YouTube" e "search YouTube for X"."""
    m = re.search(r"^(?:search|look\s+up|find)\s+(?:for\s+)?(.{2,80}?)\s+(?:on|in)\s+(?:the\s+)?(google|youtube)$", s)
    if m:
        termo, site = m.group(1), m.group(2)
    else:
        m = re.search(r"^search\s+(?:on\s+)?(?:the\s+)?(google|youtube)\s+for\s+(.{2,80})$", s)
        if not m:
            return None
        site, termo = m.group(1), m.group(2)
    base = ("https://www.youtube.com/results?search_query=" if site == "youtube"
            else "https://www.google.com/search?q=")
    return "abrir_site", {"url": base + quote_plus(_no_original(pedido, termo).strip())}


def _en_fechar(s: str) -> tuple[str, dict] | str | None:
    """Fecha janelas pelo título, com confirmação. None se não for isso (segue para "abrir")."""
    m = re.search(r"^(?:close|quit)\s+(?:(?:the\s+window\s+of|window\s+of|the|my)\s+)?(.{2,40})$", s)
    if not m:
        return None
    escrito = m.group(1).strip()
    nome = re.sub(r"\s+(?:window|app|application|program)$", "", escrito).strip()
    if not nome or len(nome.split()) > 4 or RE_FECHAR_NAO_EN.search(nome):
        return None
    alvo = JANELAS_EN.get(nome, nome)
    # O título depende do idioma do Windows: "Calculator" ou "Calculadora".
    candidatos = [alvo] + [c for c in (APELIDOS_EN.get(alvo),) if c and c != alvo]
    if any(c in ("lala", "lala's", "jarvis", "openjarvis") for c in candidatos):
        return trad("Não fecho a mim mesmo. Para isso, feche a janela do LaLa no PC.")
    if SIMULAR:
        janelas = [(0, trad("(janelas com '{alvo}')", alvo=alvo))]
    else:
        janelas = next((j for j in (_janelas(c) for c in candidatos) if j), [])
    if not janelas:
        return trad("Não achei nenhuma janela aberta com \"{nome}\" no título.", nome=escrito)
    return "fechar_janela", {"janelas": janelas[:5]}


def _en_abrir(s: str, forcado: bool) -> tuple[str, dict] | str | None | object:
    """Abre pasta, site ou programa do catálogo. _SEGUIR se a frase não começa por "open" e afins."""
    m = re.search(r"^(open|launch|start|run|show|load|go\s+to|bring\s+up|pull\s+up)\s+(?:me\s+)?(?:up\s+)?(.{2,70})$", s)
    if not m:
        return _SEGUIR
    alvo = re.sub(r"\s+for\s+me$|\s+(?:right\s+)?now$|\s+up$", "", m.group(2)).strip()
    if re.search(r"^(?:the\s+|my\s+)?(?:list\s+of\s+(?:my\s+)?)?(?:e-?mails?|inbox|reminders?|tasks?(?!\s+manager)|"
                 r"to-?dos?)\b", alvo):
        return None  # isso é dos outros módulos
    pasta = re.fullmatch(r"(?:the\s+|my\s+)?(?:folder\s+(?:called\s+|named\s+|of\s+(?:the\s+)?)?(.+)|(.+?)\s+folder)", alvo)
    nome_pasta = (pasta.group(1) or pasta.group(2)) if pasta else alvo
    achada = achar_pasta_en(nome_pasta)
    if achada:
        return "abrir_pasta", {"nome": achada[0], "caminho": achada[1]}
    if re.search(r"\bspreadsheets?\b", alvo):
        return None  # uma planilha específica é do módulo de planilhas
    if pasta:
        return trad("Não conheço a pasta \"{nome}\". Conheço: Documentos, Downloads, Área de "
                    "Trabalho, Imagens, Músicas, Vídeos, OneDrive e as planilhas do LaLa.", nome=nome_pasta)
    site = re.sub(r"^(?:the\s+)?(?:(?:web\s*)?site\s+|page\s+)?(?:of\s+)?", "", alvo).strip()
    site = re.sub(r"\s+(?:website|web\s+site|site|page)$", "", site).strip()
    if site in SITES_EN or site in SITES:
        return "abrir_site", {"url": SITES_EN.get(site) or SITES[site]}
    dominio = re.fullmatch(r"(?:https?://)?((?:[a-z0-9-]+\.)+[a-z]{2,10})(/[\w\-./%?=&+#]*)?", site)
    if dominio:
        return "abrir_site", {"url": "https://" + dominio.group(1) + (dominio.group(2) or "")}
    programa = achar_programa_en(alvo)
    if isinstance(programa, tuple):
        return "abrir_programa", {"nome": programa[0], "alvo": programa[1]}
    if isinstance(programa, list):
        return trad("Fiquei em dúvida entre: {nomes}. Diga o nome mais completo.", nomes=", ".join(programa))
    alvo_limpo = re.sub(r"^(?:the|my|a|an)\s+", "", alvo)
    # "show me an example", "start over", "run the tests": só "open"/"launch" respondem "não achei".
    if forcado or (m.group(1) in ("open", "launch") and len(alvo_limpo.split()) <= 2
                   and not re.search(r"[,;:]", alvo)):
        return trad("Não achei um programa, pasta ou site chamado \"{nome}\". "
                    "Escreva `/pc` para ver o que eu sei fazer.", nome=alvo_limpo)
    return None


def tratar(pedido: str) -> str | None:
    """Resposta pronta se o pedido for para o PC; None se for conversa normal."""
    global _pendente
    s = _sem_acentos(pedido.strip()).strip(" .!")
    if _pendente is not None:
        pendente, _pendente = _pendente, None
        if time.time() <= pendente["expira"]:
            if s in ("sim", "s", "confirmo", "confirma", "pode", "ok", "isso", "sim pode", "pode sim") \
                    or (ingles() and s in CONFIRMA_EN):
                return executar(pendente["acao"], **pendente["args"]) if ativo() else desligado()
            if s in ("nao", "n", "cancela", "cancelar", "deixa", "deixa pra la", "esquece") \
                    or (ingles() and s in CANCELA_EN):
                return trad("Cancelado. Não fiz nada.")
    resultado = interpretar(pedido)
    if resultado is None:
        return None
    if isinstance(resultado, str):
        return resultado + ("" if ativo() or resultado != trad(AJUDA) else "\n\n" + desligado())
    acao, args = resultado
    if not ativo():
        return desligado()
    if acao in SENSIVEIS or acao == "fechar_janela":
        _pendente = {"acao": acao, "args": args, "expira": time.time() + VALIDADE_CONFIRMACAO}
        if acao == "fechar_janela":
            return trad("Vou pedir para fechar: {janelas}.\n\nConfirma? Responda **sim** ou **não**.",
                        janelas="; ".join(t for _, t in args["janelas"]))
        extra = (trad(" O LaLa fica fora do ar e só volta quando alguém ligar ou acordar o PC.")
                 if acao != "bloquear" else "")
        return trad("Você pediu para **{acao}**.{extra}\n\nConfirma? Responda **sim** ou **não**.",
                    acao=trad(SENSIVEIS[acao]), extra=extra)
    try:
        return executar(acao, **args)
    except Exception as exc:  # noqa: BLE001
        return trad("Não consegui: {erro}: {detalhe}", erro=type(exc).__name__, detalhe=exc)
