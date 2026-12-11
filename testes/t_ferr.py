"""Testa a biblioteca de ferramentas (contas com valores conferidos à mão) e o painel na janela real."""
import hashlib, json, os, sys, tempfile, time
from pathlib import Path

gui_dir, destino = Path(sys.argv[1]), Path(sys.argv[2])
casa = Path(tempfile.mkdtemp(prefix="jarvis_t_"))
proj = Path(tempfile.mkdtemp(prefix="jarvis_proj_"))
(casa / "projetos.json").write_text(json.dumps({"projetos": [], "raizes": [str(proj)], "ativo": ""}), encoding="utf-8")
os.environ["OPENJARVIS_HOME"] = str(casa)
os.environ["LALA_EXTRAS"] = "solar"  # as contas de elétrica e solar são opcionais; a parte "LaLa público" desliga

fonte = (Path(__file__).parent / "capturar_gui.py").read_text(encoding="utf-8")
exec(compile(fonte.split("\nj = gui.Janela()")[0], "capturar_gui_base", "exec"))   # carregar(), capturar(), gui

ok = []
def confere(nome, cond, extra=""):
    ok.append(bool(cond)); print(("OK   " if cond else "FALHA"), nome, ("  [" + str(extra)[:300] + "]") if not cond else "", flush=True)

def girar(seg):
    fim = time.time() + seg
    while time.time() < fim:
        j.raiz.update(); time.sleep(0.02)

c = gui.comando_local
F = gui._modulo("ferramentas")

# calculadora
confere("calc soma com milhar e decimal", "= **15.006**" in c("/calc 1.250,50 * 12"), c("/calc 1.250,50 * 12"))
confere("calc porcentagem de", "= **57**" in c("/calc 15% de 380"), c("/calc 15% de 380"))
confere("calc potencia e parenteses", "= **49**" in c("/calc (3+4)^2"))
confere("calc raiz", abs(F.calcular("raiz(2) * 220") - 311.126983722) < 1e-6)
confere("calc seno em graus", abs(F.calcular("sen(30)") - 0.5) < 1e-12)
confere("calc argumentos com ponto e virgula", F.calcular("max(3; 7,5)") == 7.5)
confere("calc divisao por zero", "zero" in c("/calc 1/0"))
confere("calc recusa codigo", "Não consegui" in c("/calc __import__('os').system('dir')") and "Não consegui" in c("/calc open('x')"))
confere("calc recusa potencia gigante", "Não consegui" in c("/calc 9^9^9"))
confere("calc sem argumento mostra ajuda", "Calculadora" in c("/calc"))
# conversor
confere("converter kWh em MJ", "**43,2 MJ**" in c("/converter 12 kWh em MJ"), c("/converter 12 kWh em MJ"))
confere("converter pol em mm", "**88,9 mm**" in c("/converter 3,5 pol em mm"), c("/converter 3,5 pol em mm"))
confere("converter C em F", "**86 °F**" in c("/converter 30 C em F"), c("/converter 30 C em F"))
confere("converter cv em kW", "7,35498" in c("/converter 10 cv em kW"), c("/converter 10 cv em kW"))
confere("converter tipos diferentes recusa", "Não sei converter" in c("/converter 5 kg em m"))
# datas
confere("dias intervalo", "**42 dias**" in c("/dias 01/02/2027 a 15/03/2027"), c("/dias 01/02/2027 a 15/03/2027"))
confere("dias soma", "**10/02/2027**" in c("/dias 01/01/2027 + 40") and "quarta-feira" in c("/dias 01/01/2027 + 40"), c("/dias 01/01/2027 + 40"))
confere("dia da semana", "sábado" in c("/dias 25/12/2027"), c("/dias 25/12/2027"))
confere("data invalida", "Não entendi" in c("/dias 31/02/2027"))
# eletrica
r = c("/ohm v=220 i=10")
confere("ohm V e I", "**22 Ω**" in r and "**2.200 W**" in r, r)
r = c("/ohm p=1500 v=127")
confere("ohm P e V", "11,811 A" in r and "10,753 Ω" in r, r)
r = c("/queda v=220 i=32 l=25 s=6 t=20")
confere("queda mono cobre 20C: 2*0,0172*25*32/6 = 4,59 V = 2,08 %", "**4,59 V = 2,08 %**" in r, r)
r = c("/queda v=380 i=50 l=40 s=10 tri t=20")
confere("queda tri: 1,732*0,0172*40*50/10 = 5,96 V = 1,57 %", "**5,96 V = 1,57 %**" in r, r)
r = c("/queda v=220 i=32 l=25 s=6")
confere("queda a 70C usa rho maior (0,02058)", "0,02058" in r and "**5,49 V = 2,49 %**" in r, r)
r = c("/fv consumo=650 hsp=5,2 modulo=550")
confere("fv: 650/30/(5,2*0,78)=5,34 kWp -> 10 modulos, 5,5 kWp, 669 kWh", "5,34 kWp" in r and "550 Wp: **10**" in r and "**5,5 kWp**" in r and "669 kWh" in r, r)
r = c("/strings voc=49,5 vmp=41,2 coef=-0,26 vmax=1100 mpptmin=200 isc=13,9 imax=30 modulos=24")
confere("strings: Voc frio 52,72 V -> max 20; Vmp quente 36,38 -> min 6", "52,72 V" in r and "36,38 V" in r and "Máximo em série: **20**" in r and "Mínimo em série: **6**" in r, r)
confere("strings: corrente 2 em paralelo e divisao de 24", "até **2** string" in r and "2 × 12" in r and "3 × 8" in r and "4 × 6" in r, r)
confere("strings nao fecha", "Não fecha" in c("/strings voc=49,5 vmp=41,2 coef=-0,26 vmax=150 mpptmin=200"))
# texto e arquivos
confere("contar", "**10 caracteres** (9 sem espaços), **2 palavras**" in c("/contar olá, mundo"), c("/contar olá, mundo"))
confere("json valido e invalido", "JSON válido" in c('/json {"a":1}') and "inválido" in c("/json {a:1}"))
confere("base64 ida e volta", "b2zDoQ==" in c("/base64 olá") and "olá" in c("/base64 decodificar b2zDoQ=="))
confere("uuid", c("/uuid 3").count("-") == 12)
confere("hash de texto", hashlib.sha256(b"abc").hexdigest() in c("/hash texto: abc"))
arq = proj / "app" / "a.bin"; arq.parent.mkdir(); arq.write_bytes(b"x" * 2048)
confere("hash de arquivo permitido", hashlib.sha256(b"x" * 2048).hexdigest() in c(f"/hash {arq}"))
confere("hash fora das raizes recusado", "Só leio" in c(f"/hash {Path.home() / 'NTUSER.DAT'}") or "Não achei" in c(f"/hash {Path.home() / 'NTUSER.DAT'}"))
confere("hash do perfil recusado", "Só leio" in c(f"/hash {casa / 'projetos.json'}"))
confere("hash pelo celular recusado", "só pela janela" in gui.comando_local(f"/hash {arq}", "celular"))
confere("pasta resume", "1 arquivos" in c(f"/pasta {proj / 'app'}") and ".bin" in c(f"/pasta {proj / 'app'}"), c(f"/pasta {proj / 'app'}"))
confere("pasta fora recusada", "Só leio" in c(f"/pasta {Path.home()}"))
# catálogo e não-colisão
lista = c("/ferramentas")
confere("/ferramentas lista tudo", all(x in lista for x in ("/calc", "/strings", "/hash", "/skills", "Elétrica e solar")))
confere("sinonimos", "= **4**" in c("/calcular 2+2"))
confere("conversa e outros comandos nao sao capturados", F.comando("quanto é 2+2?") is None and F.comando("/lembrete x") is None and F.comando("/zip") is None)
confere("comandos antigos seguem funcionando", "Skills instaladas" in c("/skills") and c("/projetos") is not None)
confere("ajuda e capacidades citam ferramentas", "/ferramentas" in gui.AJUDA and "/calc" in gui.CAPACIDADES)

# LaLa público: sem "solar" no extras.txt (nem no LALA_EXTRAS), as contas de elétrica e solar não existem
os.environ["LALA_EXTRAS"] = ""
import perfil, ouvir  # noqa: E401,E402
confere("publico: solar desligada", not perfil.ativa("solar") and "solar" in perfil.desligadas())
confere("publico: sem a aba Elétrica e solar", "Elétrica e solar" not in F.categorias(), F.categorias())
for pedido in ("/fv consumo=650 hsp=5,2 modulo=550", "/solar", "/strings", "/string", "/queda", "/ohm v=220 i=10",
               "/pv", "/vdrop"):
    r = c(pedido)
    confere(f"publico: {pedido.split()[0]} recusado", r == gui.trad(gui.MSG_FORA_DA_INSTALACAO), r)
confere("publico: a biblioteca nao responde a /fv", F.comando("/fv consumo=650 hsp=5,2 modulo=550") is None)
lista = c("/ferramentas")
confere("publico: /ferramentas sem as contas solares", "/fv" not in lista and "Elétrica e solar" not in lista
        and "/calc" in lista and "/hash" in lista, lista)
ajuda = c("/ajuda")
confere("publico: ajuda sem /fv e com as outras ferramentas", "/fv" not in ajuda and "/calc 15% de 380" in ajuda
        and "`/json`" in ajuda, ajuda)
capac = perfil.filtrar(gui.trad(gui.CAPACIDADES))
confere("publico: instrucao do modelo sem /fv e com /calc", "/fv" not in capac and "/ohm" not in capac
        and "`/calc`" in capac, capac)
confere("publico: vocabulario da voz sem solar", "solar" not in ouvir.vocabulario().lower(), ouvir.vocabulario())
os.environ["LALA_EXTRAS"] = "solar"
confere("com solar: aba, ajuda e vocabulario voltam", "Elétrica e solar" in F.categorias() and "/fv" in c("/ajuda")
        and "fotovoltaica" in ouvir.vocabulario())
os.environ["LALA_EXTRAS"] = "solar, desconhecida"
confere("extras: nome desconhecido ignorado", perfil.extras() == frozenset({"solar"}))
os.environ["LALA_EXTRAS"] = "solar"

# janela
j = gui.Janela()
girar(3)
capturar(j.raiz, "ferr_0_principal.png")
j._abrir_ferramentas(); girar(0.6)
painel = j._painel_ferramentas
confere("painel abre com as categorias", list(painel.bt_cat) == F.categorias() and painel.categoria == "Cálculo")
confere("cartoes da categoria", len(painel.corpo.winfo_children()) == 3)
capturar(painel.t, "ferr_1_calculo.png")
painel._abrir("Elétrica e solar"); girar(0.4)
confere("troca de categoria", len(painel.corpo.winfo_children()) == 4)
capturar(painel.t, "ferr_2_eletrica.png")
painel._abrir("Recursos do LaLa"); girar(0.4)
capturar(painel.t, "ferr_3_recursos.png")
j._abrir_ferramentas(); girar(0.2)
confere("abrir de novo nao duplica", sum(isinstance(w, gui.tk.Toplevel) for w in j.raiz.winfo_children()) == 1)
painel._usar("/fv consumo=650 hsp=5,2 modulo=550"); girar(0.4)
confere("Usar fecha o painel e poe o comando na caixa", not painel.t.winfo_exists() and j.entrada.get("1.0", "end-1c") == "/fv consumo=650 hsp=5,2 modulo=550")
confere("nada foi enviado ainda", len(j.conversa) == 0)
j._enviar(); girar(1.0)
confere("enviar mostra o resultado como nota local", len(j.conversa) == 2 and "5,5 kWp" in j.conversa[1][1] and 1 in j.locais, j.conversa)
capturar(j.raiz, "ferr_4_resultado.png")
j._sair()
print(f"\n{sum(ok)}/{len(ok)} passaram")
