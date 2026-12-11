"""No perfil DartRAD, as funções que não são do IDE ficam desligadas e fora da interface?

Uso: python t_perfil_dartrad.py <gui> <pasta para capturas>
Corre com o Python do .venv. Perfil de teste temporário; o modelo é falso (não chama o Ollama para gerar).
Prova também que, no perfil DartRAD, os módulos dessas funções nunca chegam a ser carregados.
"""
import asyncio, gc, os, queue, sys, tempfile, time
from pathlib import Path

gui_dir, destino = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
casa = Path(tempfile.mkdtemp(prefix="lala_t_perfil_"))
os.environ["OPENJARVIS_HOME"] = str(casa)
os.environ["LALA_PERFIL"] = "dartrad"
sys.path.insert(0, str(gui_dir))
ok = []
FORA = ("email_leitura", "controle_pc", "navegador", "modo_assistido", "pesquisa_web", "impressao3d",
        "blender_peca", "planilhas", "lembretes")
MARCAS = ("/emails", "/email", "`/pc`", "/nav", "/peca", "/lembrete", "/tarefa", "/feito", "/fazer", "planilha",
          "pesquisa na web", "blender", "/browse", "/part", "/reminder", "/task", "/done", "`/do ", "spreadsheet",
          "web search", "e-mail (só leitura)", "email (read-only)")


def confere(nome, cond, extra=""):
    ok.append(bool(cond))
    print(("OK   " if cond else "FALHA"), nome, ("  [" + str(extra)[:300] + "]") if not cond else "", flush=True)


def sobra(texto):
    return [m for m in MARCAS if m.lower() in texto.lower()]


fonte = (Path(__file__).parent / "capturar_gui.py").read_text(encoding="utf-8")
exec(compile(fonte.split("\nj = gui.Janela()")[0], "capturar_gui_base", "exec"))  # carregar(), capturar(), gui
import idioma  # noqa: E402
import perfil  # noqa: E402

confere("perfil lido da variável: dartrad", perfil.nome() == "dartrad")

# --- 1. textos: ajuda e instrução do modelo, nos dois idiomas -----------------
for cod in ("pt", "en"):
    idioma.definir(cod)
    ajuda = gui.comando_local("/ajuda")
    confere(f"[{cod}] /ajuda sem as funções desligadas", not sobra(ajuda), sobra(ajuda))
    confere(f"[{cod}] /ajuda mantém conversa, ferramentas e código", all(
        k in ajuda for k in (("/compact", "/tools", "/code") if cod == "en" else ("/compactar", "/ferramentas", "/codar"))),
        ajuda[:200])
    instr = gui.montar_instrucao("m", "olá")
    confere(f"[{cod}] instrução do modelo sem as funções desligadas", not sobra(instr), sobra(instr))
    confere(f"[{cod}] instrução sem a agenda de lembretes",
            "Lembretes e tarefas pendentes" not in instr and "pending reminders" not in instr.lower())
    ferr = gui.comando_local("/ferramentas")
    painel = "\n".join(f"{t['comando']} {t['nome']} {t['descricao']} {t['exemplo']}"
                       for cat in gui._modulo("ferramentas").categorias()
                       for t in gui._modulo("ferramentas").da_categoria(cat))
    confere(f"[{cod}] /ferramentas e painel Ferramentas sem as funções desligadas",
            not sobra(ferr) and not sobra(painel) and "/calc" in painel, sobra(ferr) + sobra(painel))
    # --- 2. comandos das funções desligadas (nos dois idiomas) --------------------
    for pedido in ("/emails", "/email 2", "/pc", "/fazer bloco de notas: oi", "/liberar Bloco", "/liberados",
                   "/bloquear Bloco", "/nav abrir x.com", "/browse open x.com", "/peca cubo de 20 mm", "/part cube",
                   "/lembrete amanhã às 9h ligar", "/reminder tomorrow", "/tarefa pão", "/tarefas", "/lembretes",
                   "/feito 1", "/apagar 1", "/done 1"):
        r = gui.comando_local(pedido) or ""
        esperado = "LaLa for DartRAD" if cod == "en" else "LaLa para o DartRAD"
        confere(f"[{cod}] comando {pedido.split()[0]}: avisa que não faz parte do perfil", esperado in r, r[:120])
idioma.definir("pt")
confere("comando /calc continua", "4" in (gui.comando_local("/calc 2+2") or ""))
confere("controle do PC: desligado", gui.controle_pc_ativo() is False)
confere("lembretes vencidos e com data: vazios", gui.avisos_vencidos("pc") == [] and gui.lembretes_com_data() == [])


# --- 3. conversa (Motor) com um modelo falso --------------------------------
class Config:
    class intelligence:
        temperature = 0.5


class JarvisFalso:
    config = Config()


async def falso(jarvis, msgs, **kw):
    for p in ("Nome do arquivo: compras\n\n| Item | Preço |\n|---|---|\n| Arroz | 3 |\n\nPronto.",):
        yield p


def sem_rede(*a, **k):
    raise AssertionError("o teste não pode pesquisar na web")


gui.motor_openjarvis.stream = falso
gui._pesquisa_web = sem_rede  # nada sai do PC, mesmo que o perfil falhe
fila = queue.Queue()
m = gui.Motor(fila)
m.jarvis, m.modelos, m.omissao = JarvisFalso(), ["m"], "m"
for pedido in ("faz uma planilha de compras", "/nav ler", "ler meus e-mails", "/peca cubo de 20 mm",
               "/fazer bloco de notas: escreve oi", "qual a capital da França?"):
    asyncio.run(m.perguntar([("user", pedido)], "m", "instr", "rapido", web=True))
textos = []
while not fila.empty():
    textos.append(fila.get())
infos = [x[1] for x in textos if x[0] == "info"]
confere("conversa: 6 respostas, nenhuma com pesquisa na web", len(infos) == 6 and not any(i.get("web") for i in infos),
        infos)
confere("conversa: nenhuma planilha gravada", not (casa / "planilhas").exists() or not any((casa / "planilhas").iterdir()))
confere("conversa: sem erros", not [x for x in textos if x[0] in ("erro", "falha_inicio")], textos[:3])

# --- 4. janela: chips e Configurações -------------------------------------
def girar(seg):
    fim = time.time() + seg
    while time.time() < fim:
        j.raiz.update(); time.sleep(0.02)


j = gui.Janela()
girar(3)
confere("janela: sem os chips Web e Controlar o PC",
        not j.comp.find_withtag("chip_web") and not j.comp.find_withtag("chip_pc") and j.comp.find_withtag("chip_pensa"))
j._abrir_config()
girar(0.5)
c = next(o for o in gc.get_objects() if isinstance(o, gui.Configuracoes))
rotulos = []
for aba in c.ABAS:
    c._abrir(aba)
    girar(0.3)
    pilha = [c.t]
    while pilha:
        w = pilha.pop()
        pilha.extend(w.winfo_children())
        try:
            rotulos.append(str(w.cget("text")))
        except Exception:  # noqa: BLE001
            pass
texto_cfg = "\n".join(rotulos)
confere("configurações: sem Controlar o PC, Brave e pesquisa na web", not any(
    k in texto_cfg for k in ("Controlar o PC", "Brave", "pesquisa na web")), [r for r in rotulos if "PC" in r or "web" in r])
c.t.destroy()
j.raiz.destroy()

# --- 5. os módulos das funções desligadas nunca foram carregados ------------
carregados = [n for n in FORA if n in sys.modules]
confere("nenhum módulo das funções desligadas foi carregado", not carregados, carregados)

# --- 6. no perfil completo nada muda ---------------------------------------
os.environ["LALA_PERFIL"] = "completo"
os.environ["LALA_EXTRAS"] = "solar"  # com a função opcional pedida, nada sai da ajuda nem da instrução
ajuda = gui.comando_local("/ajuda")
confere("perfil completo: /ajuda igual à original", ajuda == idioma.trad(gui.AJUDA))
confere("perfil completo: instrução com as capacidades todas", idioma.trad(gui.CAPACIDADES) in gui.montar_instrucao("m", ""))

print(f"{sum(ok)}/{len(ok)} certas")
sys.exit(0 if all(ok) else 1)
