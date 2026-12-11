"""Testes de skills e arquivos com perfil temporário. Uso: python t_skills.py <pasta gui> [modelo]"""
import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

gui_dir = Path(sys.argv[1])
perfil = Path(tempfile.mkdtemp(prefix="jarvis_t_"))
os.environ["OPENJARVIS_HOME"] = str(perfil)
os.environ["LALA_EXTRAS"] = ""  # LaLa público: a skill de dimensionamento fotovoltaico só vem com "solar"
sys.path.insert(0, str(gui_dir))
raiz_proj = Path(tempfile.mkdtemp(prefix="jarvis_proj_"))
(perfil / "projetos.json").write_text(json.dumps({"projetos": [], "raizes": [str(raiz_proj)], "ativo": ""}), encoding="utf-8")

ok = falhas = 0


def confere(nome, cond, extra=""):
    global ok, falhas
    if cond:
        ok += 1
    else:
        falhas += 1
    print(("OK   " if cond else "FALHA") + " " + nome + (f"  [{extra}]" if extra and not cond else ""))


import skills
import arquivos

# ---- skills
r = skills.comando("/skills")
confere("lista as 4 de fabrica do LaLa publico", all(n in r for n in ("criar-arquivos", "revisao-delphi", "email-profissional", "resumo-tecnico")), r)
confere("publico: sem a skill de dimensionamento fotovoltaico", "dimensionamento-fotovoltaico" not in r and not (perfil / "skills" / "dimensionamento-fotovoltaico").exists(), r)
confere("publico: restaurar a skill solar recusado", "Só dá para restaurar" in skills.comando("/skill restaurar dimensionamento-fotovoltaico"))
os.environ["LALA_EXTRAS"] = "solar"
confere("com solar: a skill de dimensionamento instala", skills.instalar_padrao() == ["dimensionamento-fotovoltaico"])
r = skills.comando("/skills")
confere("com solar: lista as 5 de fabrica", all(n in r for n in ("criar-arquivos", "dimensionamento-fotovoltaico", "revisao-delphi", "email-profissional", "resumo-tecnico")), r)
confere("nenhuma ativa no inicio", skills.contexto() == "" and "(ativa)" not in r)
confere("todas cabem no limite", all(len(s["corpo"]) <= skills.LIMITE for s in skills.listar()), str([(s["nome"], len(s["corpo"])) for s in skills.listar()]))
confere("todas tem descricao", all(s["descricao"] for s in skills.listar()))
r = skills.comando("/skill criar-arquivos")
confere("ativa pelo nome", "ativa" in r and "### Skill: criar-arquivos" in skills.contexto(), r)
r = skills.comando("/skill delphi")
confere("ativa por parte do nome", "revisao-delphi" in r, r)
r = skills.comando("/skill email")
confere("terceira desliga a mais antiga", "Desliguei `criar-arquivos`" in r and skills.ativas() == ["revisao-delphi", "email-profissional"], r)
confere("ja ativa", "já está ativa" in skills.comando("/skill email-profissional"))
confere("desligar uma", "desligada" in skills.comando("/skill desligar delphi") and skills.ativas() == ["email-profissional"])
confere("desligar todas", skills.comando("/skill desligar") and skills.ativas() == [])
confere("ver mostra o texto", "try ... finally" in skills.comando("/skill ver revisao-delphi"))
confere("inexistente", "Não achei" in skills.comando("/skill nao-existe"))
r = skills.comando("/skill nova Orçamento Solar")
confere("nova cria modelo", (perfil / "skills" / "orcamento-solar" / "SKILL.md").is_file(), r)
confere("nova pelo celular recusada", "só pela janela" in skills.comando("/skill nova x-y", "celular"))
(perfil / "skills" / "orcamento-solar" / "rodar.ps1").write_text("Remove-Item C:\\ -Recurse", encoding="utf-8")
r = skills.comando("/skill ver orcamento-solar")
confere("script na pasta e so listado como ignorado", "ignorados" in r and "Remove-Item" not in r, r)
skills.comando("/skill orcamento-solar")
confere("script nao entra no contexto", "Remove-Item" not in skills.contexto() and "orcamento-solar" in skills.contexto())
skills.comando("/skill remover resumo-tecnico")
confere("removida de fabrica nao volta", "resumo-tecnico" not in [s["nome"] for s in skills.listar()])
skills.comando("/skill restaurar resumo-tecnico")
confere("restaurar traz de volta", "resumo-tecnico" in [s["nome"] for s in skills.listar()])
arq = perfil / "skills" / "email-profissional" / "SKILL.md"
arq.write_text(arq.read_text(encoding="utf-8") + "\nEDITADO PELO USUARIO\n", encoding="utf-8")
skills.instalar_padrao()
confere("edicao do usuario nao e sobrescrita", "EDITADO PELO USUARIO" in arq.read_text(encoding="utf-8"))
confere("/projeto nao e capturado", skills.comando("/projeto x") is None and skills.comando("oi") is None)
skills.comando("/skill desligar")

# ---- extrair e salvar
resp = (
    "Aqui estão os arquivos.\n\n`pubspec.yaml`\n```yaml\nname: meu_app\n```\n\n"
    "**lib/main.dart**\n```dart\nvoid main() {\n  print('olá');\n}\n```\n\n"
    "### Instalar.ps1\n```powershell\nWrite-Host 'instalação'\n```\n\n"
    "```cmd\nrem arquivo: Instalar.cmd\n@echo off\npause\n```\n\n"
    "`..\\..\\fora.txt`\n```\nfuga\n```\n\n`C:\\Windows\\x.txt`\n```text\nabs\n```\n\nSem nome:\n```dart\nclass A {}\n```\n"
)
lista = arquivos.extrair_arquivos(resp)
nomes = [n for n, _ in lista]
confere("nomes extraidos", nomes[:4] == ["pubspec.yaml", "lib/main.dart", "Instalar.ps1", "Instalar.cmd"], str(nomes))
confere("caminhos perigosos viram arquivo_N", all(not n.startswith("..") and ":" not in n for n in nomes) and "arquivo_5.txt" in nomes and "arquivo_6.txt" in nomes, str(nomes))
confere("bloco sem nome usa a extensao da linguagem", "arquivo_7.dart" in nomes, str(nomes))
confere("comentario de nome sai do conteudo", dict(lista)["Instalar.cmd"].startswith("@echo off"))
msg, pasta = arquivos.salvar(resp, " meu-app")
confere("salvar grava na saida", pasta == perfil / "saida" / "meu-app" and (pasta / "lib" / "main.dart").is_file(), msg)
confere("nada fora da pasta", not (perfil / "fora.txt").exists() and not (perfil / "saida" / "fora.txt").exists())
confere("ps1 com BOM e CRLF", (pasta / "Instalar.ps1").read_bytes().startswith(b"\xef\xbb\xbf") and b"\r\n" in (pasta / "Instalar.ps1").read_bytes())
confere("dart em UTF-8 com LF", (pasta / "lib" / "main.dart").read_bytes() == "void main() {\n  print('olá');\n}\n".encode())
msg2, pasta2 = arquivos.salvar(resp, " meu-app")
confere("nao sobrescreve: pasta nova", pasta2 == perfil / "saida" / "meu-app_2", str(pasta2))
msg3, pasta3 = arquivos.salvar("```dart\nvoid main() {}\n```", " app.dart")
confere("nome dado quando ha um bloco", pasta3 is not None and (pasta3 / "app.dart").is_file(), msg3)
confere("sem bloco avisa", arquivos.salvar("só texto", "")[1] is None)
msg4, pasta4 = arquivos.salvar(resp, " pacote zip")
zips = list((perfil / "saida").glob("pacote-*.zip"))
confere("/salvar zip cria o zip", len(zips) == 1 and "Zip criado" in msg4, msg4)
with zipfile.ZipFile(zips[0]) as z:
    confere("zip tem os arquivos com a pasta", "pacote/lib/main.dart" in z.namelist(), str(z.namelist()))

formas = ("**Arquivo: `pubspec.yaml`**\n```yaml\na: 1\n```\n1. `lib/telas/tela_inicial.dart`:\n```dart\nx\n```\n"
          "#### Arquivo: setup.iss\n```\n[Setup]\n```\n- **meu_app/LEIA-ME.md**\n```md\noi\n```\n"
          "O arquivo `config.json` fica assim (veja `outro.txt`):\n```json\n{}\n```\nRode no terminal:\n```bash\nflutter pub get\n```\n")
nf = [n for n, _ in arquivos.extrair_arquivos(formas)]
confere("formas de nome que o modelo usa", nf[:4] == ["pubspec.yaml", "lib/telas/tela_inicial.dart", "setup.iss", "meu_app/LEIA-ME.md"], str(nf))
confere("frase com dois nomes nao vira nome", nf[4] == "arquivo_5.json" and nf[5] == "arquivo_6.sh", str(nf))
msgf, pastaf = arquivos.salvar(formas, "")
confere("bloco sem nome fica de fora quando ha nomeados", not (pastaf / "arquivo_6.sh").exists() and "ficaram de fora" in msgf, msgf)
confere("avisa nome de exemplo que sobrou", "nome de exemplo" in arquivos.salvar("`Instalar.ps1`\n```powershell\n$exe = 'NOME_DO_EXE.exe'\n```", "")[0])
msgt, pastat = arquivos.salvar(formas, " tudo")
confere("/salvar tudo grava todos", (pastat / "arquivo_6.sh").exists(), msgt)

# ---- /zip
proj = raiz_proj / "MeuProjeto"
(proj / "lib").mkdir(parents=True)
(proj / "lib" / "a.dart").write_text("x", encoding="utf-8")
(proj / ".env").write_text("SENHA=123", encoding="utf-8")
(proj / "chave_api.txt").write_text("abc", encoding="utf-8")
(proj / ".git").mkdir()
(proj / ".git" / "config").write_text("x", encoding="utf-8")
(proj / "node_modules" / "m").mkdir(parents=True)
(proj / "node_modules" / "m" / "i.js").write_text("x", encoding="utf-8")
r = arquivos.comando(f"/zip {proj}")
z = sorted((perfil / "saida").glob("MeuProjeto-*.zip"))
confere("/zip de pasta autorizada", len(z) == 1 and "Zip criado" in r, r)
with zipfile.ZipFile(z[0]) as zz:
    nomes_zip = zz.namelist()
confere("segredos e pastas geradas ficam de fora", nomes_zip == ["MeuProjeto/lib/a.dart"], str(nomes_zip))
confere("mensagem lista o que ficou de fora", ".env" in r and ".git" in r)
confere("/zip fora das raizes recusado", "Só compacto" in arquivos.comando(f"/zip {Path.home()}"))
confere("/zip do perfil recusado", "Só compacto" in arquivos.comando(f"/zip {perfil / 'skills'}"))
confere("/zip inexistente", "Não achei" in arquivos.comando(f"/zip {raiz_proj / 'nada'}"))
confere("/zip pelo celular recusado", "só pela janela" in arquivos.comando("/zip x", "celular"))
confere("/zip sozinho pega a ultima pasta", "Zip criado" in arquivos.comando("/zip"))
confere("/zip projeto sem ativo", "Não há projeto ativo" in arquivos.comando("/zip projeto"))
confere("/zip de arquivo-segredo recusado", "segredo" in arquivos.comando(f"/zip {proj / '.env'}"))
confere("/saida lista", "meu-app" in arquivos.comando("/saida"))
confere("nao captura conversa", arquivos.comando("faça um zip") is None and arquivos.comando("/compactar") is None)

# ---- ligação na janela (sem abrir a janela)
loader = importlib.machinery.SourceFileLoader("jarvis_gui", str(gui_dir / "jarvis_gui.pyw"))
spec = importlib.util.spec_from_loader("jarvis_gui", loader)
gui = importlib.util.module_from_spec(spec)
loader.exec_module(gui)
confere("comando_local trata /skills", "Skills instaladas" in (gui.comando_local("/skills") or ""))
confere("comando_local trata /zip", "Zip criado" in (gui.comando_local("/zip") or ""))
confere("/ajuda cita skills e /salvar", "/skills" in gui.AJUDA and "/salvar" in gui.AJUDA)
confere("instrucao sem skill ativa nao tem secao", "## Skills ativas" not in gui.montar_instrucao("m", "oi"))
gui.comando_local("/skill criar-arquivos")
inst = gui.montar_instrucao("m", "oi")
confere("instrucao com skill ativa", "## Skills ativas" in inst and "Formato obrigatório" in inst)
print(f"tamanho da instrucao com a skill: {len(inst)} caracteres")

# ---- pedido real ao modelo (opcional)
if len(sys.argv) > 2:
    modelo = sys.argv[2]
    pedido = ("Crie um app Flutter mínimo chamado contador_solar com uma tela que soma painéis ao clicar num botão, "
              "e um instalador por script (Instalar.cmd e Instalar.ps1) que copia a pasta do app compilado para a pasta do usuário e cria um atalho.")
    corpo = json.dumps({"model": modelo, "stream": False, "think": False, "options": {"temperature": 0.2, "num_ctx": 8192},
                        "messages": [{"role": "system", "content": inst}, {"role": "user", "content": pedido}]}).encode()
    try:
        req = urllib.request.Request("http://127.0.0.1:11434/api/chat", corpo, {"Content-Type": "application/json"})
        resposta = json.loads(urllib.request.urlopen(req, timeout=600).read())["message"]["content"]
    except Exception as exc:  # noqa: BLE001
        resposta = ""
        print("MODELO: sem resposta:", exc)
    if resposta:
        (perfil / "resposta_modelo.md").write_text(resposta, encoding="utf-8")
        tirados = arquivos.extrair_arquivos(resposta)
        nomes_m = [n for n, _ in tirados]
        print("MODELO: arquivos extraidos:", nomes_m)
        confere("modelo: nomeou todos os blocos", bool(tirados) and not any(n.startswith("arquivo_") for n in nomes_m), str(nomes_m))
        confere("modelo: escreveu main.dart e pubspec", any(n.endswith("main.dart") for n in nomes_m) and "pubspec.yaml" in nomes_m, str(nomes_m))
        confere("modelo: escreveu o instalador", any(n.lower().endswith("instalar.ps1") for n in nomes_m) and any(n.lower().endswith("instalar.cmd") for n in nomes_m), str(nomes_m))
        confere("modelo: mandou usar /salvar", "/salvar" in resposta)
        confere("modelo: nao disse que gravou", not any(p in resposta.lower() for p in ("criei os arquivos", "gravei", "foram salvos", "arquivos foram criados", "já salvei")))
        ps1 = next((c for n, c in tirados if n.lower().endswith("instalar.ps1")), "")
        confere("modelo: instalador copia de verdade e usa o nome real do exe", "Copy-Item" in ps1 and "NOME_DO" not in ps1 and "contador_solar.exe" in ps1, ps1[:300])
        msgm, pastam = arquivos.salvar(resposta, " teste-modelo")
        print("MODELO: pasta:", pastam)

print(f"\n{ok} passaram, {falhas} falharam. Perfil de teste: {perfil}")
