"""Voz do LaLa: lê as respostas em voz alta, tudo dentro do PC.

- Motor: Piper. Em português, a voz brasileira "Faber" (~/.openjarvis/voz/pt_BR-faber-medium.onnx).
  Em inglês, a primeira voz Piper em inglês achada na mesma pasta (en_US-*.onnx, depois en_GB-*.onnx,
  sempre com o .onnx.json ao lado). Nenhuma voz em inglês vem instalada e nada é baixado aqui: sem ela,
  o LaLa não lê texto em inglês com a voz brasileira; avisa que a voz em inglês falta.
- Nada vai para a rede.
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

from idioma import N_, ingles, trad

PASTA = Path(os.environ.get("OPENJARVIS_HOME") or (Path.home() / ".openjarvis"))
# Os modelos de voz ficam sempre no perfil de verdade (um perfil de teste não precisa de cópia).
PASTA_VOZ = Path.home() / ".openjarvis" / "voz"
MODELO = PASTA_VOZ / "pt_BR-faber-medium.onnx"
# Vozes Piper em inglês procuradas em PASTA_VOZ, nesta ordem (a primeira em ordem alfabética de cada padrão).
PADROES_INGLES = ("en_US-*.onnx", "en_GB-*.onnx")
ARQUIVO_CONFIG = PASTA / "voz.json"
MAX_CARACTERES = 3500

_trava = threading.Lock()
_voz = None
_voz_arquivo: Path | None = None   # modelo carregado em _voz (muda quando o idioma muda)
_vez = 0            # cada pedido de fala ganha um número; um pedido novo (ou parar) cancela o anterior
_fim = 0.0          # até quando o áudio atual deve estar tocando
_ultimo_erro = ""
_preparando = -1    # número do pedido cujo áudio ainda está sendo gerado

# Vocabulário falado (não é texto de tela): unidades por extenso, em cada idioma.
UNIDADES = [(r"\bkWp\b", "quilowatts-pico"), (r"\bMWp\b", "megawatts-pico"), (r"\bWp\b", "watts-pico"),
            (r"\bkWh\b", "quilowatts-hora"), (r"\bMWh\b", "megawatts-hora"), (r"\bkW\b", "quilowatts"),
            (r"\bMW\b", "megawatts"), (r"\bkVA\b", "quilovolt-ampères"), (r"R\$\s*([\d.]+(?:,\d+)?)", r"\1 reais")]
UNIDADES_EN = [(r"\bkWp\b", "kilowatts peak"), (r"\bMWp\b", "megawatts peak"), (r"\bWp\b", "watts peak"),
               (r"\bkWh\b", "kilowatt-hours"), (r"\bMWh\b", "megawatt-hours"), (r"\bkW\b", "kilowatts"),
               (r"\bMW\b", "megawatts"), (r"\bkVA\b", "kilovolt-amperes"),
               (r"R\$\s*(\d(?:[\d.,]*\d)?)", r"\1 reais")]   # aceita 1,234.56 e 1.234,56

FRASE_TESTE = N_("Olá! Esta é a voz do LaLa, gerada aqui mesmo no seu computador.")


def _com_json(arquivo: Path) -> bool:
    return arquivo.is_file() and Path(str(arquivo) + ".json").is_file()


def modelo_ingles() -> Path | None:
    """A voz Piper em inglês achada em PASTA_VOZ (com o .onnx.json ao lado), ou None."""
    for padrao in PADROES_INGLES:
        for arquivo in sorted(PASTA_VOZ.glob(padrao)):
            if _com_json(arquivo):
                return arquivo
    return None


def modelo() -> Path | None:
    """O arquivo da voz do idioma atual, ou None se ela não estiver instalada."""
    if ingles():
        return modelo_ingles()
    return MODELO if _com_json(MODELO) else None


def disponivel() -> bool:
    """Há voz para o idioma atual? (Em inglês, só com uma voz Piper em inglês instalada.)"""
    return modelo() is not None


def nome_voz() -> str:
    """Nome da voz do idioma atual, para mostrar ("Faber", "Lessac"...); "" se não houver."""
    arquivo = modelo()
    if arquivo is None:
        return ""
    if arquivo == MODELO:
        return "Faber"
    partes = arquivo.stem.split("-")   # en_US-ljspeech-medium -> ljspeech
    nome = partes[1] if len(partes) > 1 else arquivo.stem
    return {"ljspeech": "LJ Speech"}.get(nome, nome.replace("_", " ").title())


def frase_teste() -> str:
    """A frase de teste da voz, no idioma atual."""
    return trad(FRASE_TESTE)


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
    trecho = " (" + trad("trecho de código") + ") "
    t = re.sub(r"```.*?(```|$)", lambda _m: trecho, texto, flags=re.S)
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)            # [texto](link) -> texto
    t = re.sub(r"https?://\S+", " link ", t)
    t = re.sub(r"^\s*\|?[\s:|-]{3,}\|?\s*$", "", t, flags=re.M)  # linha separadora de tabela
    t = t.replace("|", ", ")
    t = re.sub(r"^\s{0,3}#{1,6}\s*", "", t, flags=re.M)
    t = re.sub(r"^\s*[-*•]\s+", "", t, flags=re.M)
    t = re.sub(r"[*_`>~]", "", t)
    t = re.sub(r"\[(\d+)\]", "", t)                           # citações [1]
    t = re.sub(r"[\U0001F000-\U0001FAFF☀-➿️]", "", t)  # emojis e símbolos
    for padrao, falado in (UNIDADES_EN if ingles() else UNIDADES):
        t = re.sub(padrao, falado, t)
    t = re.sub(r"\n{2,}", ". ", t)
    t = re.sub(r"\s*\n\s*", ". ", t)
    t = re.sub(r"([.!?:;,])\s*\.", r"\1", t)
    t = re.sub(r"\s{2,}", " ", t).strip()
    if len(t) > MAX_CARACTERES:
        corte = t.rfind(". ", 0, MAX_CARACTERES)
        t = t[:corte + 1 if corte > 500 else MAX_CARACTERES] + " " + trad("O restante está na tela.")
    return t


def _carregar(arquivo: Path):
    global _voz, _voz_arquivo
    if _voz is None or _voz_arquivo != arquivo:
        libs = str(PASTA_VOZ / "libs")
        if libs not in sys.path:
            sys.path.insert(0, libs)
        from piper import PiperVoice

        _voz = PiperVoice.load(str(arquivo))
        _voz_arquivo = arquivo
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


def _trabalho(texto: str, vez: int, arquivo_modelo: Path) -> None:
    global _fim, _ultimo_erro, _preparando
    try:
        import winsound

        with _trava:  # o modelo não é usado por dois pedidos ao mesmo tempo
            if vez != _vez:
                return
            voz = _carregar(arquivo_modelo)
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
    """Começa a ler o texto em voz alta (em segundo plano). False se não há voz ou não há o que ler.

    A voz é a do idioma atual: em inglês sem voz em inglês instalada, não fala (nunca usa a brasileira)."""
    global _vez, _preparando
    arquivo_modelo = modelo()
    if arquivo_modelo is None:
        return False
    limpo = limpar(texto)
    if not limpo:
        return False
    parar()
    _vez += 1
    _preparando = _vez
    threading.Thread(target=_trabalho, args=(limpo, _vez, arquivo_modelo), daemon=True).start()
    return True


AJUDA = N_(
    "**Voz do LaLa** (voz Faber, gerada aqui no PC; nada vai para a internet)\n\n"
    "- Clique em **Ouvir** embaixo de uma resposta para escutá-la; clique de novo para parar.\n"
    "- `/voz ligar` — passo a ler todas as respostas em voz alta. `/voz desligar` — volto a ler só quando você clicar.\n"
    "- `/voz parar` — interrompe a leitura. `/voz testar` — diz uma frase de teste.\n"
    "- Para **falar** comigo: clique no microfone ao lado do campo (ou F2), fale e clique de novo. "
    "Com a voz ligada, o que você disser é enviado direto; desligada, fica no campo para você conferir.\n"
    "- **Conversa contínua**: `/conversa` ou F3. Você só fala; eu percebo a pausa, respondo em voz alta e volto a ouvir. "
    "Para encerrar: F3 de novo, ou diga “encerrar conversa”."
)
# Só aparece em inglês, quando não há voz Piper em inglês em PASTA_VOZ.
AVISO_SEM_INGLES = N_(
    "A voz em inglês não está instalada, então a leitura em voz alta fica indisponível em inglês até ela "
    "ser instalada. Para instalar, coloque uma voz Piper em inglês (um arquivo `en_US-*.onnx` ou "
    "`en_GB-*.onnx`, junto com o `.onnx.json` dele) em `{pasta}`. Os comandos `/voz` continuam funcionando."
)


def _aviso_sem_ingles() -> str:
    return trad(AVISO_SEM_INGLES, pasta=PASTA_VOZ)


def comando(pedido: str, canal: str = "pc") -> str | None:
    m = re.match(r"^\s*/voz\b\s*(.*)$", pedido.strip(), re.I)
    if not m:
        return None
    if canal != "pc":
        return trad("A voz sai pelas caixas de som do PC; esse comando só funciona na janela do LaLa no PC.")
    tem_voz = disponivel()
    if not tem_voz and not ingles():
        return trad("O arquivo da voz não está em `{pasta}`; sem ele não consigo falar.", pasta=PASTA_VOZ)
    # Em inglês sem voz em inglês: os comandos seguem valendo, mas nada é lido em voz alta.
    sem_ingles = not tem_voz
    acao = m.group(1).strip().lower()
    if acao in ("ligar", "ligada", "on", "sim"):
        _definir_automatica(True)
        if sem_ingles:
            return trad("Leitura automática **ligada**, mas ainda sem efeito em inglês.") + "\n\n" + _aviso_sem_ingles()
        falar(trad("Voz ligada. Vou ler as respostas em voz alta."))
        return trad("Voz **ligada**: vou ler cada resposta em voz alta. Para parar no meio, `/voz parar` ou "
                    "clique em **Ouvir**.")
    if acao in ("desligar", "desligada", "off", "nao", "não"):
        _definir_automatica(False)
        parar()
        return trad("Voz **desligada**: só leio quando você clicar em **Ouvir**.")
    if acao in ("parar", "pare", "calar", "silencio", "silêncio"):
        parar()
        return trad("Parei de falar.")
    if acao in ("testar", "teste"):
        if sem_ingles:
            return _aviso_sem_ingles()
        falar(frase_teste())
        return trad("Dizendo a frase de teste. Se não ouvir nada, confira o volume e a saída de som do Windows.")
    estado = (trad("ligada (leio todas as respostas)") if _config().get("automatica")
              else trad("desligada (leio só ao clicar em **Ouvir**)"))
    erro = "\n\n" + trad("Última falha: `{erro}`", erro=_ultimo_erro) if _ultimo_erro else ""
    aviso = "\n\n" + _aviso_sem_ingles() if sem_ingles else ""
    return trad("Leitura automática: {estado}.", estado=estado) + erro + aviso + "\n\n" + trad(AJUDA)
