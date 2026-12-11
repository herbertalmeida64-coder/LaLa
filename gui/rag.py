"""RAG do LaLa: índice local do código e dos documentos dos projetos cadastrados na oficina.

- Corta cada arquivo de código em trechos de umas 50 linhas (com sobreposição), respeitando,
  quando dá, o começo de funções e classes.
- Guarda tudo em ~/.openjarvis/rag/<projeto>.sqlite. Nada sai do PC: os vetores são calculados
  pelo Ollama local (modelo de embeddings) e a busca é feita aqui, com SQLite e NumPy.
- A busca combina duas notas: por PALAVRAS (BM25, não precisa de modelo) e por SIGNIFICADO
  (embeddings). Sem modelo de embeddings instalado, funciona só por palavras.
- Usa as mesmas exclusões da oficina: nada de segredos, pastas geradas ou arquivos gerados.
- Documentos (PDF, .docx, .xlsx, .csv) também entram: o texto é extraído aqui (pypdf para PDF; Word e
  Excel pela biblioteca padrão) e cortado por página ou planilha. PDF escaneado não tem texto e fica de fora.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sqlite3
import time
import unicodedata
from pathlib import Path

import httpx

import oficina
from idioma import N_, trad

PASTA = Path(os.environ.get("OPENJARVIS_HOME") or (Path.home() / ".openjarvis"))
PASTA_RAG = PASTA / "rag"
OLLAMA = "http://127.0.0.1:11434"
MODELO_PADRAO = "qwen3-embedding:0.6b"
LINHAS_TRECHO, SOBREPOSICAO = 50, 10
LOTE = 24
INSTRUCAO_CONSULTA = "Instruct: Given a question about a software project, retrieve the source code that answers it\nQuery: "
RE_INICIO = re.compile(r"^\s*(?:(?:export\s+)?(?:abstract\s+|final\s+|async\s+)?(?:class|interface|enum|function|def|fun)\b|"
                       r"(?:procedure|function|constructor|destructor)\s+\w|[\w<>\[\], ?]+\s+\w+\s*\([^;]*\)\s*(?:async\s*)?\{)", re.I)
_memoria: dict[str, dict] = {}

# Documentos (propostas, memoriais, relatórios de obra...): além do código, o índice lê estes tipos.
EXT_DOCS = {".pdf", ".docx", ".xlsx", ".xlsm", ".csv"}
EXT_NAO_LIDOS = {".doc", ".xls", ".ppt", ".pptx", ".dwg", ".odt", ".ods", ".rtf"}
MAX_DOC = 80_000_000        # bytes por documento
MAX_TEXTO_DOC = 600_000     # caracteres aproveitados de cada documento
MAX_PAGINAS = 800
CARACTERES_TRECHO = 1800
INSTRUCAO_CONSULTA_DOCS = "Instruct: Given a question, retrieve the passages of the documents that answer it\nQuery: "


def _sem_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower())
                   if unicodedata.category(c) != "Mn")


def _nome_arquivo(projeto: dict) -> Path:
    return PASTA_RAG / (re.sub(r"[^a-z0-9]+", "-", _sem_acentos(projeto["nome"])).strip("-") + ".sqlite")


def _config() -> dict:
    try:
        return json.loads((PASTA / "rag.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def modelo_embeddings() -> str:
    """O modelo de embeddings a usar, se estiver instalado no Ollama; senão "" (só palavras)."""
    desejado = _config().get("modelo_embeddings", MODELO_PADRAO)
    if not desejado:
        return ""
    try:
        nomes = [m.get("name", "") for m in httpx.get(OLLAMA + "/api/tags", timeout=4, trust_env=False).json().get("models", [])]
    except (httpx.HTTPError, ValueError):
        return ""
    return desejado if desejado in nomes or desejado + ":latest" in nomes else ""


def _embutir(textos: list[str], modelo: str, gpu: bool = False):
    """Vetores dos textos. Por omissão no PROCESSADOR: uma consulta é um texto curto e sai em
    fração de segundo, e assim a placa de vídeo (8 GB) fica inteira para o modelo de código.
    Medido: com o modelo de embeddings na placa, 15% do modelo de 9B ia para o processador.
    Só a indexação em massa usa a placa (gpu=True) e descarrega o modelo no fim."""
    import numpy as np

    corpo = {"model": modelo, "input": textos, "truncate": True, "keep_alive": "30m"}
    if not gpu:
        corpo["options"] = {"num_gpu": 0}
    r = httpx.post(OLLAMA + "/api/embed", json=corpo, timeout=600, trust_env=False)
    r.raise_for_status()
    v = np.asarray(r.json()["embeddings"], dtype="float32")
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)


# ---- cortar em trechos -------------------------------------------------------------
def cortar(texto: str) -> list[tuple[int, int, str]]:
    """[(linha inicial, linha final, texto)] com trechos de ~50 linhas, começando em declarações."""
    linhas = texto.split("\n")
    if len(linhas) <= LINHAS_TRECHO + 15:
        return [(1, len(linhas), texto)] if texto.strip() else []
    trechos, ini = [], 0
    while ini < len(linhas):
        fim = min(len(linhas), ini + LINHAS_TRECHO)
        if fim < len(linhas):
            # estica até a próxima declaração (no máximo 20 linhas), para não partir uma função curta
            for j in range(fim, min(len(linhas), fim + 20)):
                if RE_INICIO.match(linhas[j]):
                    fim = j
                    break
        bloco = "\n".join(linhas[ini:fim])
        if bloco.strip():
            trechos.append((ini + 1, fim, bloco))
        if fim >= len(linhas):
            break
        ini = max(ini + 1, fim - SOBREPOSICAO)
    return trechos


# ---- documentos ----------------------------------------------------------------------
def e_documento(rel: str) -> bool:
    return Path(rel).suffix.lower() in EXT_DOCS


def local(t: dict) -> str:
    """Onde fica o trecho, para mostrar: linhas (código), página (PDF) ou planilha (Excel)."""
    ext = Path(t["rel"]).suffix.lower()
    if ext == ".pdf":
        return trad("página {n}", n=t["ini"])
    if ext in (".xlsx", ".xlsm"):
        return trad("planilha {n}", n=t["ini"])
    if ext in EXT_DOCS:
        return trad("parte {n}", n=t["ini"])
    return trad("linhas {ini}–{fim}", ini=t["ini"], fim=t["fim"])


def documentos_do_projeto(raiz: Path) -> tuple[list[Path], int]:
    """(documentos legíveis, quantos arquivos de escritório ficaram de fora por tipo ou tamanho)."""
    achados, fora = [], 0
    for pasta, subpastas, nomes in os.walk(raiz):
        subpastas[:] = [s for s in subpastas if s.lower() not in oficina.IGNORAR_PASTAS and not s.startswith(".")]
        for nome in nomes:
            caminho = Path(pasta) / nome
            ext = caminho.suffix.lower()
            if nome.startswith("~$") or oficina.SEGREDOS.search(str(caminho)):
                continue
            if ext in EXT_NAO_LIDOS:
                fora += 1
                continue
            if ext not in EXT_DOCS:
                continue
            try:
                if caminho.stat().st_size > MAX_DOC:
                    fora += 1
                    continue
            except OSError:
                continue
            achados.append(caminho)
            if len(achados) >= oficina.MAX_ARQUIVOS_PROJETO:
                return achados, fora
    return achados, fora


def _sem_prefixo(marca: str) -> str:
    return marca.rsplit("}", 1)[-1]


def _ler_docx(caminho: Path) -> list[tuple[int, str]]:
    import zipfile
    import xml.etree.ElementTree as ET

    with zipfile.ZipFile(caminho) as z:
        raiz = ET.fromstring(z.read("word/document.xml"))
    paragrafos = []
    for p in raiz.iter():
        if _sem_prefixo(p.tag) != "p":
            continue
        texto = "".join((n.text or "") if _sem_prefixo(n.tag) == "t" else ("\t" if _sem_prefixo(n.tag) == "tab" else "")
                        for n in p.iter())
        if texto.strip():
            paragrafos.append(texto.strip())
    return [(1, "\n".join(paragrafos))]


def _ler_xlsx(caminho: Path) -> list[tuple[int, str]]:
    import zipfile
    import xml.etree.ElementTree as ET

    partes = []
    with zipfile.ZipFile(caminho) as z:
        nomes = z.namelist()
        frases: list[str] = []
        if "xl/sharedStrings.xml" in nomes:
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")):
                frases.append("".join(n.text or "" for n in si.iter() if _sem_prefixo(n.tag) == "t"))
        titulos = []
        if "xl/workbook.xml" in nomes:
            titulos = [n.get("name", "") for n in ET.fromstring(z.read("xl/workbook.xml")).iter()
                       if _sem_prefixo(n.tag) == "sheet"]
        folhas = sorted((n for n in nomes if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)),
                        key=lambda n: int(re.search(r"\d+", n.rsplit("/", 1)[1]).group()))
        for numero, nome in enumerate(folhas, 1):
            linhas, usados = [], 0
            for linha in ET.fromstring(z.read(nome)).iter():
                if _sem_prefixo(linha.tag) != "row":
                    continue
                celulas = []
                for c in linha:
                    valor = next((n.text or "" for n in c if _sem_prefixo(n.tag) == "v"), None)
                    if c.get("t") == "s" and valor is not None:
                        try:
                            valor = frases[int(valor)]
                        except (ValueError, IndexError):
                            valor = ""
                    elif valor is None:
                        valor = "".join(n.text or "" for n in c.iter() if _sem_prefixo(n.tag) == "t")
                    if valor.strip():
                        celulas.append(valor.strip())
                if celulas:
                    linhas.append(" | ".join(celulas))
                    usados += len(linhas[-1])
                    if usados > MAX_TEXTO_DOC:
                        break
            if linhas:
                # o nome vem pela ordem do workbook; com planilhas reordenadas pode não bater, por isso o número manda.
                # "Planilha:" fica em português nos dois idiomas: é texto guardado no índice, não mensagem.
                titulo = titulos[numero - 1] if len(titulos) == len(folhas) else ""
                partes.append((numero, (f"Planilha: {titulo}\n" if titulo else "") + "\n".join(linhas)))
    return partes


def _ler_pdf(caminho: Path) -> list[tuple[int, str]]:
    from pypdf import PdfReader

    leitor = PdfReader(str(caminho), strict=False)
    if leitor.is_encrypted:
        # Muitos PDFs oficiais vêm só com restrição de edição e abrem sem senha em qualquer leitor.
        # Se pedir senha de verdade, fica de fora.
        try:
            if not leitor.decrypt(""):
                return []
        except Exception:  # noqa: BLE001
            return []
    partes = []
    for numero, pagina in enumerate(leitor.pages, 1):
        if numero > MAX_PAGINAS:
            break
        try:
            texto = pagina.extract_text() or ""
        except Exception:  # noqa: BLE001 - uma página ruim não derruba o documento
            texto = ""
        if texto.strip():
            partes.append((numero, texto))
    return partes


def ler_documento(caminho: Path) -> list[tuple[int, str]]:
    """[(parte, texto)]: página do PDF, planilha do Excel ou 1. Vazio quando não há texto (PDF escaneado)."""
    ext = caminho.suffix.lower()
    try:
        if ext == ".pdf":
            partes = _ler_pdf(caminho)
        elif ext == ".docx":
            partes = _ler_docx(caminho)
        elif ext in (".xlsx", ".xlsm"):
            partes = _ler_xlsx(caminho)
        else:
            partes = [(1, oficina.ler_texto(caminho)[0])]
    except Exception:  # noqa: BLE001 - arquivo corrompido ou num formato inesperado: fica de fora
        return []
    saida, usados = [], 0
    for parte, texto in partes:
        texto = re.sub(r"[ \t]+", " ", texto.replace("\x00", "")).strip()
        if not texto or usados >= MAX_TEXTO_DOC:
            continue
        saida.append((parte, texto[:MAX_TEXTO_DOC - usados]))
        usados += len(saida[-1][1])
    return saida


def cortar_documento(partes: list[tuple[int, str]]) -> list[tuple[int, int, str]]:
    """Trechos de ~1800 caracteres, cortados em fim de linha, com a última linha repetida no seguinte."""
    trechos = []
    for parte, texto in partes:
        atual, tamanho = [], 0
        for linha in texto.split("\n"):
            while len(linha) > CARACTERES_TRECHO:  # linha gigante (PDF sem quebras)
                corte = linha.rfind(" ", 0, CARACTERES_TRECHO)
                corte = corte if corte > 200 else CARACTERES_TRECHO
                if atual:
                    trechos.append((parte, parte, "\n".join(atual)))
                    atual, tamanho = [], 0
                trechos.append((parte, parte, linha[:corte]))
                linha = linha[corte:].strip()
            if tamanho + len(linha) > CARACTERES_TRECHO and atual:
                trechos.append((parte, parte, "\n".join(atual)))
                atual = atual[-1:] if len(atual[-1]) < 300 else []
                tamanho = sum(len(a) for a in atual)
            atual.append(linha)
            tamanho += len(linha) + 1
        if "".join(atual).strip():
            trechos.append((parte, parte, "\n".join(atual)))
    return trechos


def _tokens(texto: str) -> list[str]:
    """Palavras para a busca: separa camelCase e snake_case, tira acentos, guarda também o nome inteiro."""
    saida = []
    for bruto in re.findall(r"[A-Za-zÀ-ÿ_][A-Za-zÀ-ÿ0-9_]{1,}", texto):
        inteiro = _sem_acentos(bruto)
        partes = [p for p in re.split(r"_|(?<=[a-zà-ÿ0-9])(?=[A-Z])", bruto) if len(p) > 1]
        saida.append(inteiro)
        if len(partes) > 1:
            saida.extend(_sem_acentos(p) for p in partes)
    return saida


# ---- indexar ------------------------------------------------------------------------
def _sha_arquivo(caminho: Path) -> str:
    h = hashlib.sha256()
    with caminho.open("rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def _abrir(projeto: dict) -> sqlite3.Connection:
    PASTA_RAG.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(_nome_arquivo(projeto))
    db.executescript("""
        CREATE TABLE IF NOT EXISTS arquivos (rel TEXT PRIMARY KEY, hash TEXT);
        CREATE TABLE IF NOT EXISTS trechos (id INTEGER PRIMARY KEY, rel TEXT, ini INTEGER, fim INTEGER,
                                            texto TEXT, modelo TEXT, vetor BLOB);
        CREATE INDEX IF NOT EXISTS trechos_rel ON trechos(rel);
        CREATE TABLE IF NOT EXISTS meta (chave TEXT PRIMARY KEY, valor TEXT);""")
    return db


def indexar(projeto: dict, avisar=None) -> dict:
    """Atualiza o índice do projeto: só reprocessa arquivos novos ou alterados."""
    inicio = time.time()
    raiz = Path(projeto["caminho"])
    modelo = modelo_embeddings()
    db = _abrir(projeto)
    antigos = dict(db.execute("SELECT rel, hash FROM arquivos"))
    atuais, mudados = {}, []
    for caminho in oficina.arquivos_do_projeto(raiz):
        if caminho.suffix.lower() in (".json", ".xml", ".txt", ".lock") and caminho.stat().st_size > 60_000:
            continue  # dados grandes não são código
        rel = caminho.relative_to(raiz).as_posix()
        try:
            texto = oficina.ler_texto(caminho)[0]
        except OSError:
            continue
        h = hashlib.sha256(texto.encode("utf-8", "replace")).hexdigest()
        atuais[rel] = h
        if antigos.get(rel) != h:
            mudados.append((rel, h, texto))
    # Documentos: a marca é tamanho + data (ler um PDF inteiro só para ver se mudou sairia caro).
    docs, fora = documentos_do_projeto(raiz)
    docs_mudados = []
    for caminho in docs:
        rel = caminho.relative_to(raiz).as_posix()
        try:
            st = caminho.stat()
        except OSError:
            continue
        # Marca: tamanho + data (comparação rápida) + sha256 do conteúdo. O sha deixa o índice valer em
        # outro PC ou outra pasta, onde a data muda mas o arquivo é o mesmo.
        rapida = f"doc:{st.st_size}:{st.st_mtime_ns}"
        antiga = antigos.get(rel) or ""
        partes = antiga.split(":")
        sha_antigo = partes[3] if len(partes) == 4 else ""
        if antiga.startswith(rapida + ":") and sha_antigo:
            atuais[rel] = antiga          # nada mudou
            continue
        try:
            sha = _sha_arquivo(caminho)
        except OSError:
            continue
        h = f"{rapida}:{sha}"
        atuais[rel] = h
        mesmo = (antiga == rapida) or (sha_antigo == sha and partes[1:2] == [str(st.st_size)])
        if mesmo:
            # índice antigo (sem sha) ou arquivo idêntico com outra data: só atualiza a marca
            db.execute("UPDATE arquivos SET hash = ? WHERE rel = ?", (h, rel))
        else:
            docs_mudados.append((rel, h, caminho))
    for rel in set(antigos) - set(atuais):
        db.execute("DELETE FROM trechos WHERE rel = ?", (rel,))
        db.execute("DELETE FROM arquivos WHERE rel = ?", (rel,))
    for n, (rel, h, caminho) in enumerate(docs_mudados, 1):
        if avisar:
            avisar(trad("Lendo documentos ({n} de {total}): {nome}", n=n, total=len(docs_mudados),
                        nome=caminho.name[:50]))
        db.execute("DELETE FROM trechos WHERE rel = ?", (rel,))
        for ini, fim, bloco in cortar_documento(ler_documento(caminho)):
            db.execute("INSERT INTO trechos (rel, ini, fim, texto, modelo, vetor) VALUES (?,?,?,?,'',NULL)",
                       (rel, ini, fim, bloco))
        db.execute("INSERT OR REPLACE INTO arquivos (rel, hash) VALUES (?, ?)", (rel, h))
        if n % 20 == 0:
            db.commit()
    sem_texto = sorted(r[0] for r in db.execute(
        "SELECT rel FROM arquivos WHERE hash LIKE 'doc:%' AND rel NOT IN (SELECT DISTINCT rel FROM trechos)"))
    db.execute("INSERT OR REPLACE INTO meta VALUES ('sem_texto', ?)", (json.dumps(sem_texto, ensure_ascii=False),))
    db.execute("INSERT OR REPLACE INTO meta VALUES ('fora', ?)", (str(fora),))
    for rel, h, texto in mudados:
        db.execute("DELETE FROM trechos WHERE rel = ?", (rel,))
        for ini, fim, bloco in cortar(texto):
            db.execute("INSERT INTO trechos (rel, ini, fim, texto, modelo, vetor) VALUES (?,?,?,?,'',NULL)",
                       (rel, ini, fim, bloco))
        db.execute("INSERT OR REPLACE INTO arquivos (rel, hash) VALUES (?, ?)", (rel, h))
    db.commit()
    vetores, erro = 0, ""
    if modelo:
        pendentes = db.execute("SELECT id, rel, texto FROM trechos WHERE vetor IS NULL OR modelo != ?", (modelo,)).fetchall()
        em_massa = len(pendentes) > 60  # muita coisa: vale usar a placa de vídeo e descarregar no fim
        for i in range(0, len(pendentes), LOTE):
            lote = pendentes[i:i + LOTE]
            if avisar:
                avisar(trad("Calculando vetores ({feitos} de {total})", feitos=i + len(lote), total=len(pendentes)))
            try:
                v = _embutir([f"{rel}\n{texto}"[:6000] for _, rel, texto in lote], modelo, gpu=em_massa)
            except (httpx.HTTPError, KeyError, ValueError) as exc:
                erro = type(exc).__name__
                break
            for (ident, _, _), vetor in zip(lote, v):
                db.execute("UPDATE trechos SET vetor = ?, modelo = ? WHERE id = ?", (vetor.tobytes(), modelo, ident))
            vetores += len(lote)
            db.commit()
        if em_massa:
            try:  # libera a placa de vídeo: a próxima consulta recarrega o modelo no processador
                httpx.post(OLLAMA + "/api/embed", json={"model": modelo, "input": [], "keep_alive": 0},
                           timeout=30, trust_env=False)
            except httpx.HTTPError:
                pass
    total = db.execute("SELECT COUNT(*) FROM trechos").fetchone()[0]
    com_vetor = db.execute("SELECT COUNT(*) FROM trechos WHERE vetor IS NOT NULL").fetchone()[0]
    db.execute("INSERT OR REPLACE INTO meta VALUES ('indexado', ?)", (time.strftime("%Y-%m-%d %H:%M"),))
    db.commit()
    db.close()
    _memoria.pop(projeto["nome"], None)
    return {"arquivos": len(atuais), "mudados": len(mudados) + len(docs_mudados), "trechos": total, "com_vetor": com_vetor,
            "documentos": len(docs), "sem_texto": sem_texto, "fora": fora,
            "novos_vetores": vetores, "modelo": modelo, "erro": erro, "segundos": round(time.time() - inicio, 1)}


def existe(projeto: dict) -> bool:
    return _nome_arquivo(projeto).exists()


# ---- buscar -------------------------------------------------------------------------
def _carregar(projeto: dict) -> dict:
    import numpy as np

    arquivo = _nome_arquivo(projeto)
    marca = arquivo.stat().st_mtime
    guardado = _memoria.get(projeto["nome"])
    if guardado and guardado["marca"] == marca:
        return guardado
    db = sqlite3.connect(arquivo)
    linhas = db.execute("SELECT id, rel, ini, fim, texto, modelo, vetor FROM trechos").fetchall()
    db.close()
    trechos = [{"rel": r[1], "ini": r[2], "fim": r[3], "texto": r[4]} for r in linhas]
    toks = [_tokens(t["rel"] + " " + t["rel"] + " " + t["texto"]) for t in trechos]
    freq_doc: dict[str, int] = {}
    for lista in toks:
        for termo in set(lista):
            freq_doc[termo] = freq_doc.get(termo, 0) + 1
    modelos = {r[5] for r in linhas if r[6] is not None}
    matriz, modelo = None, ""
    if len(modelos) == 1 and all(r[6] is not None for r in linhas) and linhas:
        modelo = modelos.pop()
        matriz = np.frombuffer(b"".join(r[6] for r in linhas), dtype="float32").reshape(len(linhas), -1)
    guardado = {"marca": marca, "trechos": trechos, "toks": toks, "freq_doc": freq_doc,
                "media": (sum(len(t) for t in toks) / max(1, len(toks))), "matriz": matriz, "modelo": modelo,
                "docs": sum(e_documento(t["rel"]) for t in trechos) * 2 > len(trechos)}
    _memoria[projeto["nome"]] = guardado
    return guardado


def _instrucao(dados: dict) -> str:
    return INSTRUCAO_CONSULTA_DOCS if dados.get("docs") else INSTRUCAO_CONSULTA


def principalmente_documentos(projeto: dict) -> bool:
    return existe(projeto) and bool(_carregar(projeto).get("docs"))


def _bm25(dados: dict, consulta: str) -> list[float]:
    termos = set(_tokens(consulta)) - oficina.PALAVRAS_VAZIAS
    n = len(dados["trechos"])
    notas = [0.0] * n
    for termo in termos:
        df = dados["freq_doc"].get(termo, 0)
        if not df:
            continue
        idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
        for i, lista in enumerate(dados["toks"]):
            f = lista.count(termo)
            if f:
                notas[i] += idf * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * len(lista) / dados["media"]))
    return notas


def notas_por_trecho(projeto: dict, consulta: str) -> tuple[list[dict], list[float], list[float] | None]:
    """(trechos, nota por palavras, nota por significado ou None) para TODOS os trechos do projeto."""
    dados = _carregar(projeto)
    palavras = _bm25(dados, consulta)
    significado = None
    if dados["matriz"] is not None and modelo_embeddings() == dados["modelo"]:
        try:
            q = _embutir([_instrucao(dados) + consulta], dados["modelo"])[0]
            significado = [float(x) for x in (dados["matriz"] @ q)]
        except (httpx.HTTPError, KeyError, ValueError):
            significado = None
    return dados["trechos"], palavras, significado


def buscar(projeto: dict, consulta: str, quantos: int = 6, modo: str = "auto") -> list[dict]:
    """Os trechos mais relevantes. modo: "auto" (palavras + significado, se houver), "palavras", "significado"."""
    if not existe(projeto):
        return []
    dados = _carregar(projeto)
    n = len(dados["trechos"])
    if not n:
        return []
    notas_p = _bm25(dados, consulta) if modo != "significado" else [0.0] * n
    ordem_p = sorted(range(n), key=lambda i: -notas_p[i]) if modo != "significado" else []
    ordem_s: list[int] = []
    if modo != "palavras" and dados["matriz"] is not None and modelo_embeddings() == dados["modelo"]:
        try:
            q = _embutir([_instrucao(dados) + consulta], dados["modelo"])[0]
            ordem_s = list((-(dados["matriz"] @ q)).argsort())
        except (httpx.HTTPError, KeyError, ValueError):
            ordem_s = []
    pontos: dict[int, float] = {}
    for ordem, peso in ((ordem_p, 1.0), (ordem_s, 1.3)):  # fusão das duas classificações (RRF)
        for posicao, i in enumerate(ordem[:60]):
            if ordem is ordem_p and notas_p[i] <= 0:
                break
            pontos[int(i)] = pontos.get(int(i), 0.0) + peso / (60 + posicao)
    melhores = sorted(pontos, key=lambda i: -pontos[i])
    saida, por_arquivo = [], {}
    for i in melhores:
        t = dados["trechos"][i]
        por_arquivo[t["rel"]] = por_arquivo.get(t["rel"], 0) + 1
        if por_arquivo[t["rel"]] > 2:
            continue  # no máximo 2 trechos do mesmo arquivo, para dar variedade
        saida.append({**t, "nota": round(pontos[i], 4)})
        if len(saida) >= quantos:
            break
    return saida


INSTRUCAO_TERMOS = N_(
    "Você ajuda a procurar código num projeto. O usuário descreve, em português e sem termos técnicos, uma "
    "alteração que quer. Escreva de 8 a 12 termos de busca que provavelmente aparecem no trecho de código a "
    "alterar: nomes prováveis de classes, funções, constantes e arquivos, em inglês e em português (por exemplo, "
    "para \"digital\" pense em biometric, fingerprint, biometria; para \"rota\" pense em route, router, path). "
    "Responda SOMENTE com os termos, separados por espaço, sem explicação."
)


def expandir(pedido: str, modelo: str, ctx: int = 16384) -> str:
    """Termos de código prováveis para um pedido em linguagem comum (para a busca achar o trecho)."""
    try:
        r = httpx.post(OLLAMA + "/api/chat", timeout=60, trust_env=False, json={
            "model": modelo, "stream": False, "think": False,
            "options": {"temperature": 0, "num_ctx": ctx, "num_predict": 80},
            "messages": [{"role": "system", "content": trad(INSTRUCAO_TERMOS)}, {"role": "user", "content": pedido}]})
        texto = r.json()["message"]["content"]
    except (httpx.HTTPError, KeyError, ValueError):
        return ""
    termos = [t for t in re.findall(r"[A-Za-zÀ-ÿ_][\w.]{2,40}", texto) if _sem_acentos(t) not in oficina.PALAVRAS_VAZIAS]
    return " ".join(dict.fromkeys(termos[:14]))


def candidatos_para_edicao(projeto: dict, pedido: str, modo: str = "fusao", maximo: int = 3,
                           termos: str = "") -> list[dict]:
    """Os arquivos (e as linhas) que o programador deve receber para fazer a alteração.

    modo "palavras": só a busca antiga, por palavras do pedido.
    modo "anexo":    a busca antiga, com os achados do índice anexados no fim (versão anterior).
    modo "fusao":    as duas classificações são fundidas; os trechos achados pelo índice têm
                     prioridade na hora de escolher o que cabe no contexto."""
    raiz = Path(projeto["caminho"])
    por_palavras = oficina.localizar(raiz, pedido, maximo=6 if modo == "fusao" else maximo)
    if modo == "palavras" or not existe(projeto):
        return por_palavras[:maximo]
    consulta = pedido + ("\nTermos prováveis no código: " + termos if termos else "")
    achados = buscar(projeto, consulta, 5 if modo == "anexo" else 8)
    if modo == "anexo":
        candidatos = por_palavras[:maximo]
        for t in achados:
            meio = [max(0, t["ini"] - 1 + k) for k in (8, 28)]
            atual = next((c for c in candidatos if c["rel"] == t["rel"]), None)
            if atual is not None:
                atual["linhas"] = sorted(set(atual["linhas"]) | set(meio))
            elif len(candidatos) < maximo and (raiz / t["rel"]).is_file():
                candidatos.append({"rel": t["rel"], "caminho": raiz / t["rel"], "linhas": meio, "pontos": 1.0, "total": 0})
        return candidatos
    quer_teste = bool(re.search(r"\btestes?\b", _sem_acentos(pedido)))
    fichas: dict[str, dict] = {}
    for posicao, c in enumerate(por_palavras):
        f = fichas.setdefault(c["rel"], {"rel": c["rel"], "caminho": c["caminho"], "linhas": [], "prioritarias": [],
                                         "nota": 0.0, "total": c.get("total", 0)})
        f["linhas"] = list(c["linhas"])
        f["nota"] += (4.0 if c["pontos"] >= 50 else 1.0) / (10 + posicao)   # arquivo citado pelo nome pesa muito
    for posicao, t in enumerate(achados):
        if not (raiz / t["rel"]).is_file():
            continue
        f = fichas.setdefault(t["rel"], {"rel": t["rel"], "caminho": raiz / t["rel"], "linhas": [], "prioritarias": [],
                                         "nota": 0.0, "total": 0})
        f["nota"] += 1.4 / (10 + posicao)
        meio = (t["ini"] + t["fim"]) // 2 - 1
        f["prioritarias"] += [meio] if t["fim"] - t["ini"] <= 2 * oficina.JANELA else [t["ini"] - 1 + 30, t["fim"] - 1 - 30]
    for f in fichas.values():
        if not quer_teste and re.search(r"(^|/)tests?/|_test\.\w+$|\.test\.\w+$|\.spec\.\w+$", f["rel"]):
            f["nota"] *= 0.35   # arquivo de teste raramente é o alvo de uma alteração
        if f["rel"].lower().endswith((".md", ".json", ".arb", ".yaml", ".yml", ".txt", ".asc", ".adoc")):
            f["nota"] *= 0.6
    ordenados = sorted(fichas.values(), key=lambda f: -f["nota"])[:maximo]
    # Dentro de cada arquivo escolhido, TODOS os trechos são ordenados pela relevância para o
    # pedido; o contexto é preenchido nessa ordem. (Antes só entrava o trecho que tinha aparecido
    # na busca geral, e a linha certa podia estar noutro trecho do mesmo arquivo.)
    try:
        trechos, palavras, significado = notas_por_trecho(projeto, consulta)
        teto_p = max(palavras) or 1.0
        for f in ordenados:
            do_arquivo = [i for i, t in enumerate(trechos) if t["rel"] == f["rel"]]
            do_arquivo.sort(key=lambda i: -((significado[i] if significado else 0.0) + 0.25 * palavras[i] / teto_p))
            f["prioritarias"] = [(trechos[i]["ini"] + trechos[i]["fim"]) // 2 - 1 for i in do_arquivo]
    except Exception:  # noqa: BLE001
        pass
    return [{"rel": f["rel"], "caminho": f["caminho"], "linhas": f["linhas"], "prioritarias": f["prioritarias"],
             "pontos": f["nota"], "total": f["total"]} for f in ordenados]


def estado(projeto: dict) -> str:
    if not existe(projeto):
        return trad("O projeto **{nome}** ainda não foi indexado. Use `/indexar`.", nome=projeto["nome"])
    db = sqlite3.connect(_nome_arquivo(projeto))
    arquivos = db.execute("SELECT COUNT(*) FROM arquivos").fetchone()[0]
    trechos = db.execute("SELECT COUNT(*) FROM trechos").fetchone()[0]
    com_vetor = db.execute("SELECT COUNT(*) FROM trechos WHERE vetor IS NOT NULL").fetchone()[0]
    quando = (db.execute("SELECT valor FROM meta WHERE chave = 'indexado'").fetchone() or ["?"])[0]
    documentos = db.execute("SELECT COUNT(*) FROM arquivos WHERE hash LIKE 'doc:%'").fetchone()[0]
    try:
        sem_texto = json.loads((db.execute("SELECT valor FROM meta WHERE chave = 'sem_texto'").fetchone() or ["[]"])[0])
    except ValueError:
        sem_texto = []
    db.close()
    tipo = (trad("palavras + significado") if trechos and com_vetor == trechos else
            trad("só palavras (falta o modelo de embeddings ou falta reindexar)"))
    return (trad("Índice de **{nome}**: {arquivos} arquivos ({documentos} documentos), {trechos} trechos, "
                 "busca por {tipo}. Atualizado em {quando}.", nome=projeto["nome"], arquivos=arquivos,
                 documentos=documentos, trechos=trechos, tipo=tipo, quando=quando)
            + _aviso_documentos(sem_texto, 0))


def _aviso_documentos(sem_texto: list[str], fora: int) -> str:
    aviso = ""
    if sem_texto:
        nomes = ", ".join(f"`{n}`" for n in sem_texto[:8]) + (trad(" e outros") if len(sem_texto) > 8 else "")
        aviso += trad("\n\n{n} documento(s) sem texto legível (PDF escaneado, protegido ou vazio) "
                      "ficaram de fora: {nomes}.", n=len(sem_texto), nomes=nomes)
    if fora:
        aviso += trad("\n\n{fora} arquivo(s) de tipos que não leio (.doc, .xls, .ppt, .dwg...) ou grandes demais "
                      "não entraram. Salve como .docx, .xlsx ou PDF para eu ler.", fora=fora)
    return aviso


def resumo_da_indexacao(projeto: dict, r: dict) -> str:
    tipo = (trad("com vetores de significado ({modelo})", modelo=r["modelo"])
            if r["modelo"] and r["com_vetor"] == r["trechos"]
            else trad("só por palavras (o modelo de embeddings não está instalado no Ollama)"))
    aviso = (trad("\n\nO cálculo dos vetores parou no meio ({erro}); rode `/indexar` de novo.", erro=r["erro"])
             if r["erro"] else "")
    return (trad("Índice de **{nome}** atualizado em {segundos} s: {arquivos} arquivos, dos quais "
                 "{documentos} documentos ({mudados} novos ou alterados), {trechos} trechos, {tipo}.",
                 nome=projeto["nome"], segundos=r["segundos"], arquivos=r["arquivos"],
                 documentos=r.get("documentos", 0), mudados=r["mudados"], trechos=r["trechos"], tipo=tipo)
            + aviso + _aviso_documentos(r.get("sem_texto", []), r.get("fora", 0)))


def pedido_com_motor(pedido: str) -> tuple[str, str] | None:
    """("indexar", "") ou ("explicar", pergunta) para os comandos tratados no Motor."""
    m = re.match(r"^\s*/(indexar|explicar|consultar)\b\s*(.*)$", pedido.strip(), re.I | re.S)
    if not m or (m.group(1).lower() != "indexar" and not m.group(2).strip()):
        return None
    return ("indexar" if m.group(1).lower() == "indexar" else "explicar"), m.group(2).strip()


# ---- comandos sem modelo ---------------------------------------------------------------
AJUDA = N_(
    "**Busca no código e nos documentos (RAG)**\n\n"
    "- `/indexar` — lê o projeto ativo (código, PDF, Word .docx, Excel .xlsx, CSV) e monta ou atualiza o índice. "
    "Rode de novo quando os arquivos mudarem.\n"
    "- `/buscar onde ficam as rotas do app` — mostra os trechos mais parecidos, com arquivo e linhas.\n"
    "- `/explicar como o áudio do devocional é tocado?` — eu leio os trechos achados e respondo, citando os arquivos.\n"
    "- `/consultar qual o prazo de entrega no contrato do projeto X?` — o mesmo, para pastas de documentos.\n"
    "- `/indice` — situação do índice do projeto ativo.\n\n"
    "O índice fica só no seu PC. O `/codar` também passa a usá-lo para achar os arquivos certos."
)


def comando(pedido: str, canal: str = "pc") -> str | None:
    s = pedido.strip()
    baixo = _sem_acentos(s)
    if baixo in ("/rag", "/buscar", "/explicar", "/consultar"):
        return trad(AJUDA)
    if not re.match(r"^/(indice|buscar)\b", baixo):
        return None  # /indexar e /explicar demoram ou usam o modelo: são tratados no Motor
    projeto = oficina.projeto_ativo()
    if projeto is None:
        return trad("Não há projeto ativo. Veja `/projetos`.")
    if baixo == "/indice":
        return estado(projeto)
    consulta = s.split(None, 1)[1].strip() if len(s.split(None, 1)) > 1 else ""
    if not existe(projeto):
        return trad("O projeto **{nome}** ainda não foi indexado. Use `/indexar` primeiro.", nome=projeto["nome"])
    achados = buscar(projeto, consulta)
    if not achados:
        return trad("Não achei nada parecido no índice. Tente outras palavras, ou rode `/indexar` se o código mudou.")
    linhas = [trad("**Trechos mais parecidos em {nome}**", nome=projeto["nome"]), ""]
    for n, t in enumerate(achados, 1):
        amostra = next((l.strip() for l in t["texto"].split("\n") if len(l.strip()) > 12 and not l.strip().startswith(("//", "#", "{", "*"))), "")
        linhas.append(f"{n}. `{t['rel']}` {local(t)}\n   `{amostra[:110]}`")
    return "\n".join(linhas) + trad("\n\nPara uma resposta com base neles: `/consultar <pergunta>`.")
