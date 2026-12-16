"""O modelo de conversa por omissão quando o config.toml não escolhe um que esteja instalado (lala-1-2-6).

A janela e a ponte arrancam pelo mesmo Motor.iniciar (jarvis_gui.pyw), que chama escolher(). A regra é a do Instalar.ps1
(SugestaoDeModelo): o qwen3:4b com 4 GB de vídeo ou mais, senão o qwen3.5:2b-q4_K_M. O 9b nunca é escolhido por omissão:
só se for o default_model do config.toml, ou o único modelo de conversa instalado. Nunca se descarrega nada: a escolha é
sempre entre os modelos que o Ollama já tem.
"""
from __future__ import annotations

import os
import subprocess
from typing import Callable, NamedTuple

MODELO_4B = "qwen3:4b"
MODELO_2B = "qwen3.5:2b-q4_K_M"
LIMIAR_GB = 4  # igual ao Instalar.ps1: function SugestaoDeModelo($gb) { if ($gb -ge 4) ...

# A mesma chave do Registro que o MemoriaDeVideoGB do Instalar.ps1 lê (o valor de 64 bits de cada placa).
_CLASSE_VIDEO = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
_VALOR_MEMORIA = "HardwareInformation.qwMemorySize"
_GB = 1024 ** 3
_LIMITE_CIM_S = 15


class Escolha(NamedTuple):
    """modelo: o escolhido ("" se não houver nenhum instalado); motivo: None se não há nada a avisar, senão
    "regra" (o configurado faltava: veio da regra da placa), "outro" (o da regra não está instalado: veio o outro dos
    dois) ou "primeiro" (nem o 4b nem o 2b instalados: veio o primeiro da lista); sugerido: o modelo da regra."""
    modelo: str
    motivo: str | None
    sugerido: str


def sugestao(gb: float) -> str:
    """O modelo da regra da placa: o 4b com LIMIAR_GB de vídeo ou mais; abaixo disso (ou sem placa), o 2b."""
    return MODELO_4B if gb >= LIMIAR_GB else MODELO_2B


def escolher(configurado: str | None, instalados: list[str], memoria_gb: Callable[[], float]) -> Escolha:
    """O default_model do config.toml se estiver instalado; senão a regra da placa entre os instalados.

    memoria_gb só é chamada quando é preciso (o default_model escolhido e instalado não lê a placa)."""
    if configurado and configurado in instalados:
        return Escolha(configurado, None, "")
    if not instalados:
        return Escolha(configurado or "", None, "")
    regra = sugestao(memoria_gb())
    outro = MODELO_2B if regra == MODELO_4B else MODELO_4B
    if regra in instalados:
        return Escolha(regra, "regra" if configurado else None, regra)
    if outro in instalados:
        return Escolha(outro, "outro", regra)
    return Escolha(instalados[0], "primeiro", regra)


def _maior_no_registro() -> float:
    import winreg  # só existe no Windows; fora dele a placa conta como 0

    maior = 0.0
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _CLASSE_VIDEO) as classe:
        i = 0
        while True:
            try:
                nome = winreg.EnumKey(classe, i)
            except OSError:
                break
            i += 1
            if not nome.startswith("0"):  # como o 0* do Instalar.ps1: 0000, 0001, ... (não a pasta Properties)
                continue
            try:
                with winreg.OpenKey(classe, nome) as placa:
                    valor, _tipo = winreg.QueryValueEx(placa, _VALOR_MEMORIA)
            except OSError:
                continue
            if isinstance(valor, bytes):  # há drivers que o gravam como REG_BINARY
                valor = int.from_bytes(valor[:8], "little")
            if isinstance(valor, int) and valor > maior:
                maior = float(valor)
    return maior


def _powershell() -> str:
    """O powershell.exe do Windows pelo caminho completo (reparo LOW da Segurança na lala-1-2-6): pelo nome, o Windows
    procurava-o primeiro na pasta atual e no PATH, onde outro programa com esse nome podia estar."""
    sistema = os.environ.get("SystemRoot") or r"C:\Windows"
    return os.path.join(sistema, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")


def _maior_no_cim() -> float:
    """Reserva, como no Instalar.ps1: o Win32_VideoController (para lá de 4 GB ele mostra 4)."""
    saida = subprocess.run(
        [_powershell(), "-NoProfile", "-NonInteractive", "-Command",
         "(Get-CimInstance Win32_VideoController -ErrorAction SilentlyContinue | "
         "Measure-Object -Property AdapterRAM -Maximum).Maximum"],
        capture_output=True, text=True, timeout=_LIMITE_CIM_S, stdin=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip()
    return float(saida) if saida else 0.0


def memoria_de_video_gb() -> float:
    """A memória de vídeo da maior placa, em GB, com uma casa decimal; 0 se não der para ler."""
    maior = 0.0
    try:
        maior = _maior_no_registro()
    except (ImportError, OSError):
        pass
    if maior <= 0:
        try:
            maior = _maior_no_cim()
        except (OSError, ValueError, subprocess.SubprocessError):
            maior = 0.0
    return round(maior / _GB, 1)
