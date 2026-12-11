"""Idioma na janela real (perfil temporário): escolha no primeiro uso, troca em Configurações, /idioma e comandos em inglês.

Uso:  python testes\\t_idioma_janela.py <pasta gui>
Precisa do Ollama respondendo (como os outros testes da janela).
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

gui_dir = Path(sys.argv[1]).resolve()
casa = Path(tempfile.mkdtemp(prefix="jarvis_idioma_"))
os.environ["OPENJARVIS_HOME"] = str(casa)
(casa / "config.toml").write_text('[analytics]\nenabled = false\n\n[intelligence]\ndefault_model = "qwen3.5:9b-q4_K_M"\n',
                                  encoding="utf-8")
real = Path.home() / ".openjarvis"
antes_real = sorted(p.name for p in real.iterdir()) if real.exists() else []

import importlib.machinery  # noqa: E402
import importlib.util  # noqa: E402

loader = importlib.machinery.SourceFileLoader("jarvis_gui", str(gui_dir / "jarvis_gui.pyw"))
spec = importlib.util.spec_from_loader("jarvis_gui", loader)
gui = importlib.util.module_from_spec(spec)
loader.exec_module(gui)
idioma = gui.idioma

ok = []


def confere(nome, cond, extra=""):
    ok.append(bool(cond))
    print(("OK   " if cond else "FALHA"), nome, (f"-> {extra}" if extra and not cond else ""), flush=True)


def girar(j, seg):
    fim = time.time() + seg
    while time.time() < fim:
        j.raiz.update()
        time.sleep(0.02)


def textos(j):
    return [j.cv.itemcget(i, "text") for i in j.cv.find_all() if j.cv.type(i) == "text"]


def prefs():
    arq = casa / "gui.json"
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}


OLA_PT = "Em que posso ajudar?"

# 1. primeiro uso: a tela inicial pede o idioma
j = gui.Janela(perguntar_idioma=True)
girar(j, 8)
confere("Ollama respondeu", j.pronto, repr(j.falha))
confere("primeiro uso pede o idioma", j.escolher_idioma and "Escolha o idioma" in textos(j)
        and "Choose your language" in textos(j))
confere("nada gravado antes da escolha", "idioma" not in prefs())
confere("primeiro uso oferece os três idiomas", all(n in textos(j) for n in
        ("Português (Brasil)", "Português (Portugal)", "English")), textos(j))
j.entrada.insert("1.0", "oi")
j._enviar()
confere("enviar fica bloqueado durante a escolha", j.conversa == [])
j.entrada.delete("1.0", "end")

# 2. escolher inglês
j._escolher_idioma_inicial("en")
girar(j, 0.8)
ola_en = idioma.trad(OLA_PT)
confere("inglês gravado no gui.json", prefs().get("idioma") == "en" and idioma.atual() == "en")
confere("tela inicial em inglês", not j.escolher_idioma and ola_en != OLA_PT and ola_en in textos(j), ola_en)

# 3. comando em inglês: a tela mostra o que foi digitado, a lógica usa o comando em português
j.entrada.insert("1.0", "/remember I prefer short answers")
j._enviar()
girar(j, 0.4)
memoria = (casa / "MEMORY.md").read_text(encoding="utf-8") if (casa / "MEMORY.md").exists() else ""
confere("/remember grava na memória", "I prefer short answers" in memoria)
confere("a conversa mostra /remember (não /lembra)", j.conversa[-2] == ("user", "/remember I prefer short answers"),
        repr(j.conversa[-2:]))
confere("a nota vem em inglês", not j.conversa[-1][1].startswith("Guardado na memória"), j.conversa[-1][1][:60])

# 4. trocar para português nas Configurações
c = gui.Configuracoes(j, "Geral")
girar(j, 0.5)
c._definir("idioma", "pt")
c._salvar()
girar(j, 0.8)
confere("Configurações troca para português", prefs().get("idioma") == "pt" and idioma.atual() == "pt")
j._nova()
girar(j, 0.5)
confere("tela inicial em português de novo", OLA_PT in textos(j))

# 5. /language en (alias de /idioma) troca na hora
j.entrada.insert("1.0", "/language en")
j._enviar()
girar(j, 0.8)
confere("/language en troca e grava", idioma.atual() == "en" and prefs().get("idioma") == "en")
confere("a conversa mostra /language en", ("user", "/language en") in j.conversa, repr(j.conversa[-2:]))

# 5b. /idioma pt-PT: português de Portugal, gravado e com a tela inicial traduzida
j.entrada.insert("1.0", "/idioma pt-PT")
j._enviar()
girar(j, 0.8)
confere("/idioma pt-PT troca e grava", idioma.atual() == "pt-PT" and prefs().get("idioma") == "pt-PT")
j._nova()
girar(j, 0.5)
ola_ptpt = idioma.trad(OLA_PT)
confere("tela inicial em pt-PT", ola_ptpt in textos(j), ola_ptpt)
c = gui.Configuracoes(j, "Geral")
girar(j, 0.5)
confere("Configurações abrem em pt-PT", c.t.winfo_exists())
c.t.destroy()
girar(j, 0.2)
j._sair()

# 6. sem perguntar_idioma (como nos testes) a janela não pede o idioma, mesmo sem escolha salva
(casa / "gui.json").unlink()
idioma.definir("pt")
j = gui.Janela()
girar(j, 3)
confere("Janela() sem perguntar não pede o idioma", not j.escolher_idioma and idioma.atual() == "pt")
j._sair()

# 7. primeiro uso resolvido pelas Configurações (sem clicar nos cartões): a tela de escolha some
(casa / "gui.json").unlink(missing_ok=True)
idioma.definir("pt")
j = gui.Janela(perguntar_idioma=True)
girar(j, 3)
c = gui.Configuracoes(j, "Geral")
girar(j, 0.5)
c._definir("idioma", "en")
c._salvar()
girar(j, 0.8)
confere("Configurações no primeiro uso fecha a escolha", not j.escolher_idioma and prefs().get("idioma") == "en"
        and idioma.trad(OLA_PT) in textos(j))
j._sair()

confere("perfil de verdade não foi tocado",
        (sorted(p.name for p in real.iterdir()) if real.exists() else []) == antes_real)
print(f"\n{sum(ok)}/{len(ok)} passaram | perfil de teste: {casa}")
sys.exit(0 if all(ok) else 1)
