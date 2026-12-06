"""Voz do LaLa: lê as respostas em voz alta, tudo dentro do PC.

- Motor: Piper, voz brasileira "Faber" (~/.openjarvis/voz/pt_BR-faber-medium.onnx). Nada vai para a rede.
- As bibliotecas com DLL (onnxruntime, piper) ficam em ~/.openjarvis/voz/libs: o caminho do ambiente
  do LaLa é longo demais para o Windows carregá-las de lá.
- O áudio é gravado num .wav na pasta da voz e tocado pelo próprio Windows (winsound).
"""

from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
import wave
from pathlib import Path

PASTA = Path(os.environ.get("OPENJARVIS_HOME") or (Path.home() / ".openjarvis"))
# Os modelos de voz ficam sempre no perfil de verdade (um perfil de teste não precisa de cópia).
PASTA_VOZ = Path.home() / ".openjarvis" / "voz"
MODELO = PASTA_VOZ / "pt_BR-faber-medium.onnx"
ARQUIVO_CONFIG = PASTA / "voz.json"
MAX_CARACTERES = 3500

_trava = threading.Lock()
_voz = None
_vez = 0            # cada pedido de fala ganha um número; um pedido novo (ou parar) cancela o anterior
_fim = 0.0          # até quando o áudio atual deve estar tocando
_ultimo_erro = ""
_preparando = -1    # número do pedido cujo áudio ainda está sendo gerado

UNIDADES = [(r"\bkWp\b", "quilowatts-pico"), (r"\bMWp\b", "megawatts-pico"), (r"\bWp\b", "watts-pico"),
            (r"\bkWh\b", "quilowatts-hora"), (r"\bMWh\b", "megawatts-hora"), (r"\bkW\b", "quilowatts"),
            (r"\bMW\b", "megawatts"), (r"\bkVA\b", "quilovolt-ampères"), (r"R\$\s*([\d.]+(?:,\d+)?)", r"\1 reais")]


def disponivel() -> bool:
    return MODELO.is_file() and Path(str(MODELO) + ".json").is_file()


def _config() -> dict:
    try:
        dados = json.loads(ARQUIVO_CONFIG.read_text(encoding="utf-8"))
        return dados if isinstance(dados, dict) else {}
    except (OSError, ValueError):
        return {}


def automatica() -> bool:
    """Ler toda resposta em voz alta, sem precisar clicar em Ouvir?"""
    return bool(_config().get("automatica")) and disponivel()


def _definir_automatica(valor: bool) -> None:
    PASTA.mkdir(parents=True, exist_ok=True)
    ARQUIVO_CONFIG.write_text(json.dumps({**_config(), "automatica": valor}, ensure_ascii=False, indent=1),
                              encoding="utf-8")


def limpar(texto: str) -> str:
    """O texto como deve ser falado: sem código, sem marcas de Markdown, sem endereços."""
    t = re.sub(r"```.*?(```|$)", " (trecho de código) ", texto, flags=re.S)
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)            # [texto](link) -> texto
    t = re.sub(r"https?://\S+", " link ", t)
    t = re.sub(r"^\s*\|?[\s:|-]{3,}\|?\s*$", "", t, flags=re.M)  # linha separadora de tabela
    t = t.replace("|", ", ")
    t = re.sub(r"^\s{0,3}#{1,6}\s*", "", t, flags=re.M)
    t = re.sub(r"^\s*[-*•]\s+", "", t, flags=re.M)
    t = re.sub(r"[*_`>~]", "", t)
    t = re.sub(r"\[(\d+)\]", "", t)                           # citações [1]
    t = re.sub(r"[\U0001F000-\U0001FAFF☀-➿️]", "", t)  # emojis e símbolos
    for padrao, falado in UNIDADES:
        t = re.sub(padrao, falado, t)
    t = re.sub(r"\n{2,}", ". ", t)
    t = re.sub(r"\s*\n\s*", ". ", t)
    t = re.sub(r"([.!?:;,])\s*\.", r"\1", t)
    t = re.sub(r"\s{2,}", " ", t).strip()
    if len(t) > MAX_CARACTERES:
        corte = t.rfind(". ", 0, MAX_CARACTERES)
        t = t[:corte + 1 if corte > 500 else MAX_CARACTERES] + " O restante está na tela."
    return t


def _carregar():
    global _voz
    if _voz is None:
        libs = str(PASTA_VOZ / "libs")
        if libs not in sys.path:
            sys.path.insert(0, libs)
        from piper import PiperVoice

        _voz = PiperVoice.load(str(MODELO))
    return _voz


def falando() -> bool:
    """Tocando, ou ainda preparando o áudio de um pedido de fala."""
    return time.time() < _fim or _preparando == _vez


def parar() -> None:
    global _vez, _fim
    _vez += 1
    _fim = 0.0
    try:
        import winsound

        winsound.PlaySound(None, winsound.SND_PURGE)
    except Exception:  # noqa: BLE001
        pass


def _trabalho(texto: str, vez: int) -> None:
    global _fim, _ultimo_erro, _preparando
    try:
        import winsound

        with _trava:  # o modelo não é usado por dois pedidos ao mesmo tempo
            if vez != _vez:
                return
            voz = _carregar()
            # dois nomes alternados: o Windows pode ainda estar com o arquivo anterior aberto
            arquivo = PASTA_VOZ / f"fala-{vez % 2}.wav"
            with wave.open(str(arquivo), "wb") as w:
                voz.synthesize_wav(texto, w)
            with wave.open(str(arquivo), "rb") as w:
                duracao = w.getnframes() / float(w.getframerate() or 1)
        if vez != _vez:
            return
        winsound.PlaySound(str(arquivo), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        _fim = time.time() + duracao
        _ultimo_erro = ""
    except Exception as exc:  # noqa: BLE001 - a voz é um extra: uma falha aqui não derruba a janela
        _ultimo_erro = f"{type(exc).__name__}: {exc}"
    finally:
        if _preparando == vez:
            _preparando = -1


def falar(texto: str) -> bool:
    """Começa a ler o texto em voz alta (em segundo plano). False se não há voz ou não há o que ler."""
    global _vez, _preparando
    if not disponivel():
        return False
    limpo = limpar(texto)
    if not limpo:
        return False
    parar()
    _vez += 1
    _preparando = _vez
    threading.Thread(target=_trabalho, args=(limpo, _vez), daemon=True).start()
    return True


AJUDA = (
    "**Voz do LaLa** (voz Faber, gerada aqui no PC; nada vai para a internet)\n\n"
    "- Clique em **Ouvir** embaixo de uma resposta para escutá-la; clique de novo para parar.\n"
    "- `/voz ligar` — passo a ler todas as respostas em voz alta. `/voz desligar` — volto a ler só quando você clicar.\n"
    "- `/voz parar` — interrompe a leitura. `/voz testar` — diz uma frase de teste.\n"
    "- Para **falar** comigo: clique no microfone ao lado do campo (ou F2), fale e clique de novo. "
    "Com a voz ligada, o que você disser é enviado direto; desligada, fica no campo para você conferir.\n"
    "- **Conversa contínua**: `/conversa` ou F3. Você só fala; eu percebo a pausa, respondo em voz alta e volto a ouvir. "
    "Para encerrar: F3 de novo, ou diga “encerrar conversa”."
)


def comando(pedido: str, canal: str = "pc") -> str | None:
    m = re.match(r"^\s*/voz\b\s*(.*)$", pedido.strip(), re.I)
    if not m:
        return None
    if canal != "pc":
        return "A voz sai pelas caixas de som do PC; esse comando só funciona na janela do LaLa no PC."
    if not disponivel():
        return f"O arquivo da voz não está em `{PASTA_VOZ}`; sem ele não consigo falar."
    acao = m.group(1).strip().lower()
    if acao in ("ligar", "ligada", "on", "sim"):
        _definir_automatica(True)
        falar("Voz ligada. Vou ler as respostas em voz alta.")
        return "Voz **ligada**: vou ler cada resposta em voz alta. Para parar no meio, `/voz parar` ou clique em **Ouvir**."
    if acao in ("desligar", "desligada", "off", "nao", "não"):
        _definir_automatica(False)
        parar()
        return "Voz **desligada**: só leio quando você clicar em **Ouvir**."
    if acao in ("parar", "pare", "calar", "silencio", "silêncio"):
        parar()
        return "Parei de falar."
    if acao in ("testar", "teste"):
        falar("Olá! Esta é a voz do LaLa, gerada aqui mesmo no seu computador.")
        return "Dizendo a frase de teste. Se não ouvir nada, confira o volume e a saída de som do Windows."
    estado = "ligada (leio todas as respostas)" if automatica() else "desligada (leio só ao clicar em **Ouvir**)"
    erro = f"\n\nÚltima falha: `{_ultimo_erro}`" if _ultimo_erro else ""
    return f"Leitura automática: {estado}.{erro}\n\n" + AJUDA
