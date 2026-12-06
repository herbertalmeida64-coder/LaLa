"""Oficina de código: o LaLa altera projetos existentes SEM estragar o original.

Como trabalha:
1. `/codar <pedido>` — acha os arquivos do projeto ativo que têm a ver com o pedido.
2. O modelo programador recebe esses trechos e devolve blocos SEARCH/REPLACE.
3. Os blocos são aplicados numa CÓPIA dos arquivos, dentro de ~/.openjarvis/oficina.
4. A cópia é verificada (o bloco casou? a sintaxe passa? o equilíbrio de blocos mudou?).
   Se falhar, o modelo recebe o erro e tenta mais uma vez, sozinho.
5. Você vê o resumo e o diff. Só `/aplicar` grava no projeto de verdade, depois de guardar
   um backup dos originais. `/desfazer` restaura. `/descartar` joga a cópia fora.

O que nunca acontece: apagar arquivos, mexer fora da pasta do projeto, ler ou editar
arquivos de segredos (.env, chaves, keystores), fazer commit/push ou rodar comandos do projeto.
"""

from __future__ import annotations

import ast
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
import unicodedata
from pathlib import Path

from idioma import N_, trad

PASTA = Path(os.environ.get("OPENJARVIS_HOME") or (Path.home() / ".openjarvis"))
ARQUIVO_PROJETOS = PASTA / "projetos.json"
PASTA_OFICINA = PASTA / "oficina"
RAIZES_PADRAO = [r"C:\Projetos", str(Path.home() / "Documents")]

IGNORAR_PASTAS = {".git", ".svn", ".hg", "node_modules", "build", "dist", "out", ".dart_tool", ".gradle",
                  ".idea", ".vs", ".vscode", "__pycache__", ".venv", "venv", "env", "bin", "obj", "pods",
                  "__history", "__recovery", "win32", "win64", "debug", "release", ".next", ".nuxt",
                  "coverage", ".pub-cache", ".wrangler", "library", "temp", "logs", "target", ".godot"}
EXTENSOES = {".pas", ".dpr", ".dpk", ".dfm", ".lfm", ".lpr", ".inc", ".pp", ".dart", ".kt", ".kts",
             ".java", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".json", ".py", ".cs", ".html",
             ".htm", ".css", ".scss", ".sql", ".md", ".yaml", ".yml", ".xml", ".gd", ".toml", ".vue",
             ".svelte", ".gradle", ".txt", ".ini", ".cfg", ".c", ".h", ".cpp", ".hpp", ".rs", ".go",
             ".asc", ".adoc"}  # AsciiDoc: livros abertos (Pro Git, Python Fluente)
SEGREDOS = re.compile(r"(^|[\\/])(\.env(\..*)?|.*secret.*|.*credential.*|.*\.keystore|.*\.jks|.*\.pem|"
                      r".*\.key|.*\.p12|.*\.pfx|google-services\.json|local\.properties|"
                      r"key\.properties|.*token.*|id_rsa.*|\.npmrc|\.dev\.vars)$", re.I)
# Arquivos gerados por ferramentas: editar à mão é erro (a ferramenta reescreve por cima).
GERADOS = re.compile(r"(app_localizations(_\w+)?\.dart|\.g\.dart|\.freezed\.dart|\.gen\.dart|\.min\.js|"
                     r"generated_plugin_registrant\.\w+|package-lock\.json|pubspec\.lock|yarn\.lock|"
                     r"pnpm-lock\.yaml|\.designer\.cs)$", re.I)
RE_CRIAR_ALGO = re.compile(
    r"\b(cri[ae]\w*|nov[ao]s?|adicion\w+|acrescent\w+|inclu[ia]\w*|implement\w+|faz\w*|faca)\b.{0,60}"
    r"\b(tela|opcao|opcoes|menu|pagina|modulo|secao|aba|botao|funcionalidade|recurso|item|rota|"
    r"formulario|janela|quiz|relatorio|componente|widget|endpoint|servico)\b")
MAX_ARQUIVO = 400_000       # bytes
MAX_ARQUIVOS_PROJETO = 6000
MAX_EDITADOS = 5
LINHAS_INTEIRO = 240        # até aqui o arquivo vai inteiro para o modelo
JANELA = 45                 # linhas antes/depois de cada trecho relevante
MAX_CONTEXTO = 24_000       # caracteres de código por pedido (cabe no contexto de 16384 do editor)
MAX_CONTEXTO_PLANO = 26_000  # idem, quando o arquiteto escolheu os arquivos (inclui o exemplo)


def _sem_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower())
                   if unicodedata.category(c) != "Mn")


# ---- projetos ------------------------------------------------------------------
def _config() -> dict:
    try:
        dados = json.loads(ARQUIVO_PROJETOS.read_text(encoding="utf-8"))
        if isinstance(dados, dict):
            dados.setdefault("projetos", [])
            dados.setdefault("raizes", RAIZES_PADRAO)
            return dados
    except (OSError, ValueError):
        pass
    return {"projetos": [], "raizes": RAIZES_PADRAO, "ativo": ""}


def _gravar_config(dados: dict) -> None:
    PASTA.mkdir(parents=True, exist_ok=True)
    ARQUIVO_PROJETOS.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")


def _dentro_das_raizes(caminho: Path, raizes: list[str]) -> bool:
    try:
        real = caminho.resolve()
    except OSError:
        return False
    for raiz in raizes:
        try:
            base = Path(raiz).resolve()
            if real != base and base in real.parents:
                return True
        except OSError:
            continue
    return False


def projeto_ativo() -> dict | None:
    cfg = _config()
    return next((p for p in cfg["projetos"] if p["nome"] == cfg.get("ativo")), None)


def _achar_projeto(nome: str, cfg: dict) -> dict | None:
    alvo = _sem_acentos(nome).strip()
    exatos = [p for p in cfg["projetos"] if _sem_acentos(p["nome"]) == alvo]
    if exatos:
        return exatos[0]
    parecidos = [p for p in cfg["projetos"] if alvo and alvo in _sem_acentos(p["nome"])]
    return parecidos[0] if len(parecidos) == 1 else None


# ---- ler e gravar arquivos sem estragar codificação nem fim de linha ------------------
def ler_texto(caminho: Path) -> tuple[str, str, str]:
    """(texto com \\n, codificação, fim de linha original)."""
    bruto = caminho.read_bytes()
    if bruto.startswith(b"\xef\xbb\xbf"):
        texto, cod = bruto[3:].decode("utf-8"), "utf-8-sig"
    elif bruto.startswith((b"\xff\xfe", b"\xfe\xff")):
        texto, cod = bruto.decode("utf-16"), "utf-16"
    else:
        try:
            texto, cod = bruto.decode("utf-8"), "utf-8"
        except UnicodeDecodeError:
            texto, cod = bruto.decode("cp1252"), "cp1252"  # Delphi antigo
    fim = "\r\n" if "\r\n" in texto else "\n"
    return texto.replace("\r\n", "\n"), cod, fim


def gravar_texto(caminho: Path, texto: str, cod: str, fim: str) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    dados = texto.replace("\r\n", "\n").replace("\n", fim)
    try:
        bruto = dados.encode(cod)
    except UnicodeEncodeError:
        bruto = dados.encode("utf-8-sig")  # ganhou um caractere que o cp1252 não tem
    caminho.write_bytes(bruto)


def arquivos_do_projeto(raiz: Path) -> list[Path]:
    achados: list[Path] = []
    for pasta, subpastas, nomes in os.walk(raiz):
        subpastas[:] = [s for s in subpastas if s.lower() not in IGNORAR_PASTAS and not s.startswith(".")]
        for nome in nomes:
            caminho = Path(pasta) / nome
            if (caminho.suffix.lower() not in EXTENSOES or SEGREDOS.search(str(caminho))
                    or GERADOS.search(nome)):
                continue
            try:
                if caminho.stat().st_size > MAX_ARQUIVO:
                    continue
            except OSError:
                continue
            achados.append(caminho)
            if len(achados) >= MAX_ARQUIVOS_PROJETO:
                return achados
    return achados


# ---- achar os arquivos que têm a ver com o pedido ------------------------------------
PALAVRAS_VAZIAS = set("""a o as os um uma de do da dos das em no na nos nas por para pra com sem que e ou
se ao aos mais menos muito quero preciso faca fazer altere alterar mude mudar troque trocar adicione
adicionar coloque colocar crie criar remova remover tire tirar corrija corrigir arrume arrumar ajuste
ajustar novo nova botao tela funcao metodo arquivo codigo projeto quando onde como deve ser esta isso
esse essa tambem apenas so ja nao sim the and for""".split())


def termos_do_pedido(pedido: str) -> list[str]:
    brutos = re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}|[\wÀ-ÿ]{3,}", pedido)
    vistos, saida = set(), []
    for t in brutos:
        chave = _sem_acentos(t)
        if chave in PALAVRAS_VAZIAS or chave in vistos:
            continue
        vistos.add(chave)
        saida.append(t)
    return saida[:14]


def localizar(raiz: Path, pedido: str, maximo: int = 3) -> list[dict]:
    """Os arquivos mais prováveis para o pedido: [{rel, linhas_relevantes, pontos}]."""
    termos = termos_do_pedido(pedido)
    citados = {_sem_acentos(n) for n in re.findall(r"[\w\-./\\]+\.[A-Za-z]{1,6}\b", pedido)}
    if not termos and not citados:
        return []
    padroes = [(t, re.compile(re.escape(_sem_acentos(t)))) for t in termos]
    candidatos = []
    for caminho in arquivos_do_projeto(raiz):
        rel = caminho.relative_to(raiz).as_posix()
        rel_s = _sem_acentos(rel)
        pontos, linhas = 0.0, []
        if any(rel_s.endswith(c.replace("\\", "/")) or Path(rel_s).name == Path(c).name for c in citados):
            pontos += 50
        for t, _ in padroes:
            if _sem_acentos(t) in rel_s:
                pontos += 6
        try:
            texto, _, _ = ler_texto(caminho)
        except OSError:
            continue
        distintos = 0
        linhas_s = _sem_acentos(texto).split("\n")
        for t, padrao in padroes:
            achou = [n for n, linha in enumerate(linhas_s) if padrao.search(linha)]
            if achou:
                distintos += 1
                # identificadores (com maiúscula no meio ou _) valem mais que palavras comuns
                peso = 3 if re.search(r"[a-z][A-Z]|_", t) else 1
                pontos += peso * (1 + min(len(achou), 6) / 6)
                linhas.extend(achou[:8])
        pontos += distintos * distintos * 0.6
        if caminho.suffix.lower() in (".md", ".txt", ".json", ".xml", ".yaml", ".yml"):
            pontos *= 0.45  # documentação e configuração raramente são o alvo
        if pontos > 0:
            candidatos.append({"rel": rel, "caminho": caminho, "linhas": sorted(set(linhas)),
                               "pontos": pontos, "total": len(linhas_s)})
    candidatos.sort(key=lambda c: -c["pontos"])
    return candidatos[:maximo]


# ---- arquiteto: para pedidos de "criar algo novo", decidir onde mexer olhando o mapa ------------
# As instruções para o modelo ficam em _INSTRUCAO_*; a janela lê oficina.INSTRUCAO_* e recebe o texto
# já no idioma atual (ver __getattr__ mais abaixo). Chaves JSON e marcadores SEARCH/REPLACE não mudam.
_INSTRUCAO_ARQUITETO = N_("""Você é o arquiteto de um projeto de software que já existe. Recebe um pedido e o mapa dos arquivos.
Decida ONDE mexer, com o mínimo de arquivos. Responda SOMENTE com um objeto JSON:
{"alterar": ["até 2 caminhos EXISTENTES, copiados exatamente do mapa, que precisam mudar para o que for criado ficar acessível (ex.: o arquivo de rotas e o do menu ou da tela onde a opção aparece). Não inclua arquivos só por precaução."],
 "criar": ["no máximo 1 arquivo NOVO, numa pasta coerente com as que já existem e com o mesmo padrão de nomes. Se o pedido é uma tela, opção ou página nova, o arquivo novo é o da TELA (o que o usuário vê), não um repositório nem um modelo de dados."],
 "exemplo": "um arquivo EXISTENTE e pequeno, parecido com o que vai ser criado, para servir de modelo de estilo (ou vazio)",
 "termos": ["até 6 identificadores ou palavras que devem existir nos arquivos a alterar, para achar o ponto certo (ex.: GoRoute, routes, menu)"]}
Não escolha arquivos de tradução gerados, de teste ou de configuração se não for preciso. Não explique nada fora do JSON.""")


def quer_criar_algo(pedido: str) -> bool:
    return bool(RE_CRIAR_ALGO.search(_sem_acentos(pedido)))


def mapa_do_projeto(raiz: Path, limite: int = 230) -> str:
    """Lista de caminhos (com número de linhas) dos arquivos de código, para o arquiteto."""
    itens = []
    for caminho in arquivos_do_projeto(raiz):
        if caminho.suffix.lower() in (".md", ".txt", ".json", ".xml", ".yaml", ".yml", ".toml", ".ini", ".cfg"):
            continue
        rel = caminho.relative_to(raiz).as_posix()
        if re.search(r"(^|/)(test|tests|__tests__|spec|example|examples|android|ios|windows|linux|macos|web/icons)(/|$)", rel):
            continue
        try:
            bruto = caminho.read_bytes()
        except OSError:
            continue
        # descrição curta, se o arquivo tiver um comentário de cabeçalho que diga o que ele faz
        cabeca = bruto[:1500].decode("utf-8", errors="replace")
        m = (re.search(r"O QUE FAZ:\s*(.+)", cabeca) or re.search(r"^\s*(?:///|//!|\"\"\"|#:)\s*(\w.{12,})", cabeca, re.M))
        descricao = (" — " + " ".join(m.group(1).split())[:80]) if m else ""
        itens.append((rel, trad("{n} linhas{descricao}", n=bruto.count(b"\n") + 1, descricao=descricao)))
    itens.sort()
    return "\n".join(f"{rel} ({n})" for rel, n in itens[:limite]) + (
        trad("\n(... e mais {n} arquivos)", n=len(itens) - limite) if len(itens) > limite else "")


def interpretar_plano(resposta: str, raiz: Path) -> dict | None:
    """Plano do arquiteto, conferido: só caminhos que existem (alterar) ou que são válidos (criar)."""
    m = re.search(r"\{[\s\S]*\}", resposta)
    if not m:
        return None
    try:
        bruto = json.loads(m.group(0))
    except ValueError:
        return None
    if not isinstance(bruto, dict):
        return None

    def lista(chave: str, maximo: int) -> list[str]:
        valor = bruto.get(chave) or []
        valor = [valor] if isinstance(valor, str) else valor
        return [str(v).strip().replace("\\", "/").lstrip("./") for v in valor if str(v).strip()][:maximo]

    todos = {p.relative_to(raiz).as_posix().lower(): p for p in arquivos_do_projeto(raiz)}
    alterar = [todos[a.lower()] for a in lista("alterar", 2) if a.lower() in todos]
    exemplo = todos.get(str(bruto.get("exemplo") or "").strip().replace("\\", "/").lstrip("./").lower())
    criar = []
    for c in lista("criar", 1):
        alvo = raiz / c
        try:
            dentro = raiz.resolve() in alvo.resolve().parents
        except OSError:
            dentro = False
        if (dentro and not alvo.exists() and alvo.suffix.lower() in EXTENSOES and not SEGREDOS.search(c)
                and not GERADOS.search(c) and not any(p.lower() in IGNORAR_PASTAS for p in Path(c).parts[:-1])):
            criar.append(c)
    termos = [t for t in lista("termos", 6) if 2 <= len(t) <= 40]
    if not alterar and not criar:
        return None
    return {"alterar": alterar, "criar": criar, "exemplo": exemplo, "termos": termos}


def candidatos_do_plano(raiz: Path, plano: dict, pedido: str) -> list[dict]:
    """Os arquivos que o arquiteto mandou alterar, com as linhas onde aparecem os termos dele."""
    padroes = [re.compile(re.escape(_sem_acentos(t))) for t in plano["termos"] + termos_do_pedido(pedido)]
    saida = []
    for caminho in plano["alterar"]:
        try:
            linhas_s = _sem_acentos(ler_texto(caminho)[0]).split("\n")
        except OSError:
            continue
        marcas: list[int] = []
        for padrao in padroes:
            marcas.extend([n for n, l in enumerate(linhas_s) if padrao.search(l)][:6])
        saida.append({"rel": caminho.relative_to(raiz).as_posix(), "caminho": caminho,
                      "linhas": sorted(set(marcas)) or [0], "pontos": 100.0, "total": len(linhas_s)})
    return saida


# ---- criar um arquivo novo: etapa separada, validada sozinha antes de ligar ao resto -----------
_INSTRUCAO_NOVO = N_("""Você é um programador sênior. Escreva UM arquivo novo e completo para um projeto que já existe.

Regras:
- Responda SOMENTE com o conteúdo do arquivo, dentro de um único bloco de código. Sem explicações.
- O arquivo tem de ser AUTOSSUFICIENTE e compilar sozinho: importe só pacotes e arquivos que aparecem nos imports
  do arquivo de exemplo; não importe nem use classes, arquivos ou textos de tradução que você não viu.
- Imite o estilo do exemplo (cabeçalho, nomes, organização), mas com uma tela simples: nada de ViewModel,
  repositório ou acesso a servidor se o pedido não pedir.
- Dados fictícios ou de exemplo ficam numa lista constante dentro do próprio arquivo, com os textos escritos direto
  no código, em português do Brasil.
- A classe principal deve ter um construtor `const` sem parâmetros obrigatórios, para poder ser usada numa rota.
- A tela tem de FUNCIONAR de verdade, não só aparecer: se há escolhas, use um StatefulWidget, guarde a escolha com
  `setState` e mostre o resultado (por exemplo, quantas respostas certas). Nada de botões sem ação nem funções vazias.
- Conteúdo dentro de `SingleChildScrollView` ou `ListView`, para caber em telas pequenas.
- Cuidado com índices: nunca use o índice de uma lista para percorrer outra de tamanho diferente.""")


def escolher_exemplo(raiz: Path, rel_novo: str, plano: dict) -> Path | None:
    """Um arquivo existente parecido com o novo: mesmo sufixo de nome (ex.: *_screen.dart), pequeno."""
    nome = Path(rel_novo).name
    sufixo = re.search(r"(_[a-z]+\.[a-z]+|[A-Z][a-z]+\.[a-z]+)$", nome)
    candidatos = []
    if sufixo:
        for caminho in arquivos_do_projeto(raiz):
            if caminho.name.endswith(sufixo.group(1)) or caminho.name.endswith(sufixo.group(1).replace("_screen", "_screens")):
                linhas = caminho.read_bytes().count(b"\n") + 1
                if 60 <= linhas <= LINHAS_INTEIRO:
                    candidatos.append((linhas, caminho))
    if candidatos:
        return sorted(candidatos)[len(candidatos) // 3][1]  # pequeno, mas não o menor de todos
    return plano.get("exemplo")


def extrair_arquivo(resposta: str) -> str:
    """O conteúdo do arquivo novo: o maior bloco de código da resposta (ou a resposta inteira)."""
    blocos = re.findall(r"```[\w+-]*\n(.*?)\n```", resposta, re.S)
    texto = max(blocos, key=len) if blocos else resposta
    return texto.strip("\n") + "\n"


def declaracoes(texto: str) -> list[str]:
    """Nomes públicos de classes/tipos declarados num arquivo (para o passo de ligação saber o que usar)."""
    nomes = re.findall(r"^\s*(?:export\s+)?(?:abstract\s+|final\s+|sealed\s+)?(?:class|interface|enum|type)\s+([A-Z]\w+)", texto, re.M)
    return [n for n in dict.fromkeys(nomes) if not n.startswith("_")][:6]


def codigo_de_enfeite(conteudo: str) -> list[str]:
    """Sinais de que o modelo entregou só a casca: botões sem ação, funções vazias, 'faça depois'."""
    achados = []
    vazios = len(re.findall(r"\bon[A-Z]\w*\s*:\s*\(\s*\w*\s*\)\s*(?:\{\s*\}|=>\s*\{\s*\})", conteudo))
    if vazios:
        achados.append(trad("há {vazios} botões ou toques sem ação (por exemplo `onPressed: () {{}}`): cada um tem "
                            "de fazer algo de verdade com `setState` (guardar a escolha, mostrar se acertou, avançar)",
                            vazios=vazios))
    ocas = re.findall(r"\b(?:void|Future<void>)\s+(\w+)\s*\([^)]*\)\s*(?:async\s*)?\{\s*(?://[^\n]*\s*)*\}", conteudo)
    if ocas:
        achados.append(trad("funções sem nada dentro: {nomes}. Implemente-as ou tire-as", nomes=", ".join(ocas[:4])))
    # (os padrões de comentário abaixo aceitam português e inglês: são vocabulário de busca, não mensagem)
    if re.search(r"//.*\b(TODO|FIXME|aqui voc[eê] pode|adicione a l[óo]gica|implementar depois|a implementar|"
                 r"add (?:your )?logic|implement later|to be implemented)\b", conteudo, re.I):
        achados.append(trad("há comentários do tipo 'faça depois' no lugar do código: escreva o código"))
    return achados


def verificar_arquivo_novo(projeto: dict, rel: str, conteudo: str) -> list[str]:
    """Verifica um arquivo novo isolado, numa pasta temporária (nada é gravado no projeto)."""
    import tempfile

    raiz = Path(projeto["caminho"])
    item = {"rel": rel, "antes": "", "depois": conteudo, "cod": "utf-8", "fim": "\n", "novo": True, "hash": ""}
    problemas = [trad("importa '{alvo}', um arquivo que não existe no projeto", alvo=a)
                 for a in imports_inexistentes(rel, conteudo, raiz, {rel})]
    problemas += codigo_de_enfeite(conteudo)
    temporaria = Path(tempfile.mkdtemp(prefix="oficina_novo_"))
    try:
        copia = temporaria / "editado" / rel
        gravar_texto(copia, conteudo, "utf-8", "\n")
        problemas += verificar(rel, "", conteudo, copia)
        if rel.lower().endswith(".dart"):
            problemas += [trad("analisador do Dart: {erro}", erro=e) for e in analisar_dart(raiz, temporaria, [item])]
            if not problemas:  # compila: agora abre-se a tela de verdade e toca-se nos botões
                problemas += testar_tela_flutter(raiz, temporaria, item)
    finally:
        shutil.rmtree(temporaria, ignore_errors=True)
    if len(conteudo.strip().splitlines()) < 8:
        problemas.append(trad("o arquivo veio quase vazio"))
    return problemas


def marcas_de_ligacao(raiz: Path, candidatos: list[dict], exemplo: Path | None) -> None:
    """Marca, nos arquivos a alterar, as linhas onde coisas PARECIDAS já estão registradas.

    É lá que o arquivo novo tem de ser ligado: onde aparece a classe do arquivo de exemplo
    (import e rota) e onde aparecem os mesmos caminhos de rota em mais de um arquivo (menu)."""
    textos = {}
    for c in candidatos:
        try:
            textos[c["rel"]] = ler_texto(c["caminho"])[0].split("\n")
        except OSError:
            textos[c["rel"]] = []
    termos: set[str] = set()
    if exemplo is not None:
        try:
            termos |= set(declaracoes(ler_texto(exemplo)[0]))
            termos.add(exemplo.name)
        except OSError:
            pass
    rotas: dict[str, set[str]] = {}
    for rel, linhas in textos.items():
        for linha in linhas:
            for r in re.findall(r"['\"]/?([a-z][a-z0-9_-]{2,24})['\"]", linha):
                rotas.setdefault(r, set()).add(rel)
    comuns = {r for r, onde in rotas.items() if len(onde) > 1}
    for c in candidatos:
        marcas = []
        for n, linha in enumerate(textos[c["rel"]]):
            if any(t in linha for t in termos) or any(re.search(r"['\"]/?" + re.escape(r) + r"['\"]", linha) for r in comuns):
                marcas.append(n)
        if marcas:
            # poucas janelas bem escolhidas: o começo, o meio e o fim das ocorrências
            escolhidas = sorted(set(marcas[:3] + marcas[len(marcas) // 2:len(marcas) // 2 + 2] + marcas[-3:]))
            c["linhas"] = escolhidas


def montar_contexto(candidatos: list[dict], total: int) -> list[str]:
    """Os trechos de cada arquivo candidato, dividindo o espaço entre eles.

    Antes o primeiro arquivo podia gastar tudo e o trecho certo, num arquivo seguinte, ficava
    de fora. Agora cada arquivo tem um teto (maior para o mais bem colocado) e o que sobrar de
    um passa para os seguintes."""
    if not candidatos:
        return []
    if not any(c.get("prioritarias") for c in candidatos):
        # Sem índice não se sabe quais linhas importam mais: vale a regra antiga, em que o
        # arquivo mais bem colocado leva o espaço de que precisar. (Medido: dividir o espaço
        # sem saber as prioridades piorava de 8 para 5 em 16.)
        partes, sobra = [], min(total, 15_000)
        for c in candidatos:
            trecho = trecho_para_modelo(c, sobra)
            partes.append(trecho)
            sobra -= len(trecho)
            if sobra < 1500:
                break
        return partes
    pesos = [1.1, 1.0, 0.9, 0.6, 0.6][:len(candidatos)]
    partes, sobra = [], total
    for n, c in enumerate(candidatos):
        teto = int(sobra * pesos[n] / sum(pesos[n:]))
        trecho = trecho_para_modelo(c, max(1200, min(teto, sobra)))
        partes.append(trecho)
        sobra -= len(trecho)
        if sobra < 1200:
            break
    return partes


def trecho_para_modelo(candidato: dict, sobra: int) -> str:
    """O arquivo inteiro se for curto; senão, janelas em volta das linhas relevantes."""
    texto, _, _ = ler_texto(candidato["caminho"])
    linhas = texto.split("\n")
    if len(linhas) <= LINHAS_INTEIRO and len(texto) <= sobra:
        inteiro = trad(" (arquivo inteiro, {n} linhas)", n=len(linhas))
        return f"### {candidato['rel']}{inteiro}\n```\n{texto}\n```"
    # As linhas "prioritárias" (vindas do índice por significado) entram primeiro; as outras
    # só se sobrar espaço. Assim o trecho mais relevante nunca é cortado por vir no fim do arquivo.
    marcas = list(dict.fromkeys(list(candidato.get("prioritarias") or []) + list(candidato["linhas"] or [0])))
    escolhidas: list[list[int]] = []
    gasto = 0
    for n in marcas:
        ini, fim = max(0, n - JANELA), min(len(linhas), n + JANELA + 1)
        if any(a <= n < b for a, b in escolhidas):
            continue  # já coberta por uma janela escolhida
        custo = sum(len(l) + 1 for l in linhas[ini:fim])
        if gasto + custo > sobra and escolhidas:
            continue
        escolhidas.append([ini, fim])
        gasto += custo
    faixas: list[list[int]] = []
    for ini, fim in sorted(escolhidas):
        if faixas and ini <= faixas[-1][1] + 6:
            faixas[-1][1] = max(faixas[-1][1], fim)
        else:
            faixas.append([ini, fim])
    partes, usado = [], 0
    for ini, fim in faixas:
        bloco = "\n".join(linhas[ini:fim])
        if usado + len(bloco) > sobra and partes:
            break
        faixa = trad("(linhas {ini} a {fim} de {total})", ini=ini + 1, fim=fim, total=len(linhas))
        partes.append(f"{faixa}\n```\n{bloco[:sobra]}\n```")
        usado += len(bloco)
    trechos = trad(" (trechos; o arquivo tem {n} linhas)", n=len(linhas))
    return f"### {candidato['rel']}{trechos}\n" + "\n".join(partes)


# ---- o pedido ao modelo e os blocos de edição -----------------------------------------
_INSTRUCAO = N_("""Você é um programador sênior fazendo uma alteração pequena e segura num projeto que já existe.

Regras:
- Altere o MÍNIMO necessário. Não reescreva o arquivo, não reformate, não renomeie o que não foi pedido.
- Os trechos mostram vários arquivos só para dar contexto. Antes de escrever, decida QUAL é o único lugar onde o
  comportamento pedido está definido (uma constante, um valor padrão, uma condição) e mude só esse lugar. Se a
  mudança cabe em uma linha, mude uma linha. Não mexa em outros arquivos, em testes nem em valores parecidos que
  servem para outra coisa. Um comentário logo acima da linha alterada pode ser atualizado se citar o valor antigo.
- Não crie regras novas: se o pedido é trocar um valor, troque o valor que já existe; não acrescente condições.
- Siga o estilo, a língua e as convenções do código que você vê (nomes, indentação, aspas).
- Não invente funções, unidades ou pacotes que você não viu; se precisar de algo que não está nos trechos, diga.
- Responda com um ou mais blocos de edição. Cada bloco começa com o caminho do arquivo, escrito
  exatamente como aparece depois de "###" nos trechos (por exemplo `src/modelos/cliente.ts`), e segue este formato:

src/modelos/cliente.ts
<<<<<<< SEARCH
  nome: string;
=======
  nome: string;
  apelido?: string;
>>>>>>> REPLACE

- O exemplo acima é só o formato: use o caminho e o código reais do projeto, nunca os do exemplo.
- O trecho SEARCH são linhas que JÁ EXISTEM no arquivo, copiadas exatamente (com a indentação), e curto
  (o suficiente para ser único).
- Para inserir código, ponha no SEARCH a linha vizinha e repita-a no REPLACE junto com o código novo.
- Para criar um arquivo novo: o caminho do arquivo novo, SEARCH vazio, e o arquivo COMPLETO no REPLACE.
  Um arquivo novo tem de ser ligado ao resto (import, rota, item de menu) com outros blocos, senão fica solto.
  O arquivo novo tem de ser AUTOSSUFICIENTE: importe só pacotes e arquivos que você VIU nos trechos (nos imports
  do exemplo, por exemplo); não importe nem use classes, arquivos ou textos de tradução que você não viu.
  Dados fictícios ou de exemplo ficam numa lista constante dentro do próprio arquivo novo, com os textos escritos direto.
- Se houver um "arquivo de exemplo", ele é só modelo de estilo: imite a estrutura e os imports dele, não o altere.
- Depois dos blocos, explique em 2 ou 3 linhas, em português do Brasil, o que mudou e o que testar.
- Se o pedido não puder ser feito com segurança só com os trechos mostrados, não escreva blocos: explique o que falta.""")

# A resposta do revisor é lida pela janela: a palavra FALTA fica igual nos dois idiomas.
_INSTRUCAO_REVISOR = N_("""Você revisa uma alteração de código feita por outro programador.
Compare o pedido do usuário com o diff. Verifique item por item se TUDO o que o pedido pede aparece nas linhas com "+", e se a alteração não fez nada além do pedido.
Responda SOMENTE com uma linha:
- "OK" se o diff cumpre o pedido inteiro; ou
- "FALTA: <o que falta ou está errado, em uma frase curta>".
Não seja exigente com estilo nem com a forma de implementar: só aponte o que o pedido pede e não foi feito, ou o que foi feito sem ser pedido.""")

_INSTRUCOES_MODELO = {"INSTRUCAO_ARQUITETO": _INSTRUCAO_ARQUITETO, "INSTRUCAO_NOVO": _INSTRUCAO_NOVO,
                      "INSTRUCAO": _INSTRUCAO, "INSTRUCAO_REVISOR": _INSTRUCAO_REVISOR}


def instrucao(nome: str) -> str:
    """Instrução para o modelo no idioma atual: "INSTRUCAO", "INSTRUCAO_ARQUITETO", "INSTRUCAO_NOVO" ou "INSTRUCAO_REVISOR"."""
    return trad(_INSTRUCOES_MODELO[nome])


def __getattr__(nome: str) -> str:
    """oficina.INSTRUCAO (e as outras) traduzida na hora do uso: a janela continua lendo os mesmos nomes."""
    if nome in _INSTRUCOES_MODELO:
        return instrucao(nome)
    raise AttributeError(f"module {__name__!r} has no attribute {nome!r}")

RE_BLOCO = re.compile(
    r"(?:^|\n)[ \t]*(?:#+\s*|\*\*|`)?(?P<arq>[^\n`*<>]{1,180}?)(?:\*\*|`)?[ \t]*:?[ \t]*\n(?:```[\w+-]*\n)?"
    r"<{5,9} ?SEARCH[^\n]*\n(?P<busca>.*?)\n?={5,9}[ \t]*\n(?P<troca>.*?)\n?>{5,9} ?REPLACE", re.S)


RE_CERCA = re.compile(r"(?:^|\n)[ \t]*(?:#+\s*|\*\*|`)?(?P<arq>[\w\-./\\ ]{1,160}\.[A-Za-z]{1,6})(?:\*\*|`)?[ \t]*:?[ \t]*\n"
                      r"```[\w+-]*\n(?P<um>.*?)\n```(?:\s*\n```[\w+-]*\n(?P<dois>.*?)\n```)?", re.S)


def extrair_blocos(resposta: str) -> list[dict]:
    """Blocos SEARCH/REPLACE. Se o modelo não usou o formato, aceita duas variações comuns:
    caminho + dois blocos de código (antes e depois) ou caminho + o arquivo inteiro reescrito."""
    blocos = []
    for m in RE_BLOCO.finditer(resposta):
        arq = m.group("arq").strip().strip("`*:# ").replace("\\", "/")
        arq = re.sub(r"^(?:arquivo|file|caminho)\s*:\s*", "", arq, flags=re.I)
        blocos.append({"arq": arq, "busca": m.group("busca"), "troca": m.group("troca")})
    if blocos:
        return blocos
    for m in RE_CERCA.finditer(resposta):
        arq = m.group("arq").strip().replace("\\", "/")
        if m.group("dois") is not None:
            blocos.append({"arq": arq, "busca": m.group("um"), "troca": m.group("dois")})
        else:
            blocos.append({"arq": arq, "busca": "", "troca": m.group("um"), "inteiro": True})
    return blocos


def explicacao(resposta: str) -> str:
    resto = RE_BLOCO.sub("\n", resposta)
    resto = re.sub(r"```[\w+-]*\n?|```", "", resto)
    return re.sub(r"\n{3,}", "\n\n", resto).strip()[:900]


def _aplicar_bloco(texto: str, busca: str, troca: str) -> tuple[str | None, str]:
    """Devolve (texto novo, "") ou (None, motivo)."""
    if busca.strip() == "":
        return None, trad("bloco com SEARCH vazio num arquivo que já existe")
    n = texto.count(busca)
    if n == 1:
        return texto.replace(busca, troca, 1), ""
    if n > 1:
        return None, trad("o trecho SEARCH aparece {n} vezes no arquivo; precisa de mais contexto para ser único", n=n)
    # tolerância: espaços no fim das linhas e indentação diferente (o modelo costuma errar só isso)
    linhas, alvo = texto.split("\n"), [l.strip() for l in busca.split("\n")]
    while alvo and alvo[-1] == "":
        alvo.pop()
    while alvo and alvo[0] == "":
        alvo.pop(0)
    if not alvo:
        return None, trad("trecho SEARCH vazio")
    limpas = [l.strip() for l in linhas]
    achados = [i for i in range(len(limpas) - len(alvo) + 1) if limpas[i:i + len(alvo)] == alvo]
    if len(achados) > 1:
        return None, trad("o trecho SEARCH aparece {n} vezes; precisa de mais contexto", n=len(achados))
    if not achados:
        # última tolerância: o modelo copiou quase certo (um espaço, uma aspa). Só vale se houver
        # UM lugar muito parecido e nenhum outro perto disso.
        notas = sorted(((difflib.SequenceMatcher(None, "\n".join(limpas[i:i + len(alvo)]), "\n".join(alvo)).ratio(), i)
                        for i in range(len(limpas) - len(alvo) + 1)), reverse=True)[:2]
        if notas and notas[0][0] >= 0.86 and (len(notas) == 1 or notas[0][0] - notas[1][0] >= 0.08):
            achados = [notas[0][1]]
        else:
            primeira = next((l for l in alvo if l), "")[:70]
            dica = ""
            if notas and notas[0][0] >= 0.55:
                j = notas[0][1]
                dica = (trad(" O trecho mais parecido que existe no arquivo é:\n")
                        + "\n".join(linhas[j:j + min(len(alvo), 12)]))
            return None, (trad("o trecho SEARCH que começa com \"{primeira}\" não existe no arquivo "
                               "(tem de ser copiado exatamente como está).", primeira=primeira) + dica)
    i = achados[0]
    # O SEARCH não era cópia exata. Para não levar para o arquivo os erros de cópia do modelo,
    # aplica-se só a DIFERENÇA entre o SEARCH e o REPLACE dele: as linhas que ele não mudou
    # ficam como estão no arquivo de verdade; entram só as linhas que ele trocou ou acrescentou.
    reais = linhas[i:i + len(alvo)]
    recuo_real = re.match(r"[ \t]*", reais[0]).group(0)
    recuo_modelo = re.match(r"[ \t]*", next((l for l in busca.split("\n") if l.strip()), "")).group(0)

    def recuar(l: str) -> str:
        if recuo_real != recuo_modelo and l.startswith(recuo_modelo) and l.strip():
            return recuo_real + l[len(recuo_modelo):]
        return l

    troca_l = troca.split("\n")
    while troca_l and troca_l[-1].strip() == "" and len(troca_l) > 1:
        troca_l.pop()
    while len(troca_l) > 1 and troca_l[0].strip() == "":
        troca_l.pop(0)
    novas: list[str] = []
    casador = difflib.SequenceMatcher(None, alvo, [l.strip() for l in troca_l], autojunk=False)
    def remendar(real: str, buscada: str, nova: str) -> str:
        """Aplica na linha REAL só o pedaço que o modelo mudou entre a linha buscada e a nova.

        Ex.: real `this.timeout = const Duration(seconds: 20),`, o modelo copiou sem o `this.`
        e trocou 20 por 40. Em vez de gravar a linha do modelo (que perderia o `this.`), troca-se
        só `20` por `40` na linha real."""
        b, n = buscada.strip(), nova.strip()
        ini = 0
        while ini < min(len(b), len(n)) and b[ini] == n[ini]:
            ini += 1
        fim = 0
        while fim < min(len(b), len(n)) - ini and b[len(b) - 1 - fim] == n[len(n) - 1 - fim]:
            fim += 1
        velho, novo = b[ini:len(b) - fim], n[ini:len(n) - fim]
        # alarga o pedaço até ser único na linha real (um "2" sozinho apareceria várias vezes)
        while velho and real.count(velho) != 1 and (ini > 0 or fim > 0):
            if ini > 0:
                ini -= 1
            elif fim > 0:
                fim -= 1
            velho, novo = b[ini:len(b) - fim], n[ini:len(n) - fim]
        if velho and real.count(velho) == 1:
            return real.replace(velho, novo, 1)
        return recuar(nova)

    for op, a1, a2, b1, b2 in casador.get_opcodes():
        if op == "equal":
            novas += reais[a1:a2]
        elif op == "replace" and (a2 - a1) == (b2 - b1):
            novas += [remendar(reais[a1 + k], alvo[a1 + k], troca_l[b1 + k]) if reais[a1 + k].strip() != alvo[a1 + k]
                      else recuar(troca_l[b1 + k]) for k in range(a2 - a1)]
        elif op in ("replace", "insert"):
            novas += [recuar(l) for l in troca_l[b1:b2]]
    return "\n".join(linhas[:i] + novas + linhas[i + len(alvo):]), ""


# ---- verificação: a cópia editada continua de pé? ---------------------------------------
def _equilibrio(texto: str, ext: str) -> dict:
    """Contas simples que não podem mudar numa edição bem feita."""
    sem = re.sub(r"//[^\n]*|/\*.*?\*/|\{[^}$][^}]*\}" if ext in PASCAL else r"//[^\n]*|/\*.*?\*/", " ", texto, flags=re.S)
    sem = re.sub(r"'(?:[^'\n]|'')*'" if ext in PASCAL else r"\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'", "''", sem)
    conta = {"()": sem.count("(") - sem.count(")"), "[]": sem.count("[") - sem.count("]")}
    if ext in PASCAL:
        abre = len(re.findall(r"\b(?:begin|case|try|record|asm)\b", sem, re.I))
        conta["begin/end"] = abre - len(re.findall(r"\bend\b", sem, re.I))
    else:
        conta["{}"] = sem.count("{") - sem.count("}")
    return conta


PASCAL = {".pas", ".dpr", ".dpk", ".lpr", ".pp", ".inc"}


def _dart() -> str | None:
    for candidato in (shutil.which("dart"), str(Path.home() / "flutter" / "bin" / "dart.bat")):
        if candidato and Path(candidato).exists():
            return candidato
    return None


def verificar(rel: str, antes: str, depois: str, copia: Path) -> list[str]:
    """Problemas encontrados na versão editada (lista vazia = passou)."""
    ext = Path(rel).suffix.lower()
    problemas = []
    if ext == ".py":
        try:
            ast.parse(depois)
        except SyntaxError as exc:
            problemas.append(trad("erro de sintaxe Python na linha {linha}: {msg}", linha=exc.lineno, msg=exc.msg))
    elif ext == ".json":
        try:
            json.loads(depois)
        except ValueError as exc:
            problemas.append(trad("JSON inválido: {erro}", erro=exc))
    elif ext in (".js", ".mjs", ".cjs") and shutil.which("node"):
        r = subprocess.run(["node", "--check", str(copia)], capture_output=True, text=True, timeout=30,
                           creationflags=0x08000000)
        if r.returncode != 0:
            problemas.append(trad("erro de sintaxe JavaScript: {erro}",
                                  erro=(r.stderr.strip().splitlines() or ["?"])[-1][:200]))
    elif ext == ".dart" and _dart():
        r = subprocess.run([_dart(), "format", "--output=none", str(copia)], capture_output=True, text=True,
                           timeout=60, creationflags=0x08000000)
        if r.returncode != 0:
            problemas.append(trad("erro de sintaxe Dart: {erro}", erro=(r.stdout + r.stderr).strip()[:300]))
    # (num arquivo novo não há "antes" para comparar: uma unit Pascal termina com um 'end.' a mais)
    if antes.strip() and ext not in (".md", ".txt", ".json", ".yaml", ".yml", ".html", ".htm", ".xml", ".css", ".scss", ".py"):
        a, d = _equilibrio(antes, ext), _equilibrio(depois, ext)
        for chave in a:
            if a[chave] != d[chave]:
                problemas.append(trad("o equilíbrio de {chave} mudou ({antes} para {depois}): "
                                      "provavelmente ficou um bloco aberto ou fechado a mais",
                                      chave=chave, antes=f"{a[chave]:+d}", depois=f"{d[chave]:+d}"))
    if ext in PASCAL and re.search(r"\bend\.\s*$", antes.strip(), re.I) and not re.search(r"\bend\.\s*$", depois.strip(), re.I):
        problemas.append(trad("o arquivo deixou de terminar com 'end.'"))
    if ext in PASCAL:
        def corpos_na_interface(texto: str) -> int:
            m = re.search(r"^\s*interface\b(.*?)^\s*implementation\b", texto, re.S | re.M | re.I)
            return len(re.findall(r"\bbegin\b", m.group(1), re.I)) if m else 0

        def declaradas_sem_corpo(texto: str) -> list[str]:
            m = re.search(r"^\s*interface\b(.*?)^\s*implementation\b(.*)", texto, re.S | re.M | re.I)
            if not m:
                return []
            soltas = re.findall(r"^(?:function|procedure)\s+(\w+)", m.group(1), re.M | re.I)
            return [n for n in soltas if not re.search(r"\b(?:function|procedure)\s+" + n + r"\b", m.group(2), re.I)]

        if corpos_na_interface(depois) > corpos_na_interface(antes):
            problemas.append(trad("há código com 'begin' na seção interface: na interface vai só a declaração "
                                  "(uma linha terminada em ;) e o corpo vai depois de 'implementation'"))
        faltam = [n for n in declaradas_sem_corpo(depois) if n not in declaradas_sem_corpo(antes)]
        if faltam:
            problemas.append(trad("{nomes} foi declarada na interface mas não foi implementada "
                                  "depois de 'implementation'", nomes=", ".join(faltam)))
    if antes.strip() and len(depois) < len(antes) * 0.5:
        problemas.append(trad("o arquivo encolheu para menos da metade: parece que o modelo cortou código"))
    return problemas


def imports_inexistentes(rel: str, depois: str, raiz: Path, novos: set[str]) -> list[str]:
    """Imports relativos (Dart, TypeScript, JavaScript) que apontam para arquivos que não existem."""
    ext = Path(rel).suffix.lower()
    if ext == ".dart":
        alvos = re.findall(r"^\s*(?:import|export|part)\s+'((?!dart:|package:)[^']+)'", depois, re.M)
        sufixos = [""]
    elif ext in (".ts", ".tsx", ".js", ".jsx", ".mjs"):
        alvos = re.findall(r"(?:from|import)\s+['\"](\.{1,2}/[^'\"]+)['\"]", depois)
        sufixos = ["", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".json", "/index.ts", "/index.tsx", "/index.js"]
    else:
        return []
    faltam = []
    base = (raiz / rel).parent
    for alvo in alvos:
        achou = False
        for s in sufixos:
            candidato = (base / (alvo + s))
            try:
                rel_c = candidato.resolve().relative_to(raiz.resolve()).as_posix()
            except (OSError, ValueError):
                rel_c = ""
            if candidato.is_file() or rel_c in novos:
                achou = True
                break
        if not achou:
            faltam.append(alvo)
    return faltam


def _flutter() -> str | None:
    for candidato in (shutil.which("flutter"), str(Path.home() / "flutter" / "bin" / "flutter.bat")):
        if candidato and Path(candidato).exists():
            return candidato
    return None


TESTE_DE_FUMACA = """// Gerado pela oficina do LaLa: abre a tela nova e toca no que for tocável.
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:{pacote}/{arquivo}';
{import_l10n}
void main() {{
  testWidgets('a tela nova abre e aguenta toques', (tester) async {{
    await tester.pumpWidget(MaterialApp({delegados}home: const {classe}()));
    await tester.pump(const Duration(milliseconds: 400));
    expect(tester.takeException(), isNull, reason: 'erro ao ABRIR a tela');
    expect(find.byType(Scaffold), findsWidgets, reason: 'a tela não tem Scaffold');
    // Toca até 12 vezes em botões e opções, sempre no primeiro que existir de cada tipo,
    // para pegar erros que só aparecem depois de usar a tela (lista fora do limite, null...).
    bool tocavel(Widget w) =>
        w is ElevatedButton || w is FilledButton || w is OutlinedButton || w is TextButton ||
        w is IconButton || w is ListTile || w is RadioListTile || w is CheckboxListTile ||
        w is SwitchListTile || w is InkWell || w is GestureDetector || w is FloatingActionButton;
    for (var volta = 0; volta < 12; volta++) {{
      final achados = find.byWidgetPredicate(tocavel);
      final total = achados.evaluate().length;
      if (total == 0) break;
      await tester.tap(achados.at(volta % total), warnIfMissed: false);
      await tester.pump(const Duration(milliseconds: 250));
      expect(tester.takeException(), isNull, reason: 'erro depois do toque número ${{volta + 1}}');
    }}
  }});
}}
"""


def testar_tela_flutter(raiz: Path, pasta: Path, item: dict) -> list[str]:
    """Abre a tela nova num teste de widget do Flutter e toca nos botões dela.

    Pega o que o analisador não pega: erro ao desenhar a tela ou ao usá-la. Corre numa cópia
    em <pasta>/fumaca, sem rede (--no-pub), e não toca no projeto. Devolve os problemas
    (lista vazia = passou, ou não era uma tela, ou o Flutter não está disponível)."""
    flutter = _flutter()
    config = raiz / ".dart_tool" / "package_config.json"
    rel = item["rel"]
    m = re.search(r"class\s+([A-Z]\w*)\s+extends\s+(?:StatelessWidget|StatefulWidget)\b", item["depois"])
    if not flutter or not m or not rel.startswith("lib/") or not config.exists():
        return []
    try:
        pubspec = (raiz / "pubspec.yaml").read_text(encoding="utf-8")
        nome = re.search(r"^name:\s*(\w+)", pubspec, re.M).group(1)
        pacotes = json.loads(config.read_text(encoding="utf-8"))
    except (OSError, AttributeError, ValueError):
        return []
    if not any(p.get("name") == "flutter_test" for p in pacotes.get("packages", [])):
        return []
    copia = pasta / "fumaca"
    try:
        shutil.copytree(raiz / "lib", copia / "lib")
        # pubspec mínimo: sem imagens nem fontes (não estão na cópia) e sem geração de traduções
        (copia / "pubspec.yaml").write_text(
            f"name: {nome}\npublish_to: none\nenvironment:\n  sdk: '>=3.0.0 <4.0.0'\n"
            "dependencies:\n  flutter:\n    sdk: flutter\ndev_dependencies:\n  flutter_test:\n    sdk: flutter\n"
            "flutter:\n  uses-material-design: true\n", encoding="utf-8")
        for p in pacotes.get("packages", []):
            uri = str(p.get("rootUri", ""))
            if not uri.startswith("file:") and uri not in ("../", ".."):
                p["rootUri"] = (config.parent / uri).resolve().as_uri()
        (copia / ".dart_tool").mkdir(parents=True, exist_ok=True)
        (copia / ".dart_tool" / "package_config.json").write_text(json.dumps(pacotes), encoding="utf-8")
        for extra in ("package_graph.json", "version"):  # o `flutter test` também lê estes
            if (config.parent / extra).exists():
                shutil.copy2(config.parent / extra, copia / ".dart_tool" / extra)
        if (raiz / "pubspec.lock").exists():
            shutil.copy2(raiz / "pubspec.lock", copia / "pubspec.lock")
        gravar_texto(copia / rel, item["depois"], "utf-8", "\n")
        import_l10n, delegados = "", ""
        l10n = copia / "lib" / "l10n" / "app_localizations.dart"
        if l10n.exists():
            classe_l10n = re.search(r"abstract class (\w+)", l10n.read_text(encoding="utf-8", errors="replace"))
            if classe_l10n:
                import_l10n = f"import 'package:{nome}/l10n/app_localizations.dart';\n"
                delegados = (f"localizationsDelegates: {classe_l10n.group(1)}.localizationsDelegates, "
                             f"supportedLocales: {classe_l10n.group(1)}.supportedLocales, ")
        (copia / "test").mkdir(exist_ok=True)
        (copia / "test" / "oficina_fumaca_test.dart").write_text(TESTE_DE_FUMACA.format(
            pacote=nome, arquivo=rel[len("lib/"):], classe=m.group(1), import_l10n=import_l10n,
            delegados=delegados), encoding="utf-8")
        r = subprocess.run([flutter, "test", "--no-pub", "test/oficina_fumaca_test.dart"], cwd=str(copia),
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=420,
                           creationflags=0x08000000)
    except (OSError, subprocess.TimeoutExpired) as exc:
        shutil.rmtree(copia, ignore_errors=True)
        return [] if isinstance(exc, OSError) else [trad("o teste de abrir a tela não terminou em 7 minutos")]
    shutil.rmtree(copia, ignore_errors=True)
    if r.returncode == 0:
        return []
    saida = r.stdout + "\n" + r.stderr
    try:  # fica guardado para se poder ver por que um teste falhou (ou por que não rodou)
        PASTA_OFICINA.mkdir(parents=True, exist_ok=True)
        (PASTA_OFICINA / "ultimo_teste_de_tela.log").write_text(saida[-12000:], encoding="utf-8")
    except OSError:
        pass
    da_tela = (re.search(r"Some tests failed|The following .+? was thrown|tests? failed", saida)
               or re.search(re.escape(rel[len("lib/"):]) + r":\d+:\d+: Error", saida))
    if not da_tela:
        return []  # a ferramenta é que não conseguiu rodar: não é culpa da tela, não vira "problema"
    motivo = re.search(r"erro (?:ao ABRIR a tela|depois do toque número \d+)|a tela não tem Scaffold", saida)
    excecao = re.search(r"The following (.+?) was thrown (.+?):\s*\n(.+?)\n", saida, re.S)
    onde = re.search(r"package:" + re.escape(nome) + r"/" + re.escape(rel[len("lib/"):]) + r":(\d+)", saida)
    real = re.search(r"Actual:\s*(.+?)(?:\n\s*(?:Which:|\n|package:|When the exception))", saida, re.S)
    if real and "TestFailure" in (excecao.group(1) if excecao else "TestFailure"):
        # o teste esperava "nenhum erro" e a tela lançou este:
        texto = trad("a tela lançou {erro}", erro=" ".join(real.group(1).split())[:300])
    elif excecao:
        texto = (f"{excecao.group(1).strip()} {excecao.group(2).strip()}: " + " ".join(excecao.group(3).split())[:260])
    else:
        erros = [l.strip() for l in saida.splitlines() if re.search(r"Error:|error •|Failed to load|Expected:", l)]
        texto = "; ".join(erros[:3])[:400] or trad("o teste falhou sem mensagem clara")
    # O motivo vem das mensagens (em português) do teste gerado; mostra-se no idioma atual.
    motivo_txt = ""
    if motivo:
        toque = re.search(r"\d+", motivo.group(0))
        motivo_txt = (trad("erro depois do toque número {n}", n=toque.group(0)) if toque
                      else trad("a tela não tem Scaffold") if "Scaffold" in motivo.group(0)
                      else trad("erro ao ABRIR a tela")) + " — "
    linha_txt = trad(" (linha {linha} do arquivo novo)", linha=onde.group(1)) if onde else ""
    return [trad("teste que abre a tela e toca nos botões: ") + motivo_txt + texto + linha_txt]


def analisar_dart(raiz: Path, sessao: Path, arquivos: list[dict]) -> list[str]:
    """Roda o analisador do Dart numa cópia do projeto com os arquivos editados por cima.

    É o teste que mais se aproxima de compilar: acusa classe, método, import ou texto de
    tradução que não existe. O projeto de verdade não é tocado: a análise corre sobre
    <sessão>/analise e a pasta é apagada no fim. Devolve os erros (lista vazia = passou
    ou não foi possível analisar)."""
    dart = _dart()
    config = raiz / ".dart_tool" / "package_config.json"
    if not dart or not (raiz / "pubspec.yaml").exists() or not config.exists() or not (raiz / "lib").is_dir():
        return []
    copia = sessao / "analise"
    try:
        shutil.copytree(raiz / "lib", copia / "lib")
        for nome in ("pubspec.yaml", "analysis_options.yaml", "l10n.yaml"):
            if (raiz / nome).exists():
                shutil.copy2(raiz / nome, copia / nome)
        pacotes = json.loads(config.read_text(encoding="utf-8"))
        for p in pacotes.get("packages", []):
            uri = str(p.get("rootUri", ""))
            if uri.startswith("file:") or uri in ("../", ".."):
                continue  # absoluto, ou o próprio projeto (que na cópia continua sendo "../")
            p["rootUri"] = (config.parent / uri).resolve().as_uri()
        (copia / ".dart_tool").mkdir(parents=True, exist_ok=True)
        (copia / ".dart_tool" / "package_config.json").write_text(json.dumps(pacotes), encoding="utf-8")
        for a in arquivos:
            gravar_texto(copia / a["rel"], a["depois"], a["cod"], a["fim"])
        r = subprocess.run([dart, "analyze", "--format=machine", "lib"], cwd=str(copia), capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=240, creationflags=0x08000000)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        shutil.rmtree(copia, ignore_errors=True)
        return []
    mexidos = {a["rel"].lower() for a in arquivos}
    erros, outros = [], 0
    for linha in (r.stdout + "\n" + r.stderr).splitlines():
        partes = linha.split("|")
        if len(partes) < 8 or partes[0] != "ERROR":
            continue
        try:
            rel = Path(partes[3]).resolve().relative_to(copia.resolve()).as_posix()
        except (OSError, ValueError):
            rel = partes[3]
        if rel.lower() in mexidos:
            erros.append(trad("{rel} linha {linha}: {erro}", rel=rel, linha=partes[4], erro=partes[7][:170]))
        else:
            outros += 1
    shutil.rmtree(copia, ignore_errors=True)
    if outros and erros:
        erros.append(trad("(e mais {outros} erros em outros arquivos, causados pela alteração ou já existentes)",
                          outros=outros))
    elif outros:
        erros.append(trad("o analisador do Dart acusa {outros} erros em outros arquivos do projeto depois da "
                          "alteração", outros=outros))
    return erros[:12]


# ---- uma sessão de trabalho (a cópia) -----------------------------------------------------
def _sessao_pendente(projeto: dict) -> Path | None:
    pasta = PASTA_OFICINA / re.sub(r"[^a-z0-9]+", "-", _sem_acentos(projeto["nome"])).strip("-")
    if not pasta.is_dir():
        return None
    for sessao in sorted(pasta.iterdir(), reverse=True):
        if (sessao / "estado.json").exists():
            try:
                if json.loads((sessao / "estado.json").read_text(encoding="utf-8")).get("situacao") == "pendente":
                    return sessao
            except ValueError:
                continue
    return None


def _ultima_aplicada(projeto: dict) -> Path | None:
    pasta = PASTA_OFICINA / re.sub(r"[^a-z0-9]+", "-", _sem_acentos(projeto["nome"])).strip("-")
    if not pasta.is_dir():
        return None
    for sessao in sorted(pasta.iterdir(), reverse=True):
        try:
            if json.loads((sessao / "estado.json").read_text(encoding="utf-8")).get("situacao") == "aplicada":
                return sessao
        except (OSError, ValueError):
            continue
    return None


def _hash(caminho: Path) -> str:
    return hashlib.sha256(caminho.read_bytes()).hexdigest() if caminho.exists() else ""


def _resolver_caminho(raiz: Path, rel: str, busca: str, mostrados: list[str]) -> str:
    """Se o modelo errou o caminho, acha o arquivo certo entre os que lhe foram mostrados."""
    if (raiz / rel).is_file():
        return rel
    mesmo_nome = [m for m in mostrados if Path(m).name.lower() == Path(rel).name.lower()]
    if len(mesmo_nome) == 1:
        return mesmo_nome[0]
    fim = [m for m in mostrados if m.lower().endswith("/" + rel.lower())]
    if len(fim) == 1:
        return fim[0]
    if busca.strip():  # o trecho SEARCH só existe num dos arquivos mostrados?
        donos = []
        for m in mostrados:
            try:
                if _aplicar_bloco(ler_texto(raiz / m)[0], busca, busca)[0] is not None:
                    donos.append(m)
            except OSError:
                continue
        if len(donos) == 1:
            return donos[0]
    return rel


def preparar_edicao(projeto: dict, pedido: str, blocos: list[dict], mostrados: list[str] | None = None) -> dict:
    """Aplica os blocos numa cópia e verifica. Não toca no projeto.

    Devolve {"erros": [...], "arquivos": [{rel, antes, depois, novo, ...}]}."""
    raiz = Path(projeto["caminho"])
    erros, por_arquivo = [], {}
    for b in blocos:
        rel = _resolver_caminho(raiz, b["arq"].lstrip("./"), b["busca"], mostrados or [])
        alvo = (raiz / rel)
        try:
            dentro = raiz.resolve() in alvo.resolve().parents
        except OSError:
            dentro = False
        if not dentro or SEGREDOS.search(rel) or alvo.suffix.lower() not in EXTENSOES:
            erros.append(trad("{rel}: caminho recusado (fora do projeto, tipo não permitido ou arquivo de segredos)",
                              rel=rel))
            continue
        if any(p.lower() in IGNORAR_PASTAS for p in Path(rel).parts[:-1]):
            erros.append(trad("{rel}: fica numa pasta gerada (build, node_modules...), não é editada", rel=rel))
            continue
        if rel not in por_arquivo:
            if alvo.exists():
                texto, cod, fim = ler_texto(alvo)
                por_arquivo[rel] = {"rel": rel, "antes": texto, "depois": texto, "cod": cod, "fim": fim,
                                    "novo": False, "hash": _hash(alvo)}
            else:
                por_arquivo[rel] = {"rel": rel, "antes": "", "depois": "", "cod": "utf-8", "fim": "\n",
                                    "novo": True, "hash": ""}
        item = por_arquivo[rel]
        if item["novo"]:
            # Arquivo que ainda não existe: o conteúdo é o REPLACE. (Os modelos às vezes preenchem
            # o SEARCH de um arquivo novo com um comentário ou com o próprio caminho; ignora-se.)
            # Só é erro se o nome parece ser o de um arquivo existente escrito errado.
            parecidos = [m for m in (mostrados or []) if Path(m).stem.lower() == Path(rel).stem.lower()]
            if b["busca"].strip() and parecidos:
                erros.append(trad("{rel}: o arquivo não existe; você quis dizer {parecido}?", rel=rel,
                                  parecido=parecidos[0]))
            elif len(b["troca"]) > len(item["depois"]):
                item["depois"] = b["troca"] + ("" if b["troca"].endswith("\n") else "\n")
            continue
        if b.get("inteiro"):
            # arquivo reescrito por inteiro: só se o modelo viu o arquivo todo (arquivo curto)
            if len(item["antes"].split("\n")) > LINHAS_INTEIRO:
                erros.append(trad("{rel}: o arquivo é grande demais para ser reescrito inteiro; use blocos "
                                  "SEARCH/REPLACE", rel=rel))
            else:
                item["depois"] = b["troca"] + ("\n" if item["antes"].endswith("\n") else "")
            continue
        novo, motivo = _aplicar_bloco(item["depois"], b["busca"], b["troca"])
        if novo is None:
            erros.append(f"{rel}: {motivo}")
        else:
            item["depois"] = novo
    arquivos = [a for a in por_arquivo.values() if a["depois"] != a["antes"]]
    if len(arquivos) > MAX_EDITADOS:
        erros.append(trad("a alteração mexe em {n} arquivos; o limite por pedido é {limite}", n=len(arquivos),
                          limite=MAX_EDITADOS))
    if not arquivos and not erros:
        erros.append(trad("os blocos não mudam nada"))
    return {"arquivos": arquivos, "erros": erros}


def gravar_copia(projeto: dict, pedido: str, edicao: dict, explicacao_txt: str) -> tuple[Path, list[str]]:
    """Grava a cópia editada, o original e o diff na oficina; verifica a cópia."""
    nome = re.sub(r"[^a-z0-9]+", "-", _sem_acentos(projeto["nome"])).strip("-")
    sessao = PASTA_OFICINA / nome / time.strftime("%Y%m%d-%H%M%S")
    problemas, registro, diffs = [], [], []
    for a in edicao["arquivos"]:
        copia = sessao / "editado" / a["rel"]
        gravar_texto(copia, a["depois"], a["cod"], a["fim"])
        if not a["novo"]:
            gravar_texto(sessao / "original" / a["rel"], a["antes"], a["cod"], a["fim"])
        for p in verificar(a["rel"], a["antes"], a["depois"], copia):
            problemas.append(f"{a['rel']}: {p}")
        diffs.append("".join(difflib.unified_diff(
            a["antes"].splitlines(keepends=True), a["depois"].splitlines(keepends=True),
            "a/" + a["rel"], "b/" + a["rel"], n=2)))
        registro.append({"rel": a["rel"], "novo": a["novo"], "hash": a["hash"], "cod": a["cod"], "fim": a["fim"]})
    raiz = Path(projeto["caminho"])
    novos = {a["rel"] for a in edicao["arquivos"] if a["novo"]}
    for a in edicao["arquivos"]:
        for alvo in imports_inexistentes(a["rel"], a["depois"], raiz, novos):
            problemas.append(f"{a['rel']}: " + trad("importa '{alvo}', um arquivo que não existe no projeto", alvo=alvo))
    analisado = False
    if any(a["rel"].lower().endswith(".dart") for a in edicao["arquivos"]):
        erros_dart = analisar_dart(raiz, sessao, edicao["arquivos"])
        analisado = _dart() is not None and (raiz / ".dart_tool" / "package_config.json").exists()
        problemas += [trad("analisador do Dart: {erro}", erro=e) for e in erros_dart]
    (sessao / "analisado.txt").write_text("dart" if analisado else "", encoding="utf-8")
    (sessao / "alteracao.diff").write_text("\n".join(diffs), encoding="utf-8")
    (sessao / "estado.json").write_text(json.dumps(
        {"situacao": "pendente", "projeto": projeto["nome"], "raiz": projeto["caminho"], "pedido": pedido,
         "explicacao": explicacao_txt, "arquivos": registro, "problemas": problemas}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    return sessao, problemas


def resumo_da_sessao(sessao: Path, problemas: list[str], tentativas: int) -> str:
    estado = json.loads((sessao / "estado.json").read_text(encoding="utf-8"))
    diff = (sessao / "alteracao.diff").read_text(encoding="utf-8")
    mais = sum(1 for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++"))
    menos = sum(1 for l in diff.splitlines() if l.startswith("-") and not l.startswith("---"))
    linhas = [trad("**Alteração preparada numa cópia** — projeto {projeto}", projeto=estado["projeto"]), ""]
    for a in estado["arquivos"]:
        linhas.append(f"- `{a['rel']}`" + (trad(" (arquivo novo)") if a["novo"] else ""))
    linhas.append(trad("\n{mais} linhas a mais, {menos} a menos", mais=mais, menos=menos)
                  + (trad(", na {tentativas}.ª tentativa", tentativas=tentativas) if tentativas > 1 else "") + ".")
    existentes = [a for a in estado["arquivos"] if not a["novo"]]
    if len(existentes) > 1:
        linhas.append(trad("\n**Atenção: a alteração mexe em {n} arquivos.** Nos testes, o modelo às vezes "
                           "acertou o pedido e acrescentou mudanças que ninguém pediu em outro arquivo. Confira cada "
                           "arquivo do diff; se um deles não fizer sentido, use `/descartar` e peça de novo citando "
                           "só o que quer mudar.", n=len(existentes)))
    if problemas:
        linhas.append(trad("\n**A verificação achou problemas (não recomendo aplicar):**"))
        linhas += [f"- {p}" for p in problemas[:6]]
    else:
        if (sessao / "analisado.txt").exists() and (sessao / "analisado.txt").read_text(encoding="utf-8") == "dart":
            linhas.append(trad("\nVerificação: os blocos casaram com o código e o **analisador do Dart não achou "
                               "erros** numa cópia do projeto com a alteração. Ainda falta você rodar o app e "
                               "testar a tela."))
        else:
            linhas.append(trad("\nVerificação: os blocos casaram com o código e os testes de sintaxe e de equilíbrio "
                               "de blocos passaram. Isso não substitui compilar e testar o projeto."))
    corte = "\n".join(diff.splitlines()[:70])
    linhas.append(f"\n```diff\n{corte}\n```"
                  + (trad("\n(diff cortado; o completo está na oficina)") if len(diff.splitlines()) > 70 else ""))
    if estado.get("explicacao"):
        linhas.append("\n" + estado["explicacao"])
    linhas.append(trad("\nO projeto ainda não foi tocado. **`/aplicar`** grava (com backup) · **`/descartar`** "
                       "joga fora."))
    return "\n".join(linhas)


# ---- comandos sem modelo --------------------------------------------------------------------
AJUDA = N_(
    "**Oficina de código**\n\n"
    "- `/projetos` — projetos cadastrados e qual está ativo. `/projetos procurar` lista as pastas "
    "que posso cadastrar.\n"
    "- `/projeto adicionar Meu Site = C:\\Projetos\\MeuSite` — cadastra. `/projeto meu site` — ativa.\n"
    "- `/codar <o que mudar>` — acho os arquivos, edito uma **cópia**, verifico e mostro o diff.\n"
    "- `/aplicar` — grava a alteração no projeto, guardando backup. `/desfazer` — restaura o backup.\n"
    "- `/descartar` — joga a cópia fora.\n\n"
    "Não apago arquivos, não mexo em segredos (.env, chaves), não faço commit nem rodo o projeto."
)


def comando(pedido: str, canal: str = "pc") -> str | None:
    s = pedido.strip()
    baixo = _sem_acentos(s)
    if baixo in ("/oficina", "/codar", "/codigo"):
        return trad(AJUDA)
    cfg = _config()
    if baixo == "/projetos":
        if not cfg["projetos"]:
            return trad("Nenhum projeto cadastrado. Veja as pastas com `/projetos procurar` e cadastre com "
                        "`/projeto adicionar Nome = C:\\caminho\\da\\pasta`.")
        linhas = [trad("**Projetos cadastrados**"), ""]
        for p in cfg["projetos"]:
            nome = trad("**{nome}** (ativo)", nome=p["nome"]) if p["nome"] == cfg.get("ativo") else p["nome"]
            linhas.append(f"- {nome} — `{p['caminho']}`")
        return "\n".join(linhas) + trad("\n\nPara ativar outro: `/projeto <nome>`.")
    if baixo == "/projetos procurar":  # (/projects find e /projects search chegam assim, já normalizados)
        linhas = [trad("**Pastas que posso cadastrar** (só os nomes; não abri nenhuma)"), ""]
        for raiz in cfg["raizes"]:
            try:
                pastas = sorted(p.name for p in Path(raiz).iterdir() if p.is_dir() and not p.name.startswith("."))
            except OSError:
                continue
            linhas.append(f"`{raiz}`: " + (", ".join(pastas[:60]) or trad("(vazia)")))
        return "\n".join(linhas) + trad("\n\nCadastre com `/projeto adicionar Nome = C:\\caminho\\da\\pasta`.")
    # Subcomandos em português ou em inglês (adicionar/add, remover/remove).
    m = re.match(r"^/projeto\s+(?:adicionar|add)\s+(.{2,50}?)\s*=\s*(.+)$", s, re.I)
    if m:
        nome, caminho = m.group(1).strip(), Path(m.group(2).strip().strip('"'))
        if not caminho.is_dir():
            return trad("Não achei a pasta `{caminho}`.", caminho=caminho)
        if not _dentro_das_raizes(caminho, cfg["raizes"]):
            raizes = ", ".join(f"`{r}`" for r in cfg["raizes"])
            return trad("Só cadastro pastas dentro de: {raizes}. (A lista fica em `projetos.json`, na pasta "
                        "`.openjarvis`.)", raizes=raizes)
        cfg["projetos"] = [p for p in cfg["projetos"] if _sem_acentos(p["nome"]) != _sem_acentos(nome)]
        cfg["projetos"].append({"nome": nome, "caminho": str(caminho.resolve())})
        cfg["ativo"] = nome
        _gravar_config(cfg)
        quantos = len(arquivos_do_projeto(caminho))
        return trad("Projeto **{nome}** cadastrado e ativo: {quantos} arquivos de código legíveis em `{caminho}`. "
                    "Se for uma pasta de documentos (PDF, Word, Excel), rode `/indexar` para eu poder consultá-los.",
                    nome=nome, quantos=quantos, caminho=caminho)
    m = re.match(r"^/projeto\s+(?:remover|remove)\s+(.{2,50})$", s, re.I)
    if m:
        alvo = _achar_projeto(m.group(1), cfg)
        if not alvo:
            return trad("Não achei esse projeto. Veja `/projetos`.")
        cfg["projetos"] = [p for p in cfg["projetos"] if p is not alvo]
        if cfg.get("ativo") == alvo["nome"]:
            cfg["ativo"] = ""
        _gravar_config(cfg)
        return trad("Tirei **{nome}** da lista (a pasta do projeto não foi tocada).", nome=alvo["nome"])
    m = re.match(r"^/projeto\s+(.{2,50})$", s, re.I)
    if m:
        alvo = _achar_projeto(m.group(1), cfg)
        if not alvo:
            return trad("Não achei esse projeto (ou o nome serve para mais de um). Veja `/projetos`.")
        cfg["ativo"] = alvo["nome"]
        _gravar_config(cfg)
        return trad("Projeto ativo: **{nome}** (`{caminho}`).", nome=alvo["nome"], caminho=alvo["caminho"])
    if baixo not in ("/aplicar", "/desfazer", "/descartar"):
        return None
    projeto = projeto_ativo()
    if projeto is None:
        return trad("Não há projeto ativo. Veja `/projetos`.")
    if baixo == "/desfazer":
        sessao = _ultima_aplicada(projeto)
        if sessao is None:
            return trad("Não há alteração aplicada para desfazer neste projeto.")
        estado = json.loads((sessao / "estado.json").read_text(encoding="utf-8"))
        raiz = Path(estado["raiz"])
        for a in estado["arquivos"]:
            destino = raiz / a["rel"]
            if a["novo"]:
                # arquivo criado pela alteração: sai do projeto, mas fica guardado na oficina
                if destino.exists() and _hash(destino) == _hash(sessao / "editado" / a["rel"]):
                    destino.unlink()
            else:
                shutil.copy2(sessao / "backup" / a["rel"], destino)
        estado["situacao"] = "desfeita"
        (sessao / "estado.json").write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding="utf-8")
        return trad("Desfeito: restaurei {arquivos} como estavam antes da alteração.",
                    arquivos=", ".join(f"`{a['rel']}`" for a in estado["arquivos"]))
    sessao = _sessao_pendente(projeto)
    if sessao is None:
        return trad("Não há alteração preparada. Use `/codar <o que mudar>`.")
    estado = json.loads((sessao / "estado.json").read_text(encoding="utf-8"))
    if baixo == "/descartar":
        estado["situacao"] = "descartada"
        (sessao / "estado.json").write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding="utf-8")
        return trad("Cópia descartada. O projeto não foi tocado.")
    raiz = Path(estado["raiz"])
    for a in estado["arquivos"]:  # o original mudou desde que a cópia foi feita?
        if _hash(raiz / a["rel"]) != a["hash"]:
            return trad("Não apliquei: `{rel}` mudou no projeto depois que preparei a cópia. "
                        "Use `/descartar` e peça de novo.", rel=a["rel"])
    for a in estado["arquivos"]:
        destino = raiz / a["rel"]
        if not a["novo"]:
            guarda = sessao / "backup" / a["rel"]
            guarda.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(destino, guarda)
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(sessao / "editado" / a["rel"], destino)
    estado["situacao"] = "aplicada"
    (sessao / "estado.json").write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding="utf-8")
    aviso = (trad("\n\n**Atenção:** a verificação tinha achado problemas nesta alteração.")
             if estado.get("problemas") else "")
    return trad("Aplicado em {arquivos}. Guardei o backup dos originais; **`/desfazer`** restaura.{aviso}\n\n"
                "Compile e teste o projeto: eu não rodo o projeto nem faço commit.",
                arquivos=", ".join(f"`{a['rel']}`" for a in estado["arquivos"]), aviso=aviso)
