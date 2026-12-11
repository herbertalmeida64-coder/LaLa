"""Planilhas do LaLa: transforma as tabelas de uma resposta em um arquivo .xlsx.

Só biblioteca padrão (um .xlsx é um zip com XML). Sem macros, sem links externos.
Os arquivos vão sempre para uma pasta do próprio LaLa; o nome é limpo e nunca
sobrescreve um arquivo que já existe.
"""

from __future__ import annotations

import re
import unicodedata
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import idioma
from idioma import trad

PEDIDO = re.compile(r"\b(planilhas?|excel|xlsx|spreadsheets?)\b", re.I)
MAX_LINHAS, MAX_COLUNAS, MAX_ABAS = 2000, 60, 8
# Palavras do pedido que não entram no nome do arquivo (o inglês só vale com o LaLa em inglês).
PALAVRAS_FORA_DO_NOME = {"crie", "cria", "criar", "faça", "faca", "fazer", "monte", "montar", "gere", "gerar",
                         "uma", "para", "com", "por", "que", "dos", "das", "meus", "minhas", "favor", "quero"}
PALAVRAS_FORA_DO_NOME_EN = {"create", "make", "build", "generate", "put", "together", "set", "the", "for", "with",
                            "and", "please", "want", "need", "give", "can", "you", "could", "would", "new", "some",
                            "into", "from", "that", "this", "out"}

# Nomes de funções em português -> nomes que o arquivo .xlsx guarda (sempre em inglês).
FUNCOES = {
    "SOMA": "SUM", "MÉDIA": "AVERAGE", "MEDIA": "AVERAGE", "MÁXIMO": "MAX", "MAXIMO": "MAX",
    "MÍNIMO": "MIN", "MINIMO": "MIN", "CONT.NÚM": "COUNT", "CONT.NUM": "COUNT",
    "CONT.VALORES": "COUNTA", "CONT.SE": "COUNTIF", "SOMASE": "SUMIF", "SE": "IF", "E": "AND",
    "OU": "OR", "ARRED": "ROUND", "PROCV": "VLOOKUP", "HOJE": "TODAY", "AGORA": "NOW",
    "ABS": "ABS", "MULT": "PRODUCT", "SOMARPRODUTO": "SUMPRODUCT", "SEERRO": "IFERROR",
}
PERMITIDAS = set(FUNCOES.values())


# Verbos e perguntas em português e em inglês (o pedido pode vir nos dois idiomas).
RE_CRIAR = re.compile(r"\b(cri[ae]\w*|fa[cz]\w*|faca|mont[ae]\w*|ger[ae]\w*|prepar\w+|elabor\w+|constr\w+|"
                      r"organiz\w+|coloc\w+|transform\w+|quero|queria|preciso|me\s+d[aáeê]|"
                      r"creat\w*|mak(?:e|es|ing)|build\w*|generat\w+|put\s+together|set\s+up|want|need|"
                      r"give\s+me)\b", re.I)
RE_DUVIDA = re.compile(r"^\s*(como|o\s+que|qual|quais|por\s*que|porque|onde|quando|para\s+que|"
                       r"abr[aei]\w*|abre|fech\w+|"
                       r"how|what|which|why|where|when|open\w*|clos\w+)\b", re.I)


def pediu_planilha(pedido: str) -> bool:
    """O usuário quer que uma planilha seja CRIADA (e não tirar uma dúvida sobre o Excel)."""
    if not PEDIDO.search(pedido):
        return False
    if RE_CRIAR.search(pedido):
        return True
    # Sem verbo de criar: "planilha de gastos de dezembro" vale; "como abro o Excel?" não.
    return not RE_DUVIDA.search(pedido) and bool(re.search(r"\b(planilhas?|spreadsheets?)\b", pedido, re.I))


# ---- ler as tabelas Markdown da resposta ----------------------------------
def _celulas(linha: str) -> list[str]:
    linha = linha.strip()
    if linha.startswith("|"):
        linha = linha[1:]
    if linha.endswith("|") and not linha.endswith("\\|"):
        linha = linha[:-1]
    return [c.replace("\\|", "|").strip() for c in re.split(r"(?<!\\)\|", linha)]


def _limpar(texto: str) -> str:
    texto = re.sub(r"<br\s*/?>", " ", texto)
    texto = re.sub(r"`([^`]*)`", r"\1", texto)
    texto = re.sub(r"\*\*([^*]+)\*\*", r"\1", texto)
    texto = re.sub(r"__([^_]+)__", r"\1", texto)
    return re.sub(r"\\([*_|=\-+$])", r"\1", texto).strip()


def tabelas_markdown(texto: str) -> list[tuple[str, list[list[str]]]]:
    """[(título, linhas)] de cada tabela Markdown; a primeira linha é o cabeçalho."""
    linhas = texto.splitlines()
    tabelas, i, titulo = [], 0, ""
    while i < len(linhas):
        atual = linhas[i].strip()
        separador = linhas[i + 1].strip() if i + 1 < len(linhas) else ""
        if "|" in atual and re.fullmatch(r"\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?", separador):
            dados = [[_limpar(c) for c in _celulas(atual)]]
            i += 2
            while i < len(linhas) and "|" in linhas[i] and linhas[i].strip():
                dados.append([_limpar(c) for c in _celulas(linhas[i])])
                i += 1
            largura = min(MAX_COLUNAS, max(len(l) for l in dados))
            dados = [(l + [""] * largura)[:largura] for l in dados[:MAX_LINHAS]]
            tabelas.append((titulo, dados))
            titulo = ""
            continue
        m = re.match(r"(?:#{1,6}\s+|\*\*)([^*#|]{2,60}?)(?:\*\*)?:?\s*$", atual)
        if m:
            titulo = m.group(1).strip()
        i += 1
    return tabelas[:MAX_ABAS]


# ---- valores das células ----------------------------------------------------
def _formula(texto: str) -> str:
    """Fórmula escrita à moda do Excel em português -> forma guardada no arquivo."""
    corpo = texto[1:].strip()
    partes = re.split(r'("[^"]*")', corpo)  # não mexer dentro de textos entre aspas
    for n in range(0, len(partes), 2):
        trecho = partes[n].replace(";", ",")
        if not idioma.ingles():
            # Vírgula decimal (12,5) só em português; em inglês a vírgula separa argumentos: ROUND(A1,2).
            trecho = re.sub(r"(\d),(\d{1,2})(?!\d)(?=\s*[-+*/)^]|\s*$)", r"\1.\2", trecho)
        trecho = re.sub(
            r"([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ.]*)\s*\(",
            lambda m: FUNCOES.get(m.group(1).upper(), m.group(1).upper()) + "(", trecho)
        partes[n] = trecho
    return "".join(partes)


RE_TOKEN = re.compile(
    r'\s*(?:(?P<txt>"[^"]*")|(?P<num>\d+(?:\.\d+)?)|(?P<fun>[A-Z][A-Z.]*)\(|'
    r'(?P<ref>\$?[A-Z]{1,3}\$?\d{1,7}(?::\$?[A-Z]{1,3}\$?\d{1,7})?)|'
    r'(?P<op><=|>=|<>|[-+*/^&<>=])|(?P<sinal>[(),%]))')


def formula_valida(formula: str) -> bool:
    """Aceita só contas simples: números, textos, células, operadores e funções conhecidas.

    Uma fórmula que o Excel não entende corrompe o arquivo inteiro, e uma fórmula
    com links ou comandos pode ser perigosa; nos dois casos a célula fica como texto.
    """
    tokens, pos = [], 0
    formula = formula.strip()
    while pos < len(formula):
        m = RE_TOKEN.match(formula, pos)
        if not m or m.end() == pos:
            return False
        tipo = m.lastgroup
        if tipo == "fun" and m.group("fun") not in PERMITIDAS:
            return False
        tokens.append((tipo, m.group(tipo)))
        pos = m.end()
        while pos < len(formula) and formula[pos].isspace():
            pos += 1
    i = 0

    def expressao() -> bool:
        nonlocal i
        while True:
            while i < len(tokens) and tokens[i] == ("op", "-") or \
                    (i < len(tokens) and tokens[i] == ("op", "+")):
                i += 1
            if i >= len(tokens):
                return False
            tipo, valor = tokens[i]
            i += 1
            if tipo == "fun":
                if i < len(tokens) and tokens[i] == ("sinal", ")"):
                    i += 1
                else:
                    while True:
                        if not expressao():
                            return False
                        if i < len(tokens) and tokens[i] == ("sinal", ","):
                            i += 1
                            continue
                        break
                    if i >= len(tokens) or tokens[i] != ("sinal", ")"):
                        return False
                    i += 1
            elif (tipo, valor) == ("sinal", "("):
                if not expressao() or i >= len(tokens) or tokens[i] != ("sinal", ")"):
                    return False
                i += 1
            elif tipo not in ("num", "ref", "txt"):
                return False
            while i < len(tokens) and tokens[i] == ("sinal", "%"):
                i += 1
            if i < len(tokens) and tokens[i][0] == "op":
                i += 1
                continue
            return True

    return bool(tokens) and expressao() and i == len(tokens)


def avisos_de_formulas(linhas: list[list[str]]) -> list[str]:
    """Células cuja fórmula aponta para ela mesma ou para fora da tabela (erro comum do modelo)."""
    avisos = []
    for r, linha in enumerate(linhas[1:], 2):
        for c, texto in enumerate(linha):
            tipo, valor = interpretar(texto)
            if tipo != "f":
                if texto.strip().startswith("=") and len(texto.strip()) > 1:
                    avisos.append(trad("{celula} ficou como texto (fórmula não reconhecida)", celula=f"{_coluna(c)}{r}"))
                continue
            for a, b in re.findall(r"\$?([A-Z]{1,3})\$?(\d{1,7})", re.sub(r'"[^"]*"', "", str(valor))):
                if a == _coluna(c) and int(b) == r:
                    avisos.append(trad("{celula} aponta para ela mesma", celula=f"{_coluna(c)}{r}"))
                    break
    return avisos


def interpretar(texto: str) -> tuple[str, object]:
    """("f", fórmula) | ("n", número) | ("m", número em reais) | ("p", fração) | ("s", texto)."""
    t = texto.strip()
    if not t:
        return "s", ""
    if t.startswith("=") and len(t) > 1:
        formula = _formula(t)
        # Só contas simples com funções conhecidas. Qualquer outra coisa (links, DDE,
        # referências a outros arquivos) fica como texto e não é executada pelo Excel.
        return ("f", formula) if formula_valida(formula) else ("s", t)
    tipo, bruto = "n", t
    ingles = idioma.ingles()
    m = re.fullmatch(r"(-?)\s*R\$\s*(-?[\d.,]+)", t) or (
        re.fullmatch(r"(-?)\s*(?:US)?\$\s*(-?[\d.,]+)", t) if ingles else None)
    if m:
        tipo, bruto = "m", m.group(1) + m.group(2)
    elif t.endswith("%"):
        tipo, bruto = "p", t[:-1].strip()
    if ingles and re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", bruto):
        numero = float(bruto.replace(",", ""))  # 1,234.50 (inglês)
    elif (re.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d+)?", bruto) and not (ingles and re.fullmatch(r"-?\d+\.\d+", bruto))) \
            or re.fullmatch(r"-?\d+,\d+", bruto):
        # 1.234,50 (português); em inglês, 1.234 é decimal e cai no caso de baixo
        numero = float(bruto.replace(".", "").replace(",", "."))
    elif re.fullmatch(r"-?\d+(\.\d+)?", bruto):
        if tipo == "n" and len(bruto.lstrip("-")) > 1 and bruto.lstrip("-")[0] == "0" \
                and "." not in bruto:
            return "s", t  # códigos como 007 ou CEP ficam como texto
        numero = float(bruto)
    else:
        return "s", t
    if tipo == "p":
        numero /= 100
    return tipo, numero


# ---- escrever o .xlsx ---------------------------------------------------------
def _coluna(n: int) -> str:
    letras = ""
    while n >= 0:
        letras = chr(65 + n % 26) + letras
        n = n // 26 - 1
    return letras


def _numero(v: float) -> str:
    return repr(int(v)) if float(v).is_integer() and abs(v) < 1e15 else repr(float(v))


def _folha(linhas: list[list[str]]) -> str:
    larguras = [8.0] * len(linhas[0])
    # Colunas com valores em reais: as fórmulas dessas colunas ganham o mesmo formato.
    em_reais = {c for linha in linhas[1:] for c, t in enumerate(linha) if interpretar(t)[0] == "m"}
    xml = []
    for r, linha in enumerate(linhas):
        celulas = []
        for c, texto in enumerate(linha):
            ref = f"{_coluna(c)}{r + 1}"
            tipo, valor = ("s", texto) if r == 0 else interpretar(texto)
            larguras[c] = min(60.0, max(larguras[c], len(texto) * 1.15 + 2))
            if tipo == "s":
                if valor == "":
                    continue
                estilo = ' s="1"' if r == 0 else ""
                celulas.append(f'<c r="{ref}" t="inlineStr"{estilo}><is><t xml:space="preserve">'
                               f'{escape(str(valor))}</t></is></c>')
            elif tipo == "f":
                estilo = ' s="2"' if c in em_reais else ""
                celulas.append(f'<c r="{ref}"{estilo}><f>{escape(str(valor))}</f></c>')
            else:
                estilo = {"m": ' s="2"', "p": ' s="3"'}.get(tipo, "")
                celulas.append(f'<c r="{ref}"{estilo}><v>{_numero(valor)}</v></c>')
        xml.append(f'<row r="{r + 1}">{"".join(celulas)}</row>')
    colunas = "".join(f'<col min="{i + 1}" max="{i + 1}" width="{w:.1f}" customWidth="1"/>'
                      for i, w in enumerate(larguras))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" '
            'activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
            f'<cols>{colunas}</cols><sheetData>{"".join(xml)}</sheetData></worksheet>')


ESTILOS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
    '<numFmts count="1"><numFmt numFmtId="164" formatCode="&quot;R$&quot;\\ #,##0.00"/></numFmts>'
    '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
    '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
    '<fills count="3"><fill><patternFill patternType="none"/></fill>'
    '<fill><patternFill patternType="gray125"/></fill>'
    '<fill><patternFill patternType="solid"><fgColor rgb="FFE3E6FB"/></patternFill></fill></fills>'
    '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    '<cellXfs count="4"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
    '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>'
    '<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
    '<xf numFmtId="10" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
    '</cellXfs></styleSheet>'
)


def _estilos(tabelas: list[tuple[str, list[list[str]]]]) -> str:
    """Os estilos; em inglês o formato de moeda é $, a não ser que a tabela use R$."""
    em_reais = any("R$" in c for _, linhas in tabelas for linha in linhas[1:] for c in linha)
    if idioma.ingles() and not em_reais:
        return ESTILOS.replace("&quot;R$&quot;", "&quot;$&quot;")
    return ESTILOS


def _nome_aba(titulo: str, n: int, usados: set[str]) -> str:
    nome = re.sub(r"[\[\]:*?/\\']", " ", titulo).strip()[:28] or trad("Planilha{n}", n=n)
    base, k = nome, 2
    while nome.lower() in usados:
        nome = f"{base[:25]} {k}"
        k += 1
    usados.add(nome.lower())
    return nome


def nome_seguro(nome: str) -> str:
    """Nome de arquivo sem acentos, sem caminho e sem caracteres proibidos."""
    nome = unicodedata.normalize("NFD", nome)
    nome = "".join(c for c in nome if unicodedata.category(c) != "Mn")
    nome = re.sub(r"\.xlsx?$", "", nome.strip(), flags=re.I)
    nome = re.sub(r"[^A-Za-z0-9 _-]+", " ", nome)
    nome = re.sub(r"\s+", "-", nome.strip()).strip("-_.")[:60].lower()
    return nome or ("spreadsheet" if idioma.ingles() else "planilha")


def escrever_xlsx(destino: Path, tabelas: list[tuple[str, list[list[str]]]]) -> None:
    usados: set[str] = set()
    abas = [_nome_aba(t, n, usados) for n, (t, _) in enumerate(tabelas, 1)]
    cabeca = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    ns = "http://schemas.openxmlformats.org/"
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", cabeca + (
            f'<Types xmlns="{ns}package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
            + "".join(f'<Override PartName="/xl/worksheets/sheet{n}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                      for n in range(1, len(abas) + 1)) + "</Types>"))
        z.writestr("_rels/.rels", cabeca + (
            f'<Relationships xmlns="{ns}package/2006/relationships"><Relationship Id="rId1" '
            f'Type="{ns}officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            "</Relationships>"))
        z.writestr("xl/workbook.xml", cabeca + (
            f'<workbook xmlns="{ns}spreadsheetml/2006/main" '
            f'xmlns:r="{ns}officeDocument/2006/relationships"><sheets>'
            + "".join(f'<sheet name="{escape(a, {chr(34): "&quot;"})}" sheetId="{n}" r:id="rId{n}"/>'
                      for n, a in enumerate(abas, 1))
            + '</sheets><calcPr calcId="191029" fullCalcOnLoad="1"/></workbook>'))
        z.writestr("xl/_rels/workbook.xml.rels", cabeca + (
            f'<Relationships xmlns="{ns}package/2006/relationships">'
            + "".join(f'<Relationship Id="rId{n}" Type="{ns}officeDocument/2006/relationships/worksheet" '
                      f'Target="worksheets/sheet{n}.xml"/>' for n in range(1, len(abas) + 1))
            + f'<Relationship Id="rId{len(abas) + 1}" Type="{ns}officeDocument/2006/relationships/styles" '
              'Target="styles.xml"/></Relationships>'))
        z.writestr("xl/styles.xml", _estilos(tabelas))
        for n, (_, linhas) in enumerate(tabelas, 1):
            z.writestr(f"xl/worksheets/sheet{n}.xml", _folha(linhas))


def salvar_da_resposta(resposta: str, pedido: str, pasta: Path) -> tuple[Path, list[str]] | None:
    """Se a resposta tiver tabelas, grava-as em pasta/<nome>.xlsx.

    Devolve (caminho, avisos sobre fórmulas suspeitas) ou None se não havia tabela."""
    tabelas = [(t, l) for t, l in tabelas_markdown(resposta) if len(l) >= 2]
    if not tabelas:
        return None
    m = re.search(r"(?:nome d[oe] (?:arquivo|ficheiro)|file\s*name)\W*[:：]\s*\**`?([^\n`*]+)", resposta, re.I)
    if m:
        nome = nome_seguro(m.group(1))
    else:
        vazias = PALAVRAS_FORA_DO_NOME | (PALAVRAS_FORA_DO_NOME_EN if idioma.ingles() else set())
        palavras = [p for p in re.findall(r"\w{3,}", PEDIDO.sub(" ", pedido)) if p.lower() not in vazias]
        nome = nome_seguro(" ".join(palavras[:4]))
    pasta.mkdir(parents=True, exist_ok=True)
    destino, k = pasta / f"{nome}.xlsx", 2
    while destino.exists():
        destino = pasta / f"{nome}-{k}.xlsx"
        k += 1
    if destino.resolve().parent != pasta.resolve():
        raise ValueError(trad("caminho fora da pasta de planilhas"))
    escrever_xlsx(destino, tabelas)
    avisos = [a for _, linhas in tabelas for a in avisos_de_formulas(linhas)]
    return destino, avisos[:6]
