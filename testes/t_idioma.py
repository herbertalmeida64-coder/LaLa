"""Idiomas: catálogo inglês completo para todo texto marcado, campos iguais, ajudantes de número, data e comando.

Uso:  python testes\\t_idioma.py <pasta gui> [--detalhe]
Não abre a janela. Com --detalhe lista, por arquivo, os textos em português ainda sem trad()/N_().
"""
import ast
import re
import string
import sys
from datetime import datetime
from pathlib import Path

gui = Path(sys.argv[1]).resolve()
detalhe = "--detalhe" in sys.argv
sys.path.insert(0, str(gui))
import idioma  # noqa: E402

ok = []


def confere(nome, cond, extra=""):
    ok.append(bool(cond))
    print(("OK   " if cond else "FALHA"), nome, (f"-> {extra}" if extra and not cond else ""), flush=True)


def campos(texto):
    try:
        return {f for _, f, _, _ in string.Formatter().parse(texto) if f}
    except ValueError:
        return None


PT = re.compile(r"[áéíóúâêôãõçÁÉÍÓÚÂÊÔÃÕÇ]|\b(você|não|para|com|uma|arquivo|pasta|conversa|modelo|"
                r"comando|aqui|agora|ainda|depois|nenhum|nenhuma|salvar|abrir|clique)\b", re.I)
arquivos = sorted(gui.glob("*.py")) + sorted(gui.glob("*.pyw")) + sorted((gui.parent / "ponte").glob("*.py"))
usados: dict[str, list[str]] = {}
sem_marca: dict[str, list[str]] = {}
dinamicos: list[str] = []
for arq in arquivos:
    if arq.name == "idioma.py":
        continue
    arvore = ast.parse(arq.read_text(encoding="utf-8"))
    docs, marcados = set(), set()
    for no in ast.walk(arvore):
        if isinstance(no, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and no.body \
                and isinstance(no.body[0], ast.Expr) and isinstance(no.body[0].value, ast.Constant):
            docs.add(id(no.body[0].value))
        if isinstance(no, ast.Call):
            nome = no.func.id if isinstance(no.func, ast.Name) else (
                no.func.attr if isinstance(no.func, ast.Attribute) else "")
            if nome in ("trad", "N_"):
                if no.args and isinstance(no.args[0], ast.Constant) and isinstance(no.args[0].value, str):
                    usados.setdefault(no.args[0].value, []).append(f"{arq.name}:{no.lineno}")
                    marcados.add(id(no.args[0]))
                elif nome == "N_" or (no.args and not isinstance(no.args[0], (ast.Name, ast.Subscript, ast.Attribute,
                                                                               ast.Call, ast.IfExp))):
                    dinamicos.append(f"{arq.name}:{no.lineno}")
    for no in ast.walk(arvore):
        if isinstance(no, ast.Constant) and isinstance(no.value, str) and id(no) not in docs \
                and id(no) not in marcados and PT.search(no.value):
            sem_marca.setdefault(arq.name, []).append(f"{no.lineno}: {no.value[:70]!r}")

cat = idioma.catalogo()
confere("catálogos JSON lidos sem erro", not idioma.ERROS, "; ".join(idioma.ERROS))
faltam = sorted(t for t in usados if t not in cat)
confere(f"todo texto marcado tem tradução ({len(usados)} textos)", not faltam,
        "; ".join(f"{usados[t][0]} {t[:60]!r}" for t in faltam[:15]) + (f" (+{len(faltam) - 15})" if len(faltam) > 15 else ""))
ruins = [k for k, v in cat.items() if campos(k) is not None and campos(v) is not None and campos(k) != campos(v)]
confere("campos {nome} iguais em pt e en", not ruins, "; ".join(repr(k[:50]) for k in ruins[:10]))
iguais = [k for k, v in cat.items() if k == v and PT.search(k)]
confere("nenhuma tradução ficou em português", not iguais, "; ".join(repr(k[:50]) for k in iguais[:10]))
confere("trad() só com texto fixo ou variável marcada", not dinamicos, ", ".join(dinamicos[:10]))
orfas = [k for k in cat if k not in usados]

# pt-PT: o mesmo conjunto de textos, campos e crases iguais, sem as palavras do Brasil mais visíveis
cat_pt = idioma.catalogo("pt-PT")
confere("pt-PT: catálogo lido sem erro", cat_pt and not idioma.ERROS, "; ".join(idioma.ERROS))
faltam_pt = sorted(t for t in usados if t not in cat_pt)
confere(f"pt-PT: todo texto marcado tem tradução ({len(usados)} textos)", not faltam_pt,
        "; ".join(f"{usados[t][0]} {t[:60]!r}" for t in faltam_pt[:15]))
ruins_pt = [k for k, v in cat_pt.items() if campos(k) is not None and campos(v) is not None and campos(k) != campos(v)]
confere("pt-PT: campos {nome} iguais", not ruins_pt, "; ".join(repr(k[:50]) for k in ruins_pt[:10]))
CRASES = re.compile(r"`[^`\n]*`")
mudou_crase = [k for k, v in cat_pt.items() if sorted(CRASES.findall(k)) != sorted(CRASES.findall(v))]
confere("pt-PT: comandos e código entre crases intactos", not mudou_crase, "; ".join(repr(k[:50]) for k in mudou_crase[:10]))
BRASIL = re.compile(r"\b(arquivos?|usuários?|celular|planilhas?|senhas?|aplicativos?)\b", re.I)
brasil = [v for v in cat_pt.values() if BRASIL.search(re.sub(r"\{\w+\}", "", CRASES.sub("", v)))]  # campos não contam
confere("pt-PT: sem arquivo, usuário, celular, planilha, senha nem aplicativo fora das crases", not brasil,
        "; ".join(repr(v[:60]) for v in brasil[:10]))
# lala-1-1-6: nos textos visíveis o assistente chama-se LaLa; ficam só os nomes internos (pasta .openjarvis,
# variáveis OPENJARVIS_*, o ficheiro jarvis_gui), que a pessoa precisa de escrever tal como são.
INTERNOS = re.compile(r"\.?openjarvis|OPENJARVIS\w*|jarvis_gui\w*", re.I)
com_jarvis = [t for c in (cat, cat_pt) for par in c.items() for t in par
              if re.search("jarvis", INTERNOS.sub("", t), re.I)]
confere("pt, pt-PT e en: nenhum «Jarvis» visível (só os nomes internos)", not com_jarvis,
        "; ".join(repr(t[:60]) for t in com_jarvis[:10]))

# ajudantes
idioma.definir("pt")
confere("pt: número 1.234,5", idioma.numero(1234.5) == "1.234,5")
confere("pt: trad devolve o original", idioma.trad("Salvar") == "Salvar")
dia = datetime(2026, 12, 6, 9, 57)
confere("pt: data por extenso", idioma.data_extenso(dia) == "domingo, 6 de dezembro de 2026")
confere("pt: data curta", idioma.data_curta(dia) == "06/12 09:57")
idioma.definir("en")
confere("en: número 1,234.5", idioma.numero(1234.5) == "1,234.5")
confere("en: data por extenso", idioma.data_extenso(dia) == "Sunday, December 6, 2026")
confere("en: data curta", idioma.data_curta(dia) == "Dec 6, 09:57")
confere("en: texto sem tradução sai igual", idioma.trad("texto que não existe no catálogo") == "texto que não existe no catálogo")
confere("código inválido vira pt", idioma.definir("xx") == "pt")
confere("pt-PT é válido e tem nome", idioma.valido("pt-PT") and idioma.NOMES["pt-PT"] == "Português (Portugal)")
idioma.definir("pt-PT")
confere("pt-PT: número 1.234,5", idioma.numero(1234.5) == "1.234,5")
confere("pt-PT: data por extenso", idioma.data_extenso(dia) == "domingo, 6 de dezembro de 2026")
confere("pt-PT: data curta", idioma.data_curta(dia) == "06/12 09:57")
confere("pt-PT: não é inglês", not idioma.ingles())
com_arquivo = next(k for k in cat_pt if re.search(r"\barquivo\b", CRASES.sub("", k)))
confere("pt-PT: arquivo vira ficheiro", "ficheiro" in idioma.trad(com_arquivo), idioma.trad(com_arquivo))
confere("pt-PT: texto sem tradução sai igual", idioma.trad("texto que não existe no catálogo") == "texto que não existe no catálogo")
n = idioma.normalizar_comando
confere("comando: /reminder", n("/reminder tomorrow at 9am call") == "/lembrete tomorrow at 9am call")
confere("comando: /voice on", n("/voice on") == "/voz ligar")
confere("comando: /voz off", n("/voz off") == "/voz desligar")
confere("comando: /skill new x", n("/skill new x") == "/skill nova x")
confere("comando: /project add", n("/project add Site = C:\\x") == "/projeto adicionar Site = C:\\x")
confere("comando: português intacto", n("/lembrete amanhã às 9h") == "/lembrete amanhã às 9h")
confere("comando: texto livre intacto", n("open the door") == "open the door")
confere("comando: texto colado no /import-memory intacto",
        n("/import-memory List of things I like: tea") == "/importar-memoria List of things I like: tea")
confere("comando: /import-memory delete 3 e delete all",
        n("/import-memory delete 3") == "/importar-memoria apagar 3" and n("/import-memory delete all") == "/importar-memoria apagar all")
confere("comando: /import-memory confirm e file",
        n("/import-memory confirm") == "/importar-memoria confirmar" and n("/import-memory file") == "/importar-memoria arquivo")

# e-mail: os padrões em inglês só valem com o LaLa em inglês
import email_leitura  # noqa: E402
idioma.definir("pt")
confere("pt: texto em inglês com e-mail é conversa", email_leitura.interpretar("please see our e-mail policy") is None
        and email_leitura.interpretar("o que é um inbox zero") is None)
confere("pt: pedido em português continua", email_leitura.interpretar("tenho e-mails novos?") == ("listar", 0))
idioma.definir("en")
confere("en: check my emails lista a caixa", email_leitura.interpretar("check my emails") == ("listar", 0))
confere("en: e-mail address e inbox zero são conversa", email_leitura.interpretar("what is my email address?") is None
        and email_leitura.interpretar("what is inbox zero") is None
        and email_leitura.interpretar("what is the new e-mail address of the client?") is None)

# lembretes: data com barra segue o idioma (pt dia/mês; en mês/dia, salvo primeiro número acima de 12)
import lembretes  # noqa: E402
base = datetime(2026, 12, 6, 12, 0)
idioma.definir("en")
q_en, _ = lembretes.extrair_data("12/10 at 9am dentist", base)
q_en2, _ = lembretes.extrair_data("25/12 dinner", base)
idioma.definir("pt")
q_pt, _ = lembretes.extrair_data("12/10 às 9h dentista", base)
confere("lembrete en: 12/10 é 10 de dezembro; 25/12 é 25 de dezembro",
        q_en and (q_en.month, q_en.day) == (12, 10) and q_en2 and (q_en2.month, q_en2.day) == (12, 25))
confere("lembrete pt: 12/10 é 12 de outubro", q_pt and (q_pt.month, q_pt.day) == (10, 12))

# segurança: bloqueios ampliados valem em português e o LaLa não fecha a si mesmo
import controle_pc  # noqa: E402
import navegador  # noqa: E402
controle_pc.SIMULAR = True
recusa_pt = navegador.Recusa
try:
    navegador._conferir_site("https://www.chase.com/login")
    banco_barrado = False
except recusa_pt:
    banco_barrado = True
confere("pt: botão Pay now e banco estrangeiro barrados", navegador._compra("Pay now") and banco_barrado)
confere("pt e en: 'fechar o lala' é recusado", isinstance(controle_pc.interpretar("feche o lala"), str)
        and "mesmo" in controle_pc.interpretar("feche o lala"))
idioma.definir("en")
confere("en: 'close lala' é recusado", isinstance(controle_pc.interpretar("close lala"), str))
idioma.definir("pt")

print(f"\nTextos marcados: {len(usados)} | traduções no catálogo: {len(cat)} | sem uso: {len(orfas)}")
print("Textos em português ainda sem marca (inclui regex e chaves internas; não é falha):")
for nome, linhas in sorted(sem_marca.items()):
    print(f"  {nome:24s} {len(linhas)}")
    if detalhe:
        for linha in linhas:
            print("     ", linha)
print(f"\n{sum(ok)}/{len(ok)} passaram")
sys.exit(0 if all(ok) else 1)
