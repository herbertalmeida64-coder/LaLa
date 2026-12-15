"""A ponte (127.0.0.1:8765) responde com o default_model do config.toml quando o IDE não diz o modelo?

Uso: python t_ponte_modelo.py <raiz do LaLa>
lala-1-1-7: o perfil DartRAD do Instalar.ps1 escreve o modelo escolhido (qwen3:4b por omissão) no
default_model do config.toml; o IDE, com o modelo vazio nas definições, não manda o campo «modelo»
e a ponte usa a omissão. Não toca no Ollama nem descarrega nada: o OpenJarvis é um falso e o perfil
é uma pasta temporária.
"""
import asyncio
import atexit
import os
import queue
import shutil
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

raiz = Path(sys.argv[1]).resolve()
PERFIL = tempfile.mkdtemp(prefix="lala_t_ponte_")
atexit.register(shutil.rmtree, PERFIL, ignore_errors=True)  # nada fica no TEMP
os.environ["OPENJARVIS_HOME"] = PERFIL
sys.path.insert(0, str(raiz / "ponte"))
import jarvis_ponte  # noqa: E402

nucleo = jarvis_ponte.nucleo
ok = []


def confere(nome, cond, extra=""):
    ok.append(bool(cond))
    print(("OK   " if cond else "FALHA"), nome, ("  [" + str(extra)[:300] + "]") if not cond else "", flush=True)


def arrancar(default_model, instalados, gb=8.0):
    """Corre o Motor.iniciar com um OpenJarvis falso e uma placa de gb GB (lala-1-2-6); devolve o motor e a mensagem
    «pronto» (ou a de falha)."""
    falso = SimpleNamespace(config=SimpleNamespace(intelligence=SimpleNamespace(default_model=default_model)),
                            list_models=lambda: list(instalados), version="teste")
    abrir, analytics = nucleo.motor_openjarvis.abrir, nucleo.motor_openjarvis.analytics_ligado
    memoria = nucleo.modelo_omissao.memoria_de_video_gb
    nucleo.motor_openjarvis.abrir = lambda _motor: falso
    nucleo.motor_openjarvis.analytics_ligado = lambda _j: False
    nucleo.modelo_omissao.memoria_de_video_gb = lambda: gb
    try:
        motor = nucleo.Motor.__new__(nucleo.Motor)  # sem o fio do ciclo: só o iniciar
        motor.saida = queue.Queue()
        asyncio.run(motor.iniciar())
        return motor, motor.saida.get_nowait()
    finally:
        nucleo.motor_openjarvis.abrir, nucleo.motor_openjarvis.analytics_ligado = abrir, analytics
        nucleo.modelo_omissao.memoria_de_video_gb = memoria


INSTALADOS = ["qwen3.5:9b-q4_K_M", "qwen3:4b", "qwen3-embedding:0.6b"]

# --- 1. a omissão vem do default_model do config.toml -------------------------
motor, msg = arrancar("qwen3:4b", INSTALADOS)
confere("arranque: a omissão é o default_model do config.toml (qwen3:4b)",
        msg[0] == "pronto" and msg[2] == "qwen3:4b", msg)
_, msg = arrancar("qwen3.5:9b-q4_K_M", INSTALADOS)
confere("arranque: com o 9b no config.toml, a omissão é o 9b", msg[0] == "pronto" and msg[2] == "qwen3.5:9b-q4_K_M", msg)
_, msg = arrancar("qwen3:4b", ["qwen3.5:9b-q4_K_M"])
confere("arranque: default_model não instalado e sem 4b nem 2b -> o primeiro instalado (nada se descarrega)",
        msg[0] == "pronto" and msg[2] == "qwen3.5:9b-q4_K_M", msg)

# --- 1b. lala-1-2-6: sem config.toml (default_model vazio) a regra da placa, e o 9b nunca por omissão -------------
COM_2B = ["qwen3.5:9b-q4_K_M", "qwen3:4b", "qwen3.5:2b-q4_K_M", "qwen3-embedding:0.6b"]
m, msg = arrancar("", COM_2B, gb=8.0)
confere("sem config, 8 GB: o 4b (e não o 9b, que é o primeiro da lista), sem nota",
        msg[0] == "pronto" and msg[2] == "qwen3:4b" and m.nota_omissao == "", (msg, m.nota_omissao))
m, msg = arrancar("", COM_2B, gb=2.0)
confere("sem config, 2 GB: o 2b, sem nota", msg[0] == "pronto" and msg[2] == "qwen3.5:2b-q4_K_M" and not m.nota_omissao, msg)
m, msg = arrancar("", ["qwen3.5:9b-q4_K_M", "qwen3.5:2b-q4_K_M"], gb=8.0)
confere("sem config, 8 GB e sem o 4b: o 2b, com nota", msg[2] == "qwen3.5:2b-q4_K_M" and "qwen3:4b" in m.nota_omissao,
        (msg, m.nota_omissao))
m, msg = arrancar("llama3:70b", COM_2B, gb=8.0)
confere("default_model não instalado: o 4b pela regra, com nota que o diz",
        msg[2] == "qwen3:4b" and "llama3:70b" in m.nota_omissao, (msg, m.nota_omissao))
confere("a nota não passa pela fila como «aviso» (que desligava o envio na janela)",
        m.saida.empty() and msg[0] == "pronto", msg)

# --- 2. o pedido do IDE -------------------------------------------------------
escolher = jarvis_ponte.escolher_modelo
confere("pedido sem «modelo» (IDE com o modelo vazio) -> a omissão", escolher({}, INSTALADOS, "qwen3:4b") == "qwen3:4b")
confere("pedido com «modelo» vazio -> a omissão", escolher({"modelo": ""}, INSTALADOS, "qwen3:4b") == "qwen3:4b")
confere("pedido com o 9b instalado («mais fiel») -> o 9b",
        escolher({"modelo": "qwen3.5:9b-q4_K_M"}, INSTALADOS, "qwen3:4b") == "qwen3.5:9b-q4_K_M")
confere("pedido com um modelo que não está instalado -> a omissão (não se descarrega)",
        escolher({"modelo": "llama3:70b"}, INSTALADOS, "qwen3:4b") == "qwen3:4b")
confere("pedido com «modelo» que não é texto -> a omissão",
        escolher({"modelo": ["qwen3:4b"]}, INSTALADOS, "qwen3:4b") == "qwen3:4b")

# --- 3. o modo rápido da conversa usa esse modelo no papel «conversa» --------
motor.omissao = "qwen3:4b"
cfg = motor._papel(nucleo.BUILD_OMISSAO, "conversa", "qwen3:4b")
confere("modo rápido: o papel «conversa» corre com o modelo escolhido (e não com o 9b do build)",
        cfg["modelo"] == "qwen3:4b", cfg)

print(f"\n{sum(ok)}/{len(ok)} certas")
sys.exit(0 if all(ok) else 1)
