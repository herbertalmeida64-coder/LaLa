"""O adaptador gui/motor_openjarvis.py mantém o comportamento atual com o OpenJarvis instalado?

Uso: python t_motor_openjarvis.py <gui>
Corre com o Python do .venv do OpenJarvis. Usa um perfil temporário com o config.toml que o
Instalar.ps1 escreve. A única coisa que toca no Ollama é listar os modelos em 127.0.0.1 (leve).
"""
import asyncio, os, re, sys, tempfile
from pathlib import Path

gui_dir = Path(sys.argv[1]).resolve()
raiz = gui_dir.parent
perfil = Path(tempfile.mkdtemp(prefix="lala_t_motor_"))
os.environ["OPENJARVIS_HOME"] = str(perfil)
for nome, valor in (("NIM_HOST", "http://127.0.0.1:9"), ("OPENJARVIS_NO_UPDATE_CHECK", "1"),
                    ("DO_NOT_TRACK", "1"), ("OPENJARVIS_NO_ANALYTICS", "1"),
                    ("HF_HUB_OFFLINE", "1"), ("HF_HUB_DISABLE_TELEMETRY", "1")):
    os.environ[nome] = valor
sys.path.insert(0, str(gui_dir))
ok = []


def confere(nome, cond, extra=""):
    ok.append(bool(cond))
    print(("OK   " if cond else "FALHA"), nome, ("  [" + str(extra)[:300] + "]") if not cond else "", flush=True)


def config_do_instalador() -> str:
    """O texto do config.toml tal como o empacotar/Instalar.ps1 o escreve."""
    ps1 = (raiz / "empacotar" / "Instalar.ps1").read_text(encoding="utf-8-sig")
    achado = re.search(r"\$texto = @'\r?\n(.*?)\r?\n'@", ps1, re.S)
    return achado.group(1) if achado else ""


# --- 1. config do instalador: telemetria desligada --------------------------
texto = config_do_instalador()
confere("Instalar.ps1 tem o bloco do config.toml", "[analytics]" in texto, texto[:80])
(perfil / "config.toml").write_text(texto, encoding="utf-8")

from openjarvis.core.config import load_config  # noqa: E402

cfg = load_config(perfil / "config.toml")
confere("config do LaLa: [analytics] enabled = false", cfg.analytics.enabled is False, cfg.analytics)
confere("config do LaLa: servidor só em 127.0.0.1", cfg.server.host == "127.0.0.1", cfg.server.host)
confere("config do LaLa: motor ollama", cfg.engine.default == "ollama", cfg.engine.default)

import motor_openjarvis as m  # noqa: E402

# --- 2. contrato com os internos do OpenJarvis ------------------------------
confere("contrato com o OpenJarvis instalado sem problemas", m.conferir_contrato() == [], m.conferir_contrato())

# --- 3. mensagens -----------------------------------------------------------
msgs = m.mensagens("sistema X", [("user", "olá"), ("assistant", "oi"), ("user", "tudo?")])
papeis = [str(getattr(x.role, "value", x.role)) for x in msgs]
confere("mensagens: sistema primeiro, depois a conversa pela ordem",
        papeis == ["system", "user", "assistant", "user"] and msgs[0].content == "sistema X"
        and msgs[3].content == "tudo?", papeis)


# --- 4. stream: passa os argumentos tal como estão e devolve os pedaços ------
class MotorFalso:
    def __init__(self):
        self.chamada = None

    async def stream(self, mensagens, **kw):
        self.chamada = (mensagens, kw)
        for p in ("Olá", "", ", mundo"):
            yield p


class JarvisFalso:
    def __init__(self):
        self._engine = MotorFalso()


async def recolher(j, **kw):
    return [p async for p in m.stream(j, msgs, **kw)]


jf = JarvisFalso()
pedacos = asyncio.run(recolher(jf, model="qwen", temperature=0.3, max_tokens=50,
                               think=False, num_ctx=8192, num_gpu=0))
confere("stream devolve os pedaços pela ordem (vazios incluídos)", pedacos == ["Olá", "", ", mundo"], pedacos)
enviados, kw = jf._engine.chamada
confere("stream envia as mensagens sem mudar", enviados is msgs)
confere("stream envia model, temperature, max_tokens e as opções do Ollama",
        kw == {"model": "qwen", "temperature": 0.3, "max_tokens": 50, "think": False,
               "num_ctx": 8192, "num_gpu": 0}, kw)

# --- 5. abrir de verdade (Ollama em 127.0.0.1, só lista modelos) -------------
try:
    j = m.abrir()
except Exception as exc:  # noqa: BLE001
    j = None
    confere("abrir: motor ollama pronto (o Ollama está a correr?)", False, f"{type(exc).__name__}: {exc}")
if j is not None:
    try:
        modelos = j.list_models()
        confere("abrir: motor ollama pronto e lista modelos", m.motor_pronto(j) and isinstance(modelos, list), modelos)
        confere("abrir: o motor em uso (com os embrulhos) aceita as opções",
                m.conferir_instancia(j) == [], (type(j._engine).__name__, m.conferir_instancia(j)))
        confere("abrir: telemetria desligada no Jarvis aberto", m.analytics_ligado(j) is False)
        confere("abrir: temperatura por omissão é um número", isinstance(m.temperatura_omissao(j), float))
    finally:
        j.close()

# --- 6. o aviso de telemetria liga-se se o config disser true ----------------
(perfil / "ligado.toml").write_text(texto.replace("enabled = false", "enabled = true", 1), encoding="utf-8")
from openjarvis import Jarvis  # noqa: E402

jl = Jarvis(config_path=str(perfil / "ligado.toml"), engine_key="ollama")
confere("analytics_ligado vê enabled = true (a janela avisa)", m.analytics_ligado(jl) is True)

# --- 7. a janela já não toca nos internos fora do adaptador -----------------
fontes = {p.name: p.read_text(encoding="utf-8") for p in list(gui_dir.glob("*.py")) + list(gui_dir.glob("*.pyw"))
          if p.name != "motor_openjarvis.py"}
fora = [n for n, t in fontes.items() if re.search(r"\._ensure_engine\b|\._engine\b", t)]
confere("só o adaptador usa _ensure_engine e _engine", fora == [], fora)

print(f"{sum(ok)}/{len(ok)} certas")
sys.exit(0 if all(ok) else 1)
