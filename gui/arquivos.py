"""Criação de arquivos pelo LaLa: /salvar (grava os blocos de código da última resposta) e /zip.

Tudo o que é criado vai para ~/.openjarvis/saida. Nada é executado e nada existente é sobrescrito.
O /zip só lê pastas dentro das raízes autorizadas (as mesmas dos projetos) ou da própria saída, e
deixa de fora segredos e pastas geradas.
"""
from __future__ import annotations

import fnmatch
import os
import re
import zipfile
from datetime import datetime
from pathlib import Path

import idioma
from idioma import N_, trad

PASTA = Path(os.environ.get("OPENJARVIS_HOME") or (Path.home() / ".openjarvis"))
SAIDA = PASTA / "saida"

EXT_POR_LINGUAGEM = {
    "dart": "dart", "python": "py", "py": "py", "javascript": "js", "js": "js", "typescript": "ts", "ts": "ts",
    "json": "json", "yaml": "yaml", "yml": "yaml", "html": "html", "css": "css", "sql": "sql", "xml": "xml",
    "powershell": "ps1", "ps1": "ps1", "pwsh": "ps1", "bat": "cmd", "batch": "cmd", "cmd": "cmd", "sh": "sh",
    "bash": "sh", "iss": "iss", "inno": "iss", "innosetup": "iss", "pascal": "pas", "delphi": "pas", "ini": "ini",
    "toml": "toml", "markdown": "md", "md": "md", "csv": "csv", "kotlin": "kt", "java": "java", "c": "c",
    "cpp": "cpp", "csharp": "cs", "cs": "cs", "go": "go", "rust": "rs", "php": "php", "nsis": "nsi", "text": "txt",
    "txt": "txt", "dockerfile": "Dockerfile", "gradle": "gradle",
}
PASTAS_FORA = {".git", ".svn", ".hg", "node_modules", ".venv", "venv", "__pycache__", ".dart_tool", ".gradle",
               ".idea", ".vs", "__history", "__recovery", ".pytest_cache", ".ruff_cache"}
SEGREDOS = [".env", ".env.*", "*.pem", "*.key", "*.pfx", "*.p12", "*.jks", "*.keystore", "id_rsa*", "id_ed25519*",
            "*token*.txt", "*chave*.txt", "*senha*", "*secret*", "*password*", "key.properties", "local.properties",
            "google-services.json", "*.kdbx"]
MAX_ARQUIVOS = 20000
MAX_BYTES = 1024 * 1024 * 1024
MAX_TEXTO = 2 * 1024 * 1024

RE_CERCA = re.compile(r"^[ \t]*```([\w+#.-]*)[ \t]*\n(.*?)^[ \t]*```[ \t]*$", re.S | re.M)
RE_NOME_ARQ = re.compile(r"([\w\-./\\ ]{0,150}?[\w\-]+\.[A-Za-z][A-Za-z0-9]{0,9}|Dockerfile|Makefile)")


def _raizes() -> list[Path]:
    try:
        import oficina

        lista = [Path(r) for r in oficina._config()["raizes"]]
    except Exception:  # noqa: BLE001
        lista = []
    return lista + [SAIDA]


def _dentro(caminho: Path, raizes: list[Path]) -> bool:
    try:
        real = caminho.resolve()
    except OSError:
        return False
    for raiz in raizes:
        try:
            real.relative_to(raiz.resolve())
            return True
        except (ValueError, OSError):
            continue
    return False


def _prefixo_sem_nome() -> str:
    """Nome dos blocos que vieram sem nome de arquivo: arquivo_N (pt) / file_N (en)."""
    return "file" if idioma.ingles() else "arquivo"


def _segredo(nome: str) -> bool:
    baixo = nome.lower()
    return any(fnmatch.fnmatch(baixo, padrao) for padrao in SEGREDOS)


def _nome_seguro(nome: str) -> str | None:
    """Caminho relativo limpo, ou None se tentar sair da pasta."""
    nome = nome.strip().strip("`*\"' ").replace("\\", "/")
    if not nome or nome.startswith("/") or re.match(r"^[A-Za-z]:", nome):
        return None
    partes = [p.strip() for p in nome.split("/") if p.strip() not in ("", ".")]
    if not partes or any(p == ".." or re.search(r'[<>:"|?*]', p) for p in partes):
        return None
    return "/".join(partes)


def extrair_arquivos(resposta: str) -> list[tuple[str, str]]:
    """Blocos de código da resposta, cada um com o nome do arquivo.

    O nome vem da linha logo acima do bloco (ex.: `lib/main.dart`, **Instalar.ps1**, ### setup.iss) ou de
    um comentário na primeira linha do bloco (// arquivo: x). Sem nome, vira arquivo_N.<extensão>.
    """
    achados: list[tuple[str, str]] = []
    usados: set[str] = set()
    for n, m in enumerate(RE_CERCA.finditer(resposta), 1):
        linguagem, corpo = m.group(1).lower(), m.group(2)
        if not corpo.strip():
            continue
        nome = None
        antes = resposta[: m.start()].rstrip().splitlines()[-1:] or [""]
        # Aceita as formas que o modelo usa: `a.dart`, **a.dart**, ### a.dart, **Arquivo: `a.dart`**, 1. `a.dart`:
        entre_crases = re.findall(r"`([^`\n]+)`", antes[0])
        if len(entre_crases) == 1 and RE_NOME_ARQ.fullmatch(entre_crases[0].strip()):
            linha = entre_crases[0].strip()
        else:
            linha = antes[0].replace("*", "").replace("`", "")
            linha = re.sub(r"^[#>\-\s\d.)]*", "", linha).strip().rstrip(":").strip()
            linha = re.sub(r"^(arquivo|file ?name|file|ficheiro|nome do arquivo)\s*:?\s*", "", linha, flags=re.I).strip("`*: ")
        if RE_NOME_ARQ.fullmatch(linha):
            nome = _nome_seguro(linha)
        if nome is None:
            primeira = corpo.splitlines()[0] if corpo.splitlines() else ""
            c = re.match(r"^\s*(?://|#|;|--|<!--|/\*|rem|::)\s*(?:arquivo|file|ficheiro)\s*:\s*(\S+)", primeira, re.I)
            if c:
                nome = _nome_seguro(c.group(1).rstrip("*/->"))
                if nome:
                    corpo = "\n".join(corpo.splitlines()[1:]).lstrip("\n")
        if nome is None:
            ext = EXT_POR_LINGUAGEM.get(linguagem, "txt")
            nome = ext if ext == "Dockerfile" else f"{_prefixo_sem_nome()}_{n}.{ext}"
        base, k = nome, 2
        while nome.lower() in usados:
            raiz, ponto, ext = base.rpartition(".")
            nome = f"{raiz}_{k}.{ext}" if ponto else f"{base}_{k}"
            k += 1
        usados.add(nome.lower())
        achados.append((nome, corpo if corpo.endswith("\n") else corpo + "\n"))
    return achados


def _fim_de_linha(nome: str, texto: str) -> bytes:
    """Scripts do Windows com CRLF; .ps1 com BOM (o PowerShell 5 lê acentos errado sem ele)."""
    ext = nome.rsplit(".", 1)[-1].lower()
    texto = texto.replace("\r\n", "\n")
    if ext in ("cmd", "bat", "ps1", "iss", "nsi", "ini", "pas", "dpr", "dfm"):
        texto = texto.replace("\n", "\r\n")
    if ext in ("ps1", "iss"):
        return b"\xef\xbb\xbf" + texto.encode("utf-8")
    if ext in ("cmd", "bat"):
        return texto.encode("cp850", errors="replace")
    return texto.encode("utf-8")


def salvar(resposta: str, argumento: str = "") -> tuple[str, Path | None]:
    """Grava os blocos da resposta em saida/<nome>/. Devolve (mensagem, pasta)."""
    arg = argumento.strip()
    quer_zip = bool(re.search(r"(^|\s)zip$", arg, re.I))
    arg = re.sub(r"(^|\s)zip$", "", arg, flags=re.I).strip()
    tudo = bool(re.search(r"(^|\s)(tudo|all)$", arg, re.I))
    arg = re.sub(r"(^|\s)(tudo|all)$", "", arg, flags=re.I).strip()
    arquivos = extrair_arquivos(resposta or "")
    # Com arquivos nomeados na resposta, bloco sem nome costuma ser exemplo de uso (comandos), não arquivo.
    sem_nome = re.compile(re.escape(_prefixo_sem_nome()) + r"_\d+\.")
    com_nome = [a for a in arquivos if not sem_nome.match(a[0])]
    de_fora = 0
    if com_nome and not tudo:
        de_fora = len(arquivos) - len(com_nome)
        arquivos = com_nome
    if not arquivos:
        return (trad("A última resposta não tem bloco de código para salvar. Peça o arquivo de novo "
                     "(com `/skill criar-arquivos` ativa eu já escrevo no formato certo)."), None)
    if sum(len(c) for _, c in arquivos) > MAX_TEXTO:
        return trad("Os blocos somam mais de 2 MB; não gravei."), None
    if arg and len(arquivos) == 1 and "." in arg and _nome_seguro(arg):
        arquivos = [(_nome_seguro(arg), arquivos[0][1])]
        arg = ""
    nome_pasta = re.sub(r"[^\w\-]+", "-", arg).strip("-")[:40] if arg else ""
    prefixo_pasta = "files" if idioma.ingles() else "arquivos"
    pasta = SAIDA / (nome_pasta or f"{prefixo_pasta}-{datetime.now():%Y%m%d-%H%M%S}")
    base_pasta, k = pasta, 2
    while pasta.exists():
        pasta = base_pasta.with_name(f"{base_pasta.name}_{k}")
        k += 1
    linhas = []
    for nome, conteudo in arquivos:
        destino = pasta / nome
        destino.parent.mkdir(parents=True, exist_ok=True)
        dados = _fim_de_linha(nome, conteudo)
        destino.write_bytes(dados)
        linhas.append(f"- `{nome}` ({idioma.numero(len(dados), 0)} bytes)")
    msg = [trad("Gravei {n} arquivo(s) em:\n\n`{pasta}`\n", n=len(arquivos), pasta=pasta), *linhas]
    if any(sem_nome.match(n) for n, _ in arquivos):
        msg.append(trad("\nOs que ficaram como `arquivo_N` vieram sem nome na resposta; renomeie ou peça de novo "
                        "com o nome de cada arquivo na linha acima do bloco."))
    sobras = sorted({n for n, c in arquivos
                     if re.search(r"NOME_DO_|NomeDoApp|programa\.exe|SEU_|TROCAR|caminho[\\/]para[\\/]|"
                                  r"YOUR_|path[\\/]to[\\/]", c)})
    if sobras:
        nomes = ", ".join(f"`{n}`" for n in sobras)
        msg.append(trad("\n**Atenção:** ainda há nome de exemplo para trocar em: {nomes}.", nomes=nomes))
    if de_fora:
        msg.append(trad("\n{de_fora} bloco(s) sem nome de arquivo ficaram de fora (costumam ser exemplos de "
                        "comando). Para gravar todos: `/salvar tudo`.", de_fora=de_fora))
    if quer_zip:
        texto_zip, _ = compactar(pasta)
        msg.append("\n" + texto_zip)
    msg.append(trad("\nNão executei nem testei nada: são arquivos de texto. Confira antes de usar."))
    return "\n".join(msg), pasta


def compactar(origem: Path, destino: Path | None = None) -> tuple[str, Path | None]:
    """Cria um .zip de uma pasta ou arquivo. Devolve (mensagem, caminho do zip)."""
    origem = Path(origem)
    if not origem.exists():
        return trad("Não achei `{origem}`.", origem=origem), None
    if not _dentro(origem, _raizes()):
        raizes = ", ".join(f"`{r}`" for r in _raizes())
        return trad("Só compacto o que está dentro de: {raizes}.", raizes=raizes), None
    SAIDA.mkdir(parents=True, exist_ok=True)
    if destino is None:
        destino = SAIDA / f"{origem.stem if origem.is_file() else origem.name}-{datetime.now():%Y%m%d-%H%M}.zip"
    k = 2
    base = destino
    while destino.exists():
        destino = base.with_name(f"{base.stem}_{k}.zip")
        k += 1
    itens: list[tuple[Path, str]] = []
    fora: list[str] = []
    total = 0
    if origem.is_file():
        if _segredo(origem.name):
            return trad("Esse arquivo parece guardar um segredo (chave, senha, token); não compacto."), None
        itens.append((origem, origem.name))
        total = origem.stat().st_size
    else:
        for atual, pastas, nomes in os.walk(origem):
            saem = [p for p in pastas if p in PASTAS_FORA or p == "build" and (Path(atual) / "pubspec.yaml").exists()]
            for p in saem:
                fora.append(str((Path(atual) / p).relative_to(origem)) + "\\")
            pastas[:] = sorted(p for p in pastas if p not in saem)
            for nome in sorted(nomes):
                caminho = Path(atual) / nome
                rel = caminho.relative_to(origem)
                if _segredo(nome):
                    fora.append(str(rel))
                    continue
                if caminho.resolve() == destino.resolve() or caminho.is_symlink():
                    continue
                try:
                    total += caminho.stat().st_size
                except OSError:
                    continue
                itens.append((caminho, str(Path(origem.name) / rel)))
                if len(itens) > MAX_ARQUIVOS or total > MAX_BYTES:
                    return trad("É grande demais para compactar por aqui (mais de {maximo} arquivos ou 1 GB). "
                                "Compacte uma subpasta.", maximo=MAX_ARQUIVOS), None
    if not itens:
        return trad("Não sobrou nenhum arquivo para compactar."), None
    tmp = destino.with_suffix(".zip.tmp")
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for caminho, nome in itens:
                z.write(caminho, nome.replace("\\", "/"))
        os.replace(tmp, destino)
    except OSError as exc:
        if tmp.exists():
            tmp.unlink()
        return trad("Não consegui criar o zip: {erro}", erro=exc), None
    with zipfile.ZipFile(destino) as z:
        ruim = z.testzip()
    tamanho = destino.stat().st_size
    msg = [trad("Zip criado com {n} arquivo(s), {mb} MB (original {original} MB):\n\n`{destino}`",
                n=len(itens), mb=f"{tamanho / 1048576:.1f}", original=f"{total / 1048576:.1f}", destino=destino)]
    if ruim:
        msg.append(trad("\n**Atenção:** a conferência do zip acusou erro em `{ruim}`.", ruim=ruim))
    if fora:
        mostra = ", ".join(f"`{f}`" for f in fora[:8]) + (trad(" e mais {n}", n=len(fora) - 8) if len(fora) > 8 else "")
        msg.append(trad("\nFicaram de fora (pastas geradas e possíveis segredos): {mostra}.", mostra=mostra))
    return "\n".join(msg), destino


AJUDA = N_(
    "**Criar arquivos**\n\n"
    "- `/salvar` — grava em arquivos os blocos de código da minha última resposta (Dart, scripts de instalador, "
    "configuração, qualquer texto). `/salvar nome-da-pasta` escolhe a pasta; `/salvar main.dart` dá o nome quando "
    "há um bloco só; `/salvar zip` grava e já compacta.\n"
    "- `/zip <pasta ou arquivo>` — cria um .zip. Só de pastas dos projetos ou da pasta de saída; segredos e pastas "
    "geradas (`.git`, `node_modules`, `build`…) ficam de fora. `/zip projeto` compacta o projeto ativo; "
    "`/zip` sozinho compacta a última pasta gravada pelo `/salvar`.\n"
    "- `/saida` — mostra onde os arquivos ficam e os últimos criados.\n\n"
    "Eu escrevo e compacto; não compilo nem executo. Um instalador `.exe` precisa de um compilador "
    "(por exemplo o Inno Setup) rodado por você sobre o script que eu gerar."
)


def _ultima_pasta() -> Path | None:
    try:
        pastas = [p for p in SAIDA.iterdir() if p.is_dir()]
    except OSError:
        return None
    return max(pastas, key=lambda p: p.stat().st_mtime) if pastas else None


def comando(pedido: str, canal: str = "pc") -> str | None:
    s = pedido.strip()
    baixo = s.lower()
    if baixo in ("/arquivos", "/salvar ajuda", "/zip ajuda", "/salvar help", "/zip help"):
        return trad(AJUDA)
    if baixo in ("/saida", "/saída"):
        try:
            itens = sorted(SAIDA.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)[:12]
        except OSError:
            itens = []
        if not itens:
            return trad("A pasta de saída está vazia:\n\n`{pasta}`", pasta=SAIDA)
        return (trad("**Pasta de saída:** `{pasta}`\n\n", pasta=SAIDA)
                + "\n".join(f"- `{p.name}{'\\' if p.is_dir() else ''}`" for p in itens))
    m = re.match(r"^/(zip|zipar)\b\s*(.*)$", s, re.I | re.S)
    if not m:
        return None
    if canal != "pc":
        return trad("Criar zip só pela janela do PC.")
    alvo = m.group(2).strip().strip('"')
    if not alvo:
        pasta = _ultima_pasta()
        if pasta is None:
            return trad("Diga o que compactar: `/zip C:\\caminho\\da\\pasta`, `/zip projeto` ou use `/salvar` antes.")
        return compactar(pasta)[0]
    if alvo.lower() in ("projeto", "projeto ativo", "project", "active project"):
        try:
            import oficina

            projeto = oficina.projeto_ativo()
        except Exception:  # noqa: BLE001
            projeto = None
        if not projeto:
            return trad("Não há projeto ativo. Veja `/projetos`.")
        return compactar(Path(projeto["caminho"]))[0]
    caminho = Path(alvo)
    if not caminho.is_absolute():
        caminho = SAIDA / alvo
    return compactar(caminho)[0]
