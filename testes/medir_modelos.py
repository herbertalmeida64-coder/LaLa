"""Mede os modelos de conversa nas três funções do IDE: conversa, formulário a partir de descrição e
pesquisa na biblioteca. É trabalho pesado: só com a vez na máquina.

Uso:
  python medir_modelos.py --listar
      só confere que os modelos já estão no Ollama (não carrega nenhum, não descarrega nada)
  python medir_modelos.py --saida <tabela.md> [--gui <LaLa\\gui> --biblioteca <dartrad> --perfil <perfil>]
                          [--catalogo <catalogo.txt>] [--modelos a,b,c]

- Fala só com o Ollama em 127.0.0.1:11434. Nunca chama "ollama pull".
- Memória de vídeo: o size_vram do /api/ps com o modelo carregado (contexto 8192, como o LaLa).
- Formulário: o pedido de sistema do DartRAD (lib/assistant/form_from_description.dart). O catálogo de
  componentes é gerado em Dart pelo DartRAD; sem --catalogo, o pedido vai sem ele e a tabela diz isso.
  Válido = um objeto JSON que se lê e traz uma lista "componentes" não vazia (como o parseFormSpec);
  com o catálogo, conta-se também a parte dos tipos que existem nele.
- Biblioteca: a busca do rag.py (o embedding é o mesmo para todos) e a resposta com os trechos.
"""
from __future__ import annotations

import argparse, json, os, re, statistics, sys, time, urllib.request
from pathlib import Path

OLLAMA = "http://127.0.0.1:11434"
MODELOS = ("qwen3.5:9b-q4_K_M", "qwen3.5:2b-q4_K_M", "qwen3:4b")
CTX = 8192

PERGUNTAS = (
    "Como ponho um botão que grava os dados de um formulário?",
    "Qual a diferença entre um TPanel e um TScrollBox?",
    "Como mostro uma mensagem de confirmação antes de apagar um registo?",
    "Como faço um campo de texto que só aceita números?",
    "Como passo dados de um formulário para outro?",
)
DESCRICOES = (
    "Ecrã de entrada com e-mail, palavra-passe com olho para mostrar, botão Entrar e uma ligação 'Esqueci a palavra-passe'.",
    "Formulário de contacto com nome, telefone, e-mail, uma caixa de mensagem com várias linhas e botão Enviar.",
    "Definições com três interruptores (notificações, modo escuro, sons) e um botão Guardar.",
    "Lista de produtos com caixa de pesquisa por cima e um botão para adicionar.",
    "Encomenda com produto, quantidade, preço unitário, o total calculado e botões Confirmar e Cancelar.",
)
CONSULTAS = (
    "Como ponho um olho para mostrar e esconder a palavra-passe numa caixa de texto?",
    "Como faço uma linha de lista com título, subtítulo e um interruptor?",
    "Como deixo o utilizador escolher uma cor numa caixa de diálogo?",
)
SISTEMA_FORM = """És o desenhador de formulários do DartRAD Studio (IDE ao estilo Delphi que gera apps Flutter).
Recebes a descrição de um ecrã e respondes SÓ com um objeto JSON, sem texto à volta, assim:
{
  "caption": "Título do formulário",
  "componentes": [
    {"tipo": "TScrollBox", "nome": "ScrollCorpo", "propriedades": {"Align": "alClient"}, "filhos": [
      {"tipo": "TLabel", "nome": "LabelTitulo", "propriedades": {"Caption": "Novo contacto", "Font.Size": 20, "Font.Bold": true}},
      {"tipo": "TEdit", "nome": "EditNome", "propriedades": {"TextHint": "Nome"}},
      {"tipo": "TButton", "nome": "BtnGravar", "propriedades": {"Caption": "Gravar"}}
    ]}
  ],
  "eventos": [
    {"componente": "BtnGravar", "evento": "OnClick", "codigo": "if (editNome.text.trim().isEmpty) {\\n  editNome.errorText = 'Obrigatório';\\n  return;\\n}\\nshowSnackBar('Gravado');"}
  ]
}
Regras:
- Usa só os tipos, propriedades e eventos da lista abaixo, com os nomes exatos (Caption, TextHint, Items…).
- Ecrãs que se adaptam: um TScrollBox com Align alClient e os componentes como filhos, pela ordem em que aparecem (em coluna; Left e Top não contam). Para pôr coisas lado a lado, um TFlowPanel com Direction fdRow.
- Nomes com significado em PascalCase (EditEmail, BtnEntrar, LabelTotal).
- "codigo" é só o corpo do procedimento, em Dart. Rotinas: showMessage(msg), showSnackBar(msg), await confirmDlg(titulo, msg), close(). Depois de cada await: if (!mounted) return;
- Não inventes dados reais (pessoas, moradas, telefones): usa exemplos óbvios.

Componentes (propriedades próprias | eventos):
{catalogo}"""


def pedir(caminho: str, dados: dict | None = None, espera: int = 600) -> dict:
    req = urllib.request.Request(OLLAMA + caminho, data=json.dumps(dados).encode() if dados is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=espera) as r:  # noqa: S310 (só 127.0.0.1)
        return json.loads(r.read().decode("utf-8"))


def instalados() -> list[str]:
    return [m["name"] for m in pedir("/api/tags").get("models", [])]


def conversar(modelo: str, sistema: str, texto: str, max_tokens: int = 1024) -> tuple[str, float, float]:
    """(resposta, segundos, tokens por segundo)."""
    inicio = time.time()
    r = pedir("/api/chat", {"model": modelo, "stream": False, "think": False,
                            "options": {"num_ctx": CTX, "temperature": 0.2, "num_predict": max_tokens},
                            "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": texto}]})
    seg = time.time() - inicio
    tps = r.get("eval_count", 0) / (r.get("eval_duration", 1) / 1e9) if r.get("eval_duration") else 0.0
    return r["message"]["content"], seg, tps


def vram_gb(modelo: str) -> float:
    for m in pedir("/api/ps").get("models", []):
        if m.get("name") == modelo or m.get("model") == modelo:
            return m.get("size_vram", 0) / 1024 ** 3
    return 0.0


def descarregar_da_memoria(modelo: str) -> None:
    """Tira o modelo da memória (keep_alive 0), para a medição seguinte começar limpa. Não apaga nada."""
    try:
        pedir("/api/generate", {"model": modelo, "keep_alive": 0}, espera=60)
    except Exception:  # noqa: BLE001
        pass


def primeiro_json(texto: str) -> dict | None:
    inicio = texto.find("{")
    if inicio < 0:
        return None
    nivel, em_texto, escape = 0, False, False
    for i in range(inicio, len(texto)):
        c = texto[i]
        if em_texto:  # como o extractJsonObject do DartRAD
            if escape:
                escape = False
            elif c == "\\":
                escape = True
            elif c == '"':
                em_texto = False
            continue
        if c == '"':
            em_texto = True
        elif c == "{":
            nivel += 1
        elif c == "}":
            nivel -= 1
            if nivel == 0:
                try:
                    j = json.loads(texto[inicio:i + 1])
                except ValueError:
                    return None
                return j if isinstance(j, dict) else None
    return None


def tipos(componentes: list) -> list[str]:
    saida = []
    for c in componentes if isinstance(componentes, list) else []:
        if isinstance(c, dict):
            saida.append(str(c.get("tipo") or c.get("type") or ""))
            saida += tipos(c.get("filhos") or c.get("children") or [])
    return saida


def medir(modelo: str, args, rag, catalogo: str) -> dict:
    descarregar_da_memoria(modelo)
    conversar(modelo, "Responde em uma palavra.", "ok", 8)  # carregar
    linha = {"modelo": modelo, "vram": vram_gb(modelo)}
    sistema = "És o assistente do DartRAD Studio, um IDE ao estilo Delphi que gera apps Flutter. Responde em português."
    tempos, tps = [], []
    for p in PERGUNTAS:
        _, s, t = conversar(modelo, sistema, p)
        tempos.append(s), tps.append(t)
    linha["conversa_s"], linha["tps"] = statistics.median(tempos), statistics.median(tps)
    validos, conhecidos, tempos = 0, [], []
    nomes = set(re.findall(r"^(T\w+)", catalogo, re.M))
    for d in DESCRICOES:
        texto, s, _ = conversar(modelo, SISTEMA_FORM.replace("{catalogo}", catalogo or "(sem catálogo)"),
                                f"Formulário Form1. Descrição:\n{d}\n\nResponde só com o JSON.", 3072)
        tempos.append(s)
        j = primeiro_json(texto)
        if j and isinstance(j.get("componentes") or j.get("components"), list) and (j.get("componentes") or j.get("components")):
            validos += 1
            if nomes:
                ts = [t for t in tipos(j.get("componentes") or j.get("components")) if t]
                conhecidos.append(sum(t in nomes for t in ts) / len(ts) if ts else 0)
    linha["form_validos"] = f"{validos}/{len(DESCRICOES)}"
    linha["form_tipos"] = f"{100 * statistics.mean(conhecidos):.0f}%" if conhecidos else "-"
    linha["form_s"] = statistics.median(tempos)
    if rag:
        proj = {"nome": "DartRAD Studio", "caminho": str(Path(args.biblioteca).resolve())}
        tempos = []
        for q in CONSULTAS:
            inicio = time.time()
            trechos = rag.buscar(proj, q, 4)
            contexto = "\n\n".join(str(t.get("texto", ""))[:1500] for t in trechos)
            conversar(modelo, sistema, f"Trechos da ajuda:\n{contexto}\n\nPergunta: {q}")
            tempos.append(time.time() - inicio)
        linha["biblioteca_s"] = statistics.median(tempos)
    descarregar_da_memoria(modelo)
    return linha


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--listar", action="store_true")
    a.add_argument("--saida")
    a.add_argument("--modelos", default=",".join(MODELOS))
    a.add_argument("--gui")
    a.add_argument("--biblioteca")
    a.add_argument("--perfil")
    a.add_argument("--catalogo")
    args = a.parse_args()
    modelos = [m.strip() for m in args.modelos.split(",") if m.strip()]
    tem = instalados()
    faltam = [m for m in modelos if m not in tem]
    for m in modelos:
        print(("OK   " if m in tem else "FALTA"), m)
    if faltam:
        print("Faltam modelos. Este script não os descarrega: isso pede o sim do utilizador.")
        return 2
    if args.listar:
        return 0
    if not args.saida:
        print("Falta --saida <tabela.md>.")
        return 2
    rag = None
    if args.gui and args.biblioteca and args.perfil:
        os.environ["OPENJARVIS_HOME"] = str(Path(args.perfil).resolve())
        sys.path.insert(0, str(Path(args.gui).resolve()))
        import rag as _rag  # noqa: PLC0415
        rag = _rag
    catalogo = Path(args.catalogo).read_text(encoding="utf-8") if args.catalogo else ""
    linhas, falhas = [], []
    for m in modelos:
        try:  # uma falha num modelo não perde as medições dos outros
            linhas.append(medir(m, args, rag, catalogo))
        except Exception as exc:  # noqa: BLE001
            falhas.append(f"{m}: {type(exc).__name__}: {exc}")
            descarregar_da_memoria(m)
    tabela = ["| Modelo | Vídeo (GB) | Conversa (s, mediana) | Tokens/s | Formulários válidos | Tipos no catálogo "
              "| Formulário (s) | Biblioteca (s) |", "|---|---|---|---|---|---|---|---|"]
    tabela += [f"| {f} | falhou |||||||" for f in falhas]
    for x in linhas:
        tabela.append(f"| {x['modelo']} | {x['vram']:.1f} | {x['conversa_s']:.1f} | {x['tps']:.0f} | {x['form_validos']} "
                      f"| {x['form_tipos']} | {x['form_s']:.1f} | {x.get('biblioteca_s', float('nan')):.1f} |")
    nota = "" if catalogo else "\n\nSem --catalogo: o pedido do formulário foi sem a lista de componentes do DartRAD.\n"
    Path(args.saida).write_text("\n".join(tabela) + nota + "\n", encoding="utf-8")
    print("\n".join(tabela) + nota)
    return 0


if __name__ == "__main__":
    sys.exit(main())
