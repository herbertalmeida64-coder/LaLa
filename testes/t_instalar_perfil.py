"""O Instalar.ps1 entende -Perfil e -Modelo, sugere o modelo pela placa e não instala nada com -SoVerificar?

Uso: python t_instalar_perfil.py <raiz do LaLa>
Copia o Instalar.ps1 para pastas temporárias com o mínimo que ele procura (OpenJarvis\\pyproject.toml e
gui\\jarvis_gui.pyw vazios) e corre só o -SoVerificar: não cria ambiente, não baixa modelos nem a voz.
"""
import atexit, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

raiz = Path(sys.argv[1]).resolve()
ps1 = raiz / "empacotar" / "Instalar.ps1"
ok = []


def confere(nome, cond, extra=""):
    ok.append(bool(cond))
    print(("OK   " if cond else "FALHA"), nome, ("  [" + str(extra)[:400] + "]") if not cond else "", flush=True)


def pasta_falsa(perfil_txt=None):
    base = Path(tempfile.mkdtemp(prefix="lala_t_inst_"))
    atexit.register(shutil.rmtree, base, ignore_errors=True)  # nada fica no TEMP
    (base / "OpenJarvis").mkdir()
    (base / "OpenJarvis" / "pyproject.toml").write_text("", encoding="utf-8")
    (base / "gui").mkdir()
    (base / "gui" / "jarvis_gui.pyw").write_text("", encoding="utf-8")
    shutil.copy(ps1, base / "Instalar.ps1")
    if perfil_txt is not None:
        (base / "perfil.txt").write_text(perfil_txt, encoding="utf-8")
    return base


def correr(base, *args, perfil_setup=None):
    """perfil_setup: o valor de DARTRAD_LALA_PERFIL, que o DartRAD Setup passa ao Instalar.cmd (None = ausente)."""
    env = {k: v for k, v in os.environ.items() if k != "DARTRAD_LALA_PERFIL"}
    if perfil_setup is not None:
        env["DARTRAD_LALA_PERFIL"] = perfil_setup
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                        str(base / "Instalar.ps1"), "-SoVerificar", "-Idioma", "pt", *args], env=env,
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
                       stdin=subprocess.DEVNULL)  # uma pergunta inesperada falha logo, em vez de esperar
    return r.returncode, r.stdout + r.stderr


# --- 0. sintaxe --------------------------------------------------------------
r = subprocess.run(["powershell", "-NoProfile", "-Command",
                    "$e=$null; [void][System.Management.Automation.Language.Parser]::ParseFile("
                    f"'{ps1}', [ref]$null, [ref]$e); $e.Count"], capture_output=True, text=True, timeout=60)
confere("Instalar.ps1 sem erros de sintaxe", r.stdout.strip() == "0", r.stdout + r.stderr)
texto = ps1.read_text(encoding="utf-8-sig")
confere("o config escrito troca o default_model pelo modelo escolhido",
        texto.count('default_model = "qwen3.5:9b-q4_K_M"') == 2 and "$texto.Replace(" in texto)

# --- 1. perfil DartRAD -------------------------------------------------------
base = pasta_falsa()
codigo, saida = correr(base, "-Perfil", "DartRAD")
confere("DartRAD: termina a verificação sem erro", codigo == 0, saida[-400:])
confere("DartRAD: diz o perfil", "LaLa para o DartRAD Studio" in saida, saida[-400:])
gb = re.search(r"Mem.ria de v.deo: ([\d.,]+) GB", saida)  # o console do PowerShell não escreve em UTF-8
sugestao = re.search(r"Modelo de conversa sugerido para esta placa: (\S+)", saida)
confere("DartRAD: lê a memória de vídeo e sugere um modelo", gb and sugestao, saida[-400:])
if gb and sugestao:
    # lala-1-1-7 (DECISÃO do Líder, 11/12): o qwen3:4b por omissão; o 2b só abaixo de 4 GB (ou só processador).
    esperado = "qwen3:4b" if float(gb.group(1).replace(",", ".")) >= 4 else "qwen3.5:2b-q4_K_M"
    confere(f"DartRAD: a sugestão segue a placa ({gb.group(1)} GB -> {esperado})", sugestao.group(1) == esperado,
            sugestao.group(1))
confere("verificação: não grava o perfil.txt", not (base / "perfil.txt").exists())

# --- 2. perfil completo e o perfil guardado ----------------------------------
codigo, saida = correr(pasta_falsa())
confere("sem -Perfil e sem perfil.txt: LaLa completo", codigo == 0 and "Perfil: LaLa completo." in saida, saida[-300:])
confere("completo: não pergunta o modelo de conversa", "sugerido para esta placa" not in saida)
codigo, saida = correr(pasta_falsa("dartrad"))
confere("sem -Perfil, com perfil.txt = dartrad: fica DartRAD", "LaLa para o DartRAD Studio" in saida, saida[-300:])
codigo, saida = correr(pasta_falsa("dartrad"), "-Perfil", "Completo")
confere("-Perfil Completo ganha ao perfil.txt", "Perfil: LaLa completo." in saida, saida[-300:])
codigo, saida = correr(pasta_falsa(), "-Perfil", "Outro")
confere("perfil inválido: recusado", codigo != 0)
codigo, saida = correr(pasta_falsa(""))
confere("perfil.txt vazio: não quebra, fica completo", codigo == 0 and "Perfil: LaLa completo." in saida, saida[-300:])
codigo, saida = correr(pasta_falsa(), "-Perfil", "DartRAD", "-Modelo", "2b")
confere("-Modelo 2b aceito na verificação", codigo == 0, saida[-300:])
for m in ("4b", "9b"):
    codigo, saida = correr(pasta_falsa(), "-Perfil", "DartRAD", "-Modelo", m)
    confere(f"-Modelo {m} aceito na verificação", codigo == 0, saida[-300:])
codigo, saida = correr(pasta_falsa(), "-Perfil", "DartRAD", "-Modelo", "7b")
confere("-Modelo inválido: recusado", codigo != 0)

# --- 3. a escolha do DartRAD Setup (DARTRAD_LALA_PERFIL) ----------------------
codigo, saida = correr(pasta_falsa(), perfil_setup="DartRAD")
confere("setup: DARTRAD_LALA_PERFIL=DartRAD dá o perfil DartRAD", codigo == 0 and "LaLa para o DartRAD Studio" in saida,
        saida[-300:])
codigo, saida = correr(pasta_falsa("dartrad"), perfil_setup="Completo")
confere("setup: DARTRAD_LALA_PERFIL=Completo ganha ao perfil.txt", "Perfil: LaLa completo." in saida, saida[-300:])
for invalido in ("dartrad", "Tudo", "DartRAD;x", " "):
    codigo, saida = correr(pasta_falsa(), perfil_setup=invalido)
    confere(f"setup: valor inválido {invalido!r} ignorado, com aviso, e fica completo",
            codigo == 0 and "Ignorei DARTRAD_LALA_PERFIL" in saida and "Perfil: LaLa completo." in saida, saida[-300:])
codigo, saida = correr(pasta_falsa())
confere("setup: sem a variável, nenhum aviso dela", "DARTRAD_LALA_PERFIL" not in saida, saida[-300:])
codigo, saida = correr(pasta_falsa(), "-Perfil", "Completo", perfil_setup="DartRAD")
confere("setup: -Perfil explícito ganha à variável", "Perfil: LaLa completo." in saida, saida[-300:])

# --- 4. o resto do instalador (sem correr) ----------------------------------
confere("voz: o perfil DartRAD salta a voz", "Perfil DartRAD: sem voz" in texto)
confere("modelos: o completo pede só o 9b e o embedding, e pergunta pelos opcionais",
        "$modelos = @($conversa[$escolha], $embedding)" in texto and "Baixar também os opcionais?" in texto
        and "if (-not $dartrad -and $faltamOpc)" in texto)
confere("lala-1-1-7: o 4b é o qwen3:4b, o 9b aparece como «mais fiel» e o menu tem as três opções",
        "'4b' = @{ nome = 'qwen3:4b'" in texto and "mais fiel" in texto and "more faithful" in texto
        and "[1/2/3]" in texto)
confere("lala-1-1-7: a sugestão é o 4b a partir de 4 GB e o 2b abaixo; o 9b só por escolha",
        "function SugestaoDeModelo($gb) { if ($gb -ge 4) { return '4b' } return '2b' }" in texto)
confere("modelo: -Modelo evita a pergunta; Enter fica com o sugerido",
        "if ($Modelo) { $escolha = $Modelo }" in texto and "else { $sugerido }" in texto)

# --- 5. lala-1-2-7: sem pasta Desktop, o atalho é saltado com um aviso ------
def caminho_do_atalho(pasta):
    """Corre só a função CaminhoDoAtalho do Instalar.ps1 (tirada pela árvore do parser) com esta pasta."""
    guiao = ("$a = [System.Management.Automation.Language.Parser]::ParseFile($env:LALA_T_PS1, [ref]$null, [ref]$null); "
             "$f = $a.FindAll({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] "
             "-and $n.Name -eq 'CaminhoDoAtalho' }, $true) | Select-Object -First 1; "
             "if (-not $f) { 'SEM-FUNCAO'; exit 3 }; . ([scriptblock]::Create($f.Extent.Text)); "
             "$r = CaminhoDoAtalho $env:LALA_T_PASTA; if ($null -eq $r) { 'NULO' } else { $r }")
    env = dict(os.environ, LALA_T_PS1=str(ps1), LALA_T_PASTA=pasta)
    r = subprocess.run(["powershell", "-NoProfile", "-Command", guiao], env=env, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=60, stdin=subprocess.DEVNULL)
    return r.stdout.strip()


area = Path(tempfile.mkdtemp(prefix="lala_t_atalho_ "))  # com espaço no nome, como «Área de Trabalho»
atexit.register(shutil.rmtree, area, ignore_errors=True)
confere("atalho: pasta vazia ('') dá nulo", caminho_do_atalho("") == "NULO", caminho_do_atalho(""))
sumida = str(area / "nao-existe")
confere("atalho: pasta que não existe dá nulo", caminho_do_atalho(sumida) == "NULO", caminho_do_atalho(sumida))
(area / "ficheiro").write_text("", encoding="utf-8")
confere("atalho: um ficheiro no lugar da pasta dá nulo", caminho_do_atalho(str(area / "ficheiro")) == "NULO")
saida = caminho_do_atalho(str(area))
confere("atalho: pasta que existe (com espaço) dá <pasta>\\LaLa.lnk", saida == str(area / "LaLa.lnk"), saida)
confere("atalho: o passo 6 usa a função e avisa em vez de parar",
        "$atalho = CaminhoDoAtalho ([Environment]::GetFolderPath('Desktop'))" in texto
        and "if (-not $atalho) {" in texto and "sem atalho." in texto and "no shortcut." in texto
        and "Join-Path ([Environment]::GetFolderPath('Desktop'))" not in texto)

# --- 6. lala-1-2-1: a digest dos modelos -------------------------------------------------------------------
# As funções do passo 4 tiradas pela árvore do parser, com um Ollama falso: o TagsDoOllama devolve o JSON que o
# teste escolhe (LALA_T_TAGS). Nada fala com o Ollama de verdade e nada se descarrega.
D4B = re.search(r"'4b' = @\{ nome = 'qwen3:4b'; digest = '([0-9a-f]{64})'", texto)
D4B = D4B.group(1) if D4B else ""
EMB = re.search(r"nome = 'qwen3-embedding:0\.6b'; digest = '([0-9a-f]{64})'", texto)
EMB = EMB.group(1) if EMB else ""
OUTRA = "ab" * 32


def conferir(tags, config_novo, config_texto, lista="4b"):
    """Corre o ConferirModelos com o Ollama falso; devolve (saída, texto do config.toml depois)."""
    cfg = area / "config.toml"
    cfg.write_bytes(config_texto.encode("utf-8"))
    guiao = ("[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
             "$a = [System.Management.Automation.Language.Parser]::ParseFile($env:LALA_T_PS1, [ref]$null, [ref]$null); "
             "foreach ($n in 'DigestsDasTags', 'ConferirDigest', 'TirarDoDefault', 'ConferirModelos') { "
             "$f = $a.FindAll({ param($x) $x -is [System.Management.Automation.Language.FunctionDefinitionAst] "
             "-and $x.Name -eq $n }, $true) | Select-Object -First 1; if (-not $f) { \"SEM-FUNCAO $n\"; exit 3 }; "
             ". ([scriptblock]::Create($f.Extent.Text)) }; "
             "function TagsDoOllama { $env:LALA_T_TAGS }; function Msg($pt, $en) { $pt }; "
             "function Aviso($pt, $en) { \"AVISO $pt\" }; function Certo($pt, $en) { \"OK $pt\" }; "
             f"$l = @(@{{ nome = 'qwen3:4b'; digest = '{D4B}' }}, @{{ nome = 'qwen3-embedding:0.6b'; digest = '{EMB}' }}); "
             "if ($env:LALA_T_LISTA -eq 'repetido') { $l += $l[0] }; "
             "ConferirModelos $l 'qwen3:4b' $env:LALA_T_CFG ($env:LALA_T_NOVO -eq '1')")
    env = dict(os.environ, LALA_T_PS1=str(ps1), LALA_T_TAGS=tags, LALA_T_CFG=str(cfg),
               LALA_T_NOVO="1" if config_novo else "0", LALA_T_LISTA=lista)
    r = subprocess.run(["powershell", "-NoProfile", "-Command", guiao], env=env, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=60, stdin=subprocess.DEVNULL)
    return r.stdout + r.stderr, cfg.read_bytes().decode("utf-8")


def tags(**modelos):
    import json
    return json.dumps({"models": [{"name": n, "model": n, "digest": d} for n, d in modelos.items()]})


CFG = '[engine]\ndefault = "ollama"\n\n[intelligence]\ndefault_model = "qwen3:4b"\n\n[agent]\n'
LINHA = 'default_model = "qwen3:4b"'
confere("digest: cada modelo do instalador tem uma digest de 64 hexadecimais",
        D4B and EMB and len(re.findall(r"digest = (?:'[0-9a-f]{64}'|\$digest(?:9b|2b))", texto)) == 6
        and len(re.findall(r"^\$digest(?:9b|2b) = '[0-9a-f]{64}'$", texto, re.M)) == 2)
saida, cfg = conferir(tags(**{"qwen3:4b": D4B, "qwen3-embedding:0.6b": EMB}), True, CFG)
confere("digest igual: «Digest conferida» para os dois e o config.toml fica como estava",
        "OK Digest conferida: qwen3:4b" in saida and "OK Digest conferida: qwen3-embedding:0.6b" in saida
        and "AVISO" not in saida and cfg == CFG, saida)
saida, cfg = conferir(tags(**{"qwen3:4b": OUTRA, "qwen3-embedding:0.6b": EMB}), True, CFG)
confere("digest diferente: aviso com a esperada e a instalada",
        "AVISO A digest de qwen3:4b não é a esperada" in saida and f"esperada: {D4B}" in saida
        and f"instalada: {OUTRA}" in saida, saida)
confere("digest diferente, config.toml novo: o default_model fica comentado (fora do config)",
        f"\n# {LINHA}" in cfg and f"\n{LINHA}" not in cfg and "Tirei-o do default_model" in saida, cfg)
saida, cfg = conferir(tags(**{"qwen3:4b": OUTRA, "qwen3-embedding:0.6b": EMB}), False, CFG)
confere("digest diferente, config.toml que já existia: não lhe mexe e pede para conferir",
        cfg == CFG and "Confira o default_model" in saida, saida)
saida, cfg = conferir(tags(**{"qwen3:4b": OUTRA}), True, CFG.replace("\n", "\r\n"))
confere("config.toml com CRLF: a linha também fica comentada", f"\r\n# {LINHA}" in cfg and f"\r\n{LINHA}" not in cfg, cfg)
saida, cfg = conferir(tags(**{"qwen3-embedding:0.6b": EMB}), True, CFG)
confere("modelo em falta: nada sobre ele (o pull já avisou) e o config.toml fica",
        "qwen3:4b" not in saida and "OK Digest conferida: qwen3-embedding:0.6b" in saida and cfg == CFG, saida)
saida, _ = conferir(tags(**{"qwen3:4b": "sha256:" + D4B.upper(), "qwen3-embedding:0.6b": EMB}), True, CFG)
confere("digest com «sha256:» e maiúsculas conta como igual", "OK Digest conferida: qwen3:4b" in saida, saida)
saida, cfg = conferir("", True, CFG)
confere("Ollama sem resposta: aviso «ficaram por conferir» e o config.toml fica", "ficaram por conferir" in saida and cfg == CFG, saida)
saida, _ = conferir("{isto não é json", True, CFG)
confere("JSON estragado: o mesmo aviso, sem exceção", "ficaram por conferir" in saida and "Exception" not in saida, saida)
saida, _ = conferir(tags(**{"qwen3:4b": D4B, "qwen3-embedding:0.6b": EMB}), True, CFG, lista="repetido")
confere("modelo repetido na lista (o 2b nos opcionais): conferido uma vez só",
        saida.count("OK Digest conferida: qwen3:4b") == 1, saida)
confere("digest: só o Ollama local (127.0.0.1:11434) e nenhum «ollama pull» nas funções novas",
        "Invoke-WebRequest -Uri 'http://127.0.0.1:11434/api/tags'" in texto and texto.count("11434/api/tags'") == 1
        and "& ollama" not in texto[texto.index("function DigestsDasTags"):texto.index("Write-Host ''\nWrite-Host (Msg 'LaLa")])
passo4 = texto[texto.index("# ---------------------------------------------------------------- 4."):
               texto.index("# ---------------------------------------------------------------- 5.")]
confere("passo 4: confere depois dos pulls, com o config.toml que este instalador criou",
        passo4.rindex("ConferirModelos $aConferir $conversa[$escolha].nome $config $configCriado") > passo4.rindex("& ollama pull")
        and "$configCriado = $true" in texto)

print(f"{sum(ok)}/{len(ok)} certas")
sys.exit(0 if all(ok) else 1)
