"""Abre a janela real num perfil de teste, percorre as abas de Configurações, salva e confere os arquivos."""
import json, os, shutil, sys, tempfile, time
from pathlib import Path

gui_dir, destino = Path(sys.argv[1]), Path(sys.argv[2])
real = Path.home() / ".openjarvis"
casa = Path(tempfile.mkdtemp(prefix="jarvis_cfg_"))
for nome in ("build.json", "projetos.json", "config.toml", "USER.md", "MEMORY.md"):
    if (real / nome).is_file():
        shutil.copy(real / nome, casa / nome)
os.environ["OPENJARVIS_HOME"] = str(casa)

fonte = (Path(__file__).parent / "capturar_gui.py").read_text(encoding="utf-8")
exec(compile(fonte.split("\nj = gui.Janela()")[0], "capturar_gui_base", "exec"))   # carregar(), capturar(), gui

ok = []
def confere(nome, cond):
    ok.append(bool(cond)); print(("OK   " if cond else "FALHA"), nome, flush=True)

def girar(seg):
    fim = time.time() + seg
    while time.time() < fim:
        j.raiz.update(); time.sleep(0.02)

j = gui.Janela()
girar(4)
confere("modelos do Ollama carregados", len(j.modelos) > 0)
confere("abre no tema escuro e modo auto (padrões)", j.escuro and j.modo == "auto")
capturar(j.raiz, "cfg_0_principal.png")

j._abrir_config()
girar(0.5)
c = next(o for o in __import__("gc").get_objects() if isinstance(o, gui.Configuracoes))
for i, aba in enumerate(c.ABAS, 1):
    c._abrir(aba); girar(0.5)
    capturar(c.t, f"cfg_{i}_{gui._sem_acentos(aba)}.png")

# valor inválido não salva
c.v_build[("conversa", "ctx")].set("abc")
c._salvar(); girar(0.3)
confere("valor inválido: fica aberta, na aba Modelos, com aviso", c.t.winfo_exists() and c.aba == "Modelos" and "Contexto" in c.aviso.cget("text"))
confere("valor inválido: gui.json não foi criado", not (casa / "gui.json").exists())

antes = json.loads((casa / "build.json").read_text(encoding="utf-8"))
c.v_build[("conversa", "ctx")].set("4096")
c.v_build[("conversa", "temperatura")].set("0,7")
c.build["maestro"]["gpu"] = True
c.prefs.update(tema="claro", zoom=115, modo="rapido", raciocinio=True)
c.v_limite.set("12000")
c.rascunho["projeto"] = "Fotovoltaica"
c._salvar(); girar(0.8)
confere("salvar fecha a janela", not c.t.winfo_exists())
prefs = json.loads((casa / "gui.json").read_text(encoding="utf-8"))
confere("gui.json gravado", prefs == {"tema": "claro", "modo": "rapido", "raciocinio": True, "zoom": 115, "limite_historico": 12000, "painel_historico": False})
depois = json.loads((casa / "build.json").read_text(encoding="utf-8"))
confere("build.json: ctx e temperatura da conversa", depois["conversa"]["ctx"] == 4096 and depois["conversa"]["temperatura"] == 0.7)
confere("build.json: maestro voltou para a GPU (sem a chave)", "gpu" not in depois["maestro"])
confere("build.json: papéis extras preservados", set(antes) == set(depois) and depois.get("editor") == antes.get("editor"))
confere("build.json: outros papéis intactos", depois["revisor"] == antes["revisor"])
confere("projeto ativo trocado", json.loads((casa / "projetos.json").read_text(encoding="utf-8"))["ativo"] == "Fotovoltaica")
confere("aplicado na janela: tema claro, raciocínio, limite", (not j.escuro) and j.ver_raciocinio and gui.LIMITE_HISTORICO == 12000)
confere("fonte ampliada", j.f["base"].cget("size") == round(11 * 1.15))
confere("carregar_build lê o novo contexto", gui.carregar_build()["conversa"]["ctx"] == 4096)
capturar(j.raiz, "cfg_7_depois_claro.png")
real_build = json.loads((real / "build.json").read_text(encoding="utf-8"))
confere("perfil de verdade não foi tocado", real_build == antes and not (real / "gui.json").exists())
j._sair()

# reabrir: as preferências valem na abertura
j = gui.Janela(); girar(1)
confere("reabrir: tema claro, modo rápido, raciocínio, zoom", (not j.escuro) and j.modo == "rapido" and j.ver_raciocinio and j.f["base"].cget("size") == 13)
j.ocupado = True; j._abrir_config(); girar(0.3)
confere("ocupado: não abre", not any(isinstance(w, gui.tk.Toplevel) for w in j.raiz.winfo_children()))
j.ocupado = False
j._sair()
print(f"\n{sum(ok)}/{len(ok)} passaram")
