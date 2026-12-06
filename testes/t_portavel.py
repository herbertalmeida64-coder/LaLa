"""O índice do RAG copiado para outro perfil e outra pasta continua válido? Uso: python t_portavel.py <gui>"""
import json, os, shutil, sqlite3, sys, tempfile, time
from pathlib import Path

gui_dir = Path(sys.argv[1])
sys.path.insert(0, str(gui_dir))
base = Path(tempfile.mkdtemp(prefix="jarvis_t_"))
perfil_a, perfil_b = base / "perfilA", base / "perfilB"
raiz_a, raiz_b = base / "PC um" / "Biblioteca DartRAD", base / "PC dois" / "outra pasta" / "Biblioteca DartRAD"
ok = []


def confere(nome, cond, extra=""):
    ok.append(bool(cond)); print(("OK   " if cond else "FALHA"), nome, ("  [" + str(extra)[:300] + "]") if not cond else "", flush=True)


def usar(perfil, raiz):
    perfil.mkdir(parents=True, exist_ok=True)
    (perfil / "projetos.json").write_text(json.dumps({"projetos": [{"nome": "DartRAD Studio", "caminho": str(raiz)}],
                                                      "raizes": [str(raiz.parent)], "ativo": "DartRAD Studio"}), encoding="utf-8")
    os.environ["OPENJARVIS_HOME"] = str(perfil)
    for m in ("rag", "oficina"):
        sys.modules.pop(m, None)
    import rag
    return rag, {"nome": "DartRAD Studio", "caminho": str(raiz)}


(raiz_a / "manual").mkdir(parents=True)
(raiz_a / "runtime").mkdir()
(raiz_a / "manual" / "botao.md").write_text("# TButton\n\nO componente TButton mostra um botão. A propriedade Caption define o texto.\n" * 3, encoding="utf-8")
(raiz_a / "manual" / "grade.md").write_text("# TDBGrid\n\nA grade mostra registros de um DataSource em linhas e colunas.\n" * 3, encoding="utf-8")
(raiz_a / "runtime" / "form.dart").write_text("class TForm extends StatefulWidget {\n  final String caption;\n  const TForm({super.key, required this.caption});\n}\n", encoding="utf-8")
(raiz_a / "tabela.csv").write_text("componente;evento\nTButton;OnClick\nTEdit;OnChange\n", encoding="utf-8")

rag, proj = usar(perfil_a, raiz_a)
r = rag.indexar(proj)
confere("PC um: indexou 4 arquivos com vetores", r["arquivos"] == 4 and r["trechos"] >= 4 and r["com_vetor"] == r["trechos"] and not r["erro"], r)
marca = dict(sqlite3.connect(perfil_a / "rag" / "dartrad-studio.sqlite").execute("SELECT rel, hash FROM arquivos"))
confere("marca do documento tem sha256", marca["tabela.csv"].count(":") == 3 and len(marca["tabela.csv"].split(":")[3]) == 64, marca["tabela.csv"])
r = rag.indexar(proj)
confere("PC um: segunda indexacao nao refaz nada", r["mudados"] == 0 and r["novos_vetores"] == 0, r)

# "outro PC": outra pasta, outro perfil, datas diferentes
shutil.copytree(raiz_a, raiz_b)
agora = time.time() + 86400
for p in raiz_b.rglob("*"):
    os.utime(p, (agora, agora))
(perfil_b / "rag").mkdir(parents=True)
shutil.copyfile(perfil_a / "rag" / "dartrad-studio.sqlite", perfil_b / "rag" / "dartrad-studio.sqlite")
rag, proj = usar(perfil_b, raiz_b)
r = rag.indexar(proj)
confere("PC dois: indice copiado vale (0 mudados, 0 vetores novos)", r["mudados"] == 0 and r["novos_vetores"] == 0 and r["arquivos"] == 4, r)
achados = rag.buscar(proj, "qual propriedade define o texto do botão?", quantos=2)
confere("PC dois: busca acha o manual do botao", achados and achados[0]["rel"] == "manual/botao.md", [a["rel"] for a in achados])
achados = rag.buscar(proj, "evento OnChange", quantos=2)
confere("PC dois: busca acha o documento csv", any(a["rel"] == "tabela.csv" for a in achados), [a["rel"] for a in achados])
r = rag.indexar(proj)
confere("PC dois: terceira indexacao continua sem refazer", r["mudados"] == 0 and r["novos_vetores"] == 0, r)

# índice no formato antigo (sem sha): não pode forçar releitura
db = sqlite3.connect(perfil_b / "rag" / "dartrad-studio.sqlite")
st = (raiz_b / "tabela.csv").stat()
db.execute("UPDATE arquivos SET hash = ? WHERE rel = 'tabela.csv'", (f"doc:{st.st_size}:{st.st_mtime_ns}",)); db.commit(); db.close()
r = rag.indexar(proj)
nova = dict(sqlite3.connect(perfil_b / "rag" / "dartrad-studio.sqlite").execute("SELECT rel, hash FROM arquivos"))["tabela.csv"]
confere("formato antigo: aceito sem refazer e marca atualizada", r["mudados"] == 0 and r["novos_vetores"] == 0 and nova.count(":") == 3, (r, nova))

# mudança real é detectada
(raiz_b / "tabela.csv").write_text("componente;evento\nTButton;OnClick\nTEdit;OnChange\nTTimer;OnTimer\n", encoding="utf-8")
(raiz_b / "manual" / "botao.md").write_text("# TButton\n\nTexto novo sobre o botão.\n", encoding="utf-8")
r = rag.indexar(proj)
confere("mudanca de conteudo: 2 arquivos refeitos", r["mudados"] == 2 and r["novos_vetores"] >= 2, r)
print(f"\n{sum(ok)}/{len(ok)} passaram")
shutil.rmtree(base, ignore_errors=True)
