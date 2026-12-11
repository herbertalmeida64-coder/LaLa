"""Ouvido do LaLa: grava o microfone e transcreve a fala, tudo dentro do PC.

- Transcrição: Whisper "small" (faster-whisper, só CPU), em ~/.openjarvis/voz/whisper-small.
  O modelo é multilíngue: transcreve no idioma atual do LaLa (português ou inglês).
- Gravação: sounddevice, 16 kHz mono. O áudio fica só na memória; nada é gravado em disco
  e nada vai para a rede.
- As bibliotecas ficam em ~/.openjarvis/voz/libs (mesmo motivo da voz: caminho curto para as DLL).
"""

from __future__ import annotations

import os
import re
import sys
import threading
import time
from pathlib import Path

from idioma import N_, ingles, trad

PASTA_VOZ = Path.home() / ".openjarvis" / "voz"
LIBS = PASTA_VOZ / "libs"
MODELO = PASTA_VOZ / "whisper-small"
TAXA = 16000
MAX_SEGUNDOS = 120
# Ajuda o Whisper com o vocabulário da casa; não é lido como pergunta. Um por idioma: um prompt
# em português puxaria a transcrição em inglês para palavras em português.
VOCABULARIO = "LaLa, programação, código, Dart, Flutter, Delphi, Python, função, classe, projeto."
VOCABULARIO_EN = "LaLa, programming, code, Dart, Flutter, Delphi, Python, function, class, project."
# Com a função opcional "solar" (perfil.py), o vocabulário de energia solar vem junto.
VOCABULARIO_SOLAR = " Energia solar fotovoltaica, usina, inversor, módulos, kWp, kWh, obra."
VOCABULARIO_SOLAR_EN = " Solar photovoltaic energy, solar plant, inverter, modules, kWp, kWh, job site."
# Frases que encerram a conversa contínua, nos dois idiomas (o Whisper escreve no idioma atual).
RE_ENCERRAR = re.compile(r"\W*(?:(?:encerrar|parar|terminar|desligar|fechar)(?: a)? conversa"
                         r"|(?:end|stop|finish|close|quit)(?: the)? conversation)\W*", re.I)

MSG_MICROFONE = N_("Não consegui abrir o microfone. Confira se há um microfone ligado e se o Windows "
                   "permite que aplicativos o usem (Configurações › Privacidade › Microfone). ({erro})")
MSG_FALHOU = N_("A transcrição falhou: {tipo}: {erro}")
MSG_SEM_MODELO = N_("O modelo de transcrição não está em `{pasta}`.")

_trava = threading.Lock()
_modelo = None
_fluxo = None
_blocos: list = []
_inicio = 0.0
_estado = "parado"          # parado | gravando | transcrevendo
_resultado: tuple[str, str] | None = None   # (texto, erro), à espera de a janela buscar
_vez = 0


def disponivel() -> bool:
    return ((MODELO / "model.bin").is_file() and (LIBS / "faster_whisper").is_dir()
            and (LIBS / "sounddevice.py").is_file())


def estado() -> str:
    return _estado


def _libs() -> None:
    if str(LIBS) not in sys.path:
        sys.path.insert(0, str(LIBS))
    os.environ.setdefault("HF_HUB_OFFLINE", "1")           # o modelo é local: nada de procurar na rede
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")


def _carregar():
    global _modelo
    with _trava:
        if _modelo is None:
            _libs()
            from faster_whisper import WhisperModel

            _modelo = WhisperModel(str(MODELO), device="cpu", compute_type="int8")
    return _modelo


def _aquecer() -> None:
    try:
        _carregar()
    except Exception:  # noqa: BLE001 - o erro aparece de novo, com mensagem, na transcrição
        pass


def iniciar() -> str:
    """Começa a gravar. Devolve "" se deu certo, ou a mensagem de erro."""
    global _fluxo, _blocos, _inicio, _estado, _resultado, _vez
    if _estado != "parado" or _conv_ativa:
        return trad("Já estou ouvindo ou transcrevendo.")
    if not disponivel():
        return trad(MSG_SEM_MODELO, pasta=MODELO)
    try:
        _libs()
        import sounddevice as sd

        _blocos = []
        blocos = _blocos

        def receber(dados, quadros, tempo, situacao):  # chamada pela placa de som
            if len(blocos) * quadros < MAX_SEGUNDOS * TAXA:
                blocos.append(dados.copy())

        _fluxo = sd.InputStream(samplerate=TAXA, channels=1, dtype="float32", callback=receber)
        _fluxo.start()
    except Exception as exc:  # noqa: BLE001
        _fluxo = None
        return trad(MSG_MICROFONE, erro=exc)
    _vez += 1
    _resultado = None
    _inicio = time.time()
    _estado = "gravando"
    threading.Thread(target=_aquecer, daemon=True).start()  # o modelo carrega enquanto você fala
    return ""


def segundos() -> float:
    return time.time() - _inicio if _estado == "gravando" else 0.0


def _fechar_fluxo() -> None:
    global _fluxo
    fluxo, _fluxo = _fluxo, None
    if fluxo is not None:
        try:
            fluxo.stop()
            fluxo.close()
        except Exception:  # noqa: BLE001
            pass


def cancelar() -> None:
    """Para tudo e joga fora o que foi gravado."""
    global _estado, _blocos, _resultado, _vez
    _vez += 1
    _fechar_fluxo()
    _blocos = []
    _resultado = None
    _estado = "parado"


def vocabulario() -> str:
    """O prompt do Whisper no idioma atual, com o vocabulário solar só se essa função foi pedida."""
    import perfil  # noqa: PLC0415

    solar = perfil.ativa("solar")
    if ingles():
        return VOCABULARIO_EN + (VOCABULARIO_SOLAR_EN if solar else "")
    return VOCABULARIO + (VOCABULARIO_SOLAR if solar else "")


def transcrever(audio) -> str:
    """Texto falado num vetor float32 a 16 kHz, no idioma atual do LaLa."""
    modelo = _carregar()
    opcoes = dict(language="en" if ingles() else "pt", beam_size=5, initial_prompt=vocabulario(),
                  condition_on_previous_text=False)
    try:
        trechos, _ = modelo.transcribe(audio, vad_filter=True, **opcoes)
        texto = " ".join(t.text.strip() for t in trechos)
    except (ImportError, RuntimeError, OSError):  # filtro de silêncio indisponível: segue sem ele
        trechos, _ = modelo.transcribe(audio, **opcoes)
        texto = " ".join(t.text.strip() for t in trechos)
    return " ".join(texto.split())


def _trabalho(blocos: list, vez: int) -> None:
    global _estado, _resultado
    texto, erro = "", ""
    try:
        import numpy as np

        audio = np.concatenate(blocos)[:, 0] if blocos else np.zeros(0, dtype="float32")
        if len(audio) < TAXA * 0.4:
            erro = trad("A gravação ficou curta demais. Clique no microfone, fale e clique de novo.")
        elif float(np.sqrt(np.mean(audio ** 2))) < 0.0015:
            erro = trad("Não captei som nenhum. Confira qual microfone é o padrão do Windows e o volume dele.")
        else:
            texto = transcrever(audio)
            if not texto:
                erro = trad("Não entendi nenhuma fala na gravação.")
    except Exception as exc:  # noqa: BLE001
        erro = trad(MSG_FALHOU, tipo=type(exc).__name__, erro=exc)
    if vez == _vez:
        _resultado = (texto, erro)
        _estado = "parado"


def terminar() -> None:
    """Para de gravar e transcreve em segundo plano; a janela busca o texto com resultado()."""
    global _estado, _blocos
    if _estado != "gravando":
        return
    _fechar_fluxo()
    blocos, _blocos = _blocos, []
    _estado = "transcrevendo"
    threading.Thread(target=_trabalho, args=(blocos, _vez), daemon=True).start()


# ---- conversa contínua ------------------------------------------------------
# O microfone fica aberto; um detector de fala percebe quando você começa e quando termina
# (silêncio de ~1 s) e só então transcreve. Enquanto o LaLa pensa ou fala, a escuta fica
# em pausa e o som é descartado, para ele não ouvir a própria voz pelas caixas.

BLOCO = 480                 # 30 ms a 16 kHz
SILENCIO_FIM = 1.0          # segundos de silêncio que encerram uma fala
FALA_MINIMA = 0.35          # falas mais curtas que isso são ruído (um clique, uma tosse)
FALA_MAXIMA = 60.0
PISO = 0.003                # volume mínimo para contar como fala, mesmo em sala silenciosa

_conv_ativa = False
_conv_pausa = False
_conv_fase = "parado"       # parado | ouvindo | falando | transcrevendo | pausado
_conv_fila = None           # blocos vindos da placa de som
_conv_falas: list[str] = []
_conv_erro = ""


class Detector:
    """Separa as falas do silêncio, bloco a bloco. Sem placa de som, para poder ser testado."""

    def __init__(self) -> None:
        self.ruido = 0.0
        self.calibre: list = []     # volumes dos últimos blocos, para estimar o ruído de fundo
        self.reiniciar()

    def reiniciar(self) -> None:
        self.previa: list = []      # ~300 ms antes da fala, para não cortar a primeira sílaba
        self.fala: list = []
        self.altos = 0
        self.baixos = 0
        self.em_fala = False

    def alimentar(self, bloco):
        """Recebe um bloco; devolve o áudio de uma fala completa quando ela termina, senão None."""
        import numpy as np

        if not len(bloco):
            return None
        volume = float(np.std(bloco))                # desvio-padrão: ignora o desnível fixo de algumas placas
        # Fundo = os blocos mais baixos dos últimos 5 s: acompanha um ventilador que liga e não
        # se confunde com a fala, que sempre tem vãos entre as sílabas.
        self.calibre.append(volume)
        self.calibre = self.calibre[-170:]
        self.ruido = float(np.percentile(self.calibre, 5))
        if len(self.calibre) < 10:                   # primeiros 300 ms: só mede, ainda não decide nada
            self.previa = (self.previa + [bloco])[-10:]
            return None
        alto = volume > max(PISO, self.ruido * 2.5)
        if not self.em_fala:
            self.previa.append(bloco)
            self.previa = self.previa[-10:]
            self.altos = self.altos + 1 if alto else 0
            if self.altos >= 4:                                   # ~120 ms seguidos de som: é fala
                self.em_fala, self.fala, self.baixos = True, list(self.previa), 0
            return None
        self.fala.append(bloco)
        self.baixos = 0 if alto else self.baixos + 1
        duracao = len(self.fala) * BLOCO / TAXA
        if self.baixos * BLOCO / TAXA >= SILENCIO_FIM or duracao >= FALA_MAXIMA:
            audio = np.concatenate(self.fala)
            falado = duracao - self.baixos * BLOCO / TAXA
            self.reiniciar()
            return audio if falado >= FALA_MINIMA else None
        return None


def _conversa_trabalho(fila, vez: int) -> None:
    global _conv_fase, _conv_erro
    import queue

    detector = Detector()
    descartar_ate = 0.0
    pausado_antes = False
    while _conv_ativa and vez == _vez:
        try:
            bloco = fila.get(timeout=0.2)
        except queue.Empty:
            continue
        agora = time.time()
        if _conv_pausa:
            pausado_antes = True
            _conv_fase = "pausado"
            continue
        if pausado_antes:               # acabou a pausa: ignora o rabo do som das caixas
            pausado_antes = False
            detector.reiniciar()
            descartar_ate = agora + 0.4
        if agora < descartar_ate:
            continue
        audio = detector.alimentar(bloco[:, 0])
        _conv_fase = "falando" if detector.em_fala else "ouvindo"
        if audio is None:
            continue
        _conv_fase = "transcrevendo"
        try:
            texto = transcrever(audio)
        except Exception as exc:  # noqa: BLE001
            _conv_erro = trad(MSG_FALHOU, tipo=type(exc).__name__, erro=exc)
            texto = ""
        while not fila.empty():         # o que entrou durante a transcrição não conta
            try:
                fila.get_nowait()
            except queue.Empty:
                break
        if texto and vez == _vez and _conv_ativa:
            _conv_falas.append(texto)
    if vez == _vez:
        _conv_fase = "parado"


def iniciar_conversa() -> str:
    """Abre o microfone em modo contínuo. Devolve "" ou a mensagem de erro."""
    global _fluxo, _conv_ativa, _conv_pausa, _conv_fase, _conv_fila, _conv_erro, _vez
    if _conv_ativa:
        return ""
    if _estado != "parado":
        return trad("Termine a gravação em andamento antes de começar a conversa.")
    if not disponivel():
        return trad(MSG_SEM_MODELO, pasta=MODELO)
    try:
        import queue

        _libs()
        import sounddevice as sd

        fila = queue.Queue()

        def receber(dados, quadros, tempo, situacao):
            fila.put(dados.copy())

        _fluxo = sd.InputStream(samplerate=TAXA, channels=1, dtype="float32", blocksize=BLOCO,
                                callback=receber)
        _fluxo.start()
    except Exception as exc:  # noqa: BLE001
        _fluxo = None
        return trad(MSG_MICROFONE, erro=exc)
    _vez += 1
    _conv_fila, _conv_erro = fila, ""
    _conv_falas.clear()
    _conv_ativa, _conv_pausa, _conv_fase = True, False, "ouvindo"
    threading.Thread(target=_aquecer, daemon=True).start()
    threading.Thread(target=_conversa_trabalho, args=(fila, _vez), daemon=True).start()
    return ""


def parar_conversa() -> None:
    global _conv_ativa, _conv_fase, _vez
    if not _conv_ativa:
        return
    _conv_ativa = False
    _vez += 1
    _fechar_fluxo()
    _conv_falas.clear()
    _conv_fase = "parado"


def em_conversa() -> bool:
    return _conv_ativa


def encerra_conversa(fala: str) -> bool:
    """A fala pede para encerrar a conversa contínua? ("encerrar conversa", "end conversation"...)"""
    return bool(RE_ENCERRAR.fullmatch(fala or ""))


def pausar(sim: bool) -> None:
    """A janela avisa quando o LaLa está pensando ou falando: nesse tempo nada é ouvido."""
    global _conv_pausa
    _conv_pausa = bool(sim)


def fase() -> str:
    return _conv_fase if _conv_ativa else "parado"


def proxima_fala() -> str | None:
    return _conv_falas.pop(0) if _conv_falas else None


def erro_conversa() -> str:
    global _conv_erro
    e, _conv_erro = _conv_erro, ""
    return e


def resultado() -> tuple[str, str] | None:
    """(texto, erro) da última gravação, uma vez só; None enquanto não há."""
    global _resultado
    r, _resultado = _resultado, None
    return r
