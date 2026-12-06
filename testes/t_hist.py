"""Histórico e categorias: módulo + janela real, num perfil de teste."""
import json, os, shutil, sys, tempfile, time
from datetime import date, timedelta
from pathlib import Path

gui_dir, destino = Path(sys.argv[1]), Path(sys.argv[2])
real = Path.home() / ".openjarvis"
casa = Path(tempfile.mkdtemp(prefix="jarvis_hist_"))
for nome in ("build.json", "projetos.json", "config.toml"):
    if (real / nome).is_file():
        shutil.copy(real / nome, casa / nome)
os.environ["OPENJARVIS_HOME"] = str(casa)
antes_real = sorted(p.name for p in real.iterdir())

fonte = (Path(__file__).parent / "capturar_gui.py").read_text(encoding="utf-8")
exec(compile(fonte.split("\nj = gui.Janela()")[0], "capturar_gui_base", "exec"))
sys.path.insert(0, str(gui_dir))
import historico as h

ok = []
def confere(nome, cond):
    ok.append(bool(cond)); print(("OK   " if cond else "FALHA"), nome, flush=True)

def girar(seg):
    fim = time.time() + seg
    while time.time() < fim:
        j.raiz.update(); time.sleep(0.02)

# ---- módulo ----
confere("título: corta em palavra e tira Markdown", h.titulo_automatico("**como** dimensionar o número de módulos por string num inversor de 100 kW com MPPT duplo?") == "Como dimensionar o número de módulos por string num…")
confere("título vazio", h.titulo_automatico("```x```") == "Conversa sem título")
hoje = date(2026, 12, 3)
ts = lambda d: time.mktime((hoje - timedelta(days=d)).timetuple()) + 3600
confere("grupos de data", [h.grupo(ts(d), hoje) for d in (0, 1, 4, 20, 90)] == ["Hoje", "Ontem", "Esta semana", "Este mês", "Mais antigas"])
try:
    h._arquivo("..\\..\\fora"); confere("id inválido recusado", False)
except ValueError:
    confere("id inválido recusado", True)

# ---- janela ----
j = gui.Janela()
girar(1.5)
def conversa(pares):
    for papel, texto in pares:
        j.conversa.append((papel, texto)); j._criar_item(papel, texto)
    j._pedir_layout(); girar(0.2)

j._nota_local("/ajuda", "lista de comandos"); j._salvar_conversa()
confere("conversa só de comandos não é guardada", h.listar() == [])
j._nova(); girar(0.2)

conversa([("user", "Como dimensionar strings para um inversor de 100 kW?"), ("assistant", "Use a tensão de circuito aberto corrigida pela temperatura mínima.")])
j._salvar_conversa()
lista = h.listar()
confere("1ª conversa guardada com título automático", len(lista) == 1 and lista[0]["titulo"].startswith("Como dimensionar strings") and lista[0]["mensagens"] == 2)
id1 = j.conv["id"]
arq1 = (casa / "historico" / f"{id1}.json").read_bytes()
j._salvar_conversa()
confere("sem mudança: não regrava", (casa / "historico" / f"{id1}.json").read_bytes() == arq1)

j._nova(); girar(0.2)
confere("Nova: tela limpa e conversa sem id", j.conversa == [] and j.conv["id"] == "" and len(j.itens) == 0)
conversa([("user", "Qual a seção do cabo solar para 30 A?"), ("assistant", "6 mm² atende, confira a queda de tensão.")])
r = j._cmd_categoria("fotovoltaica")
confere("/categoria cria e liga ao projeto de mesmo nome", "criada agora" in r and h.achar_categoria("Fotovoltaica")["projeto"] == "Fotovoltaica")
confere("projeto ativo trocado pela categoria", json.loads((casa / "projetos.json").read_text(encoding="utf-8"))["ativo"] == "Fotovoltaica")
j._cmd_renomear("Cabo solar 30 A"); j._salvar_conversa()
id2 = j.conv["id"]
reg2 = h.carregar(id2)
confere("2ª conversa: título e categoria gravados", reg2["titulo"] == "Cabo solar 30 A" and reg2["categoria"] == "fotovoltaica")

j._alternar_historico(); girar(0.6)
confere("painel aberto e preferência gravada", j.ver_historico and json.loads((casa / "gui.json").read_text(encoding="utf-8"))["painel_historico"] is True)
confere("painel lista as 2 conversas", "2 conversa(s)" in j.hist_rodape.cget("text"))
capturar(j.raiz, "hist_1_painel.png")

j._abrir_conversa(id1); girar(0.6)
confere("abrir a 1ª: mensagens e itens voltam", j.conv["id"] == id1 and len(j.conversa) == 2 and len(j.itens) == 2 and j.conversa[0][0] == "user")
confere("abrir não regrava nem muda a data", (casa / "historico" / f"{id1}.json").read_bytes() == arq1)
conversa([("user", "E para 1500 V?"), ("assistant", "Mesma conta, com o limite de 1500 V.")]); j._salvar_conversa()
confere("continuar a conversa: 4 mensagens gravadas", len(h.carregar(id1)["mensagens"]) == 4)

j.hist_busca = "cabo"; j._hist_atualizar(); girar(0.2)
confere("busca por texto acha só a 2ª", "1 conversa(s)" in j.hist_rodape.cget("text") and [r["id"] for r in h.listar(None, "cabo")] == [id2])
j.hist_busca = ""
j._filtrar_categoria("fotovoltaica"); girar(0.2)
confere("filtro por categoria", "1 conversa(s)" in j.hist_rodape.cget("text"))
j._nova(); girar(0.2)
confere("Nova com filtro: nasce na categoria filtrada", j.conv["categoria"] == "fotovoltaica")
j._filtrar_categoria(None)

j._hist_acao(id2, "fixar", True); j._hist_acao(id2, "renomear", "Cabos CC")
confere("fixar e renomear outra conversa", h.listar()[0]["id"] == id2 and h.listar()[0]["titulo"] == "Cabos CC" and h.listar()[0]["fixada"])
j._abrir_conversa(id1); girar(0.3)
j._hist_acao(id1, "categoria", "fotovoltaica")
confere("categoria na conversa aberta", h.carregar(id1)["categoria"] == "fotovoltaica" and j.conv["categoria"] == "fotovoltaica")
capturar(j.raiz, "hist_2_aberta.png")
confere("remover categoria solta as conversas", h.remover_categoria("Fotovoltaica") == 2 and h.categorias() == [] and h.carregar(id2)["categoria"] == "")
j.conv["categoria"] = ""; j._conv_marca = j._marca_conversa()

j._hist_acao(id1, "apagar"); girar(0.3)
confere("apagar a aberta: arquivo some e a tela limpa, sem regravar", not (casa / "historico" / f"{id1}.json").exists() and j.conversa == [] and len(h.listar()) == 1)
j.ocupado = True; j._abrir_conversa(id2); j.ocupado = False
confere("ocupado: não troca de conversa", j.conv["id"] == "")
j._sair()

j = gui.Janela(); girar(1)
confere("reabrir: painel volta aberto com 1 conversa", j.ver_historico and "1 conversa(s)" in j.hist_rodape.cget("text"))
j._alternar_historico(); girar(0.3)
confere("fechar o painel", not j.ver_historico)
j._sair()
confere("perfil de verdade não ganhou arquivos", sorted(p.name for p in real.iterdir()) == antes_real)
print(f"\n{sum(ok)}/{len(ok)} passaram")
