"""Peças para impressão 3D (impressao3d.py): receita -> sólido (manifold3d) -> .3mf/.stl, sem janela e sem prévia.

Uso:  OpenJarvis\\.venv\\Scripts\\python.exe testes\\t_impressao3d.py <pasta gui>
Grava só num perfil temporário (OPENJARVIS_HOME), apagado no fim. A prévia do Blender tem teste próprio.
"""
import json
import math
import os
import re
import shutil
import struct
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime
from pathlib import Path

casa = Path(tempfile.mkdtemp(prefix="lala_impressao3d_"))
os.environ["OPENJARVIS_HOME"] = str(casa)
gui = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(gui))
import idioma  # noqa: E402

idioma.definir("pt")
import impressao3d as m  # noqa: E402

if m.PASTA.resolve() != casa.resolve():
    print("FALHA o módulo não usou o perfil temporário:", m.PASTA)
    sys.exit(1)

ok = []
PECAS = casa / "saida" / "pecas"
NS = "{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}"


def confere(nome, cond, extra=""):
    ok.append(bool(cond))
    print(("OK   " if cond else "FALHA"), nome, (f"-> {extra}" if extra and not cond else ""), flush=True)


def caso(nome, teste):
    """teste() devolve bool ou (bool, detalhe); exceção inesperada vira FALHA com a mensagem."""
    try:
        r = teste()
    except Exception as exc:  # noqa: BLE001
        confere(nome, False, f"{type(exc).__name__}: {exc}")
        return
    cond, extra = r if isinstance(r, tuple) else (r, "")
    confere(nome, cond, extra)


def montar(receita):
    return m.construir(receita, previa=False, motor="manifold")


def malha(receita):
    canonica, avisos = m.normalizar(receita)
    v, t = m.malha_manifold(canonica)
    return m.medidas(v, t), avisos


def lados(d):
    """A regra documentada em _Normalizador.segmentos: cordas de ~0,4 mm, de 24 a 192, múltiplo de 4."""
    n = math.ceil(math.pi * d / 0.4)
    return min(192, max(24, (n + 3) // 4 * 4))


def k(n):
    """Área do polígono regular de n lados inscrito num círculo de raio 1."""
    return n / 2 * math.sin(2 * math.pi / n)


def area(d):
    return k(lados(d)) * (d / 2) ** 2


def perto(a, b, rel=1e-3):
    return abs(a - b) <= rel * abs(b)


def mesmo_tamanho(info, esperado, tol=1e-3):
    return all(abs(a - b) <= tol for a, b in zip(info["tamanho"], esperado))


def erro_de(receita):
    try:
        m.normalizar(receita)
    except m.ErroReceita as exc:
        return str(exc)
    return ""


def confere_malha(nome, receita, volume, tamanho, rel=1e-3, tol=1e-3):
    def teste():
        info, _ = malha(receita)
        return (perto(info["volume"], volume, rel) and mesmo_tamanho(info, tamanho, tol),
                f"volume {info['volume']:.3f} (esperado {volume:.3f}), tamanho {[round(x, 3) for x in info['tamanho']]}")
    caso(nome, teste)


def pastas():
    return {p.name for p in PECAS.iterdir() if p.is_dir()} if PECAS.is_dir() else set()


CUBO20 = {"tipo": "caixa", "tamanho": [20, 20, 20]}
SUPORTE_L = {"nome": "suporte-L", "material": "PLA", "peca": {"tipo": "subtracao", "itens": [
    {"tipo": "uniao", "itens": [{"tipo": "caixa", "tamanho": [40, 30, 4]}, {"tipo": "caixa", "tamanho": [40, 4, 20]}]},
    {"tipo": "furo", "diametro": 4.5, "posicao": [10, 17, 4], "direcao": "-z"},
    {"tipo": "furo", "diametro": 4.5, "posicao": [30, 17, 4], "direcao": "-z"}]},
    "imprimir": {"orientacao": "base na mesa", "suportes": False, "preenchimento": 30},
    "notas": "furos M4 com folga (4,5 mm)"}
VOLUME_L = 40 * 30 * 4 + 40 * 4 * 16 - 2 * math.pi * 2.25 ** 2 * 4

# --- suporte em L: o exemplo da instrução, montado e gravado ------------------------------
print("-- suporte em L")
caso("o exemplo da instrução (pt) é a receita do suporte em L", lambda: m.extrair_receita(m.instrucao()) == SUPORTE_L)
try:
    info_l = montar(SUPORTE_L)
except Exception as exc:  # noqa: BLE001
    info_l = None
    confere("suporte em L montado", False, f"{type(exc).__name__}: {exc}")
caso("volume do L dentro de 0,5%", lambda: (perto(info_l["volume"], VOLUME_L, 0.005),
                                            f"{info_l['volume']:.2f} x {VOLUME_L:.2f}"))
caso("medidas exatas 40 × 30 × 20", lambda: (mesmo_tamanho(info_l, [40, 30, 20], 1e-4), str(info_l["tamanho"])))
caso("apoiada em z = 0", lambda: abs(info_l["minimo"][2]) < 1e-9)
caso("centralizada em (125, 125)", lambda: all(abs((info_l["minimo"][i] + info_l["maximo"][i]) / 2 - 125) < 1e-6
                                                for i in (0, 1)))
caso("motor manifold, sem prévia", lambda: info_l["motor"] == "manifold" and info_l["previa"] == "")


def teste_3mf():
    v, t = m.malha_manifold(info_l["canonica"])
    with zipfile.ZipFile(info_l["tmf"]) as z:
        nomes = set(z.namelist())
        integro = z.testzip() is None
        raiz = ET.fromstring(z.read("3D/3dmodel.model"))
    vertices = raiz.findall(f".//{NS}vertex")
    tris = raiz.findall(f".//{NS}triangle")
    indices = [int(tr.get(c)) for tr in tris for c in ("v1", "v2", "v3")]
    maior_x = max(float(x.get("x")) for x in vertices)
    cond = (integro and nomes == {"[Content_Types].xml", "_rels/.rels", "3D/3dmodel.model"}
            and raiz.get("unit") == "millimeter" and len(vertices) == len(v) and len(tris) == len(t)
            == info_l["triangulos"] and max(indices) < len(vertices) and abs(maior_x - info_l["maximo"][0]) < 1e-3)
    return cond, f"partes {sorted(nomes)}, vértices {len(vertices)}/{len(v)}, triângulos {len(tris)}/{len(t)}"


def teste_stl():
    dados = Path(info_l["stl"]).read_bytes()
    n = info_l["triangulos"]
    lido = m.medidas(*m.ler_stl(Path(info_l["stl"])))
    return (len(dados) == 84 + 50 * n and struct.unpack("<I", dados[80:84])[0] == n
            and perto(lido["volume"], info_l["volume"], 1e-4)), f"{len(dados)} bytes, n = {n}"


caso(".3mf é zip válido com 3 partes e contagens iguais à malha", teste_3mf)
caso(".stl binário com 84 + 50·n bytes", teste_stl)
caso("receita.json gravada e ultima() aponta a pasta", lambda: (Path(info_l["pasta"]) / "receita.json").is_file()
     and m.ultima()["pasta"] == Path(info_l["pasta"]) and m.ultima()["3mf"].is_file())

# --- pedidos que vão para o modelo (logo depois do L, que é a última peça) ------------------
print("-- pedido_com_modelo")
p = m.pedido_com_modelo
caso("/peca <x> é pedido novo", lambda: p("/peca suporte de parede 30x20 mm") ==
     {"modo": "novo", "texto": "suporte de parede 30x20 mm"})
caso("/peca ajustar <x> leva a última receita", lambda: p("/peca ajustar furos de 5 mm") ==
     {"modo": "ajustar", "texto": "furos de 5 mm", "anterior": SUPORTE_L})
caso("/PECA Ajustar (maiúsculas) também é ajuste", lambda: p("/PECA Ajustar x")["modo"] == "ajustar")
caso("/peca arquivo <caminho com aspas>", lambda: p('/peca arquivo "C:\\pecas\\minha receita.json"') ==
     {"modo": "arquivo", "caminho": "C:\\pecas\\minha receita.json"})
caso("/peca ver, /peca, /peca motor e texto comum -> None", lambda: all(
    p(x) is None for x in ("/peca ver", "/peca", "/peca motor blender", "faça uma peça para mim", "/pecas x")))

# --- cada tipo de nó, com volume e medidas conferíveis --------------------------------------
print("-- tipos de nó")
confere_malha("caixa 10 × 20 × 30", {"tipo": "caixa", "tamanho": [10, 20, 30]}, 6000, [10, 20, 30])
confere_malha("caixa com raio_cantos 5", {"tipo": "caixa", "tamanho": [40, 30, 10], "raio_cantos": 5},
              10 * (40 * 30 - (4 - math.pi) * 25), [40, 30, 10], rel=2e-3)
confere_malha("cilindro d20 h10", {"tipo": "cilindro", "diametro": 20, "altura": 10}, area(20) * 10, [20, 20, 10])
confere_malha("cone d20 -> d10, h10", {"tipo": "cilindro", "diametro": 20, "diametro_topo": 10, "altura": 10},
              10 / 3 * k(lados(20)) * (100 + 25 + 50), [20, 20, 10])
confere_malha("esfera d20", {"tipo": "esfera", "diametro": 20}, 4 / 3 * math.pi * 1000, [20, 20, 20], rel=3e-3, tol=0.05)
confere_malha("perfil 20 × 20 com furo 10 × 10", {"tipo": "perfil", "pontos": [[0, 0], [20, 0], [20, 20], [0, 20]],
                                                  "furos": [[[5, 5], [15, 5], [15, 15], [5, 15]]], "altura": 5},
              1500, [20, 20, 5])
TUBO = [[5, 0], [10, 0], [10, 10], [5, 10]]
confere_malha("revolucao: tubo r5-r10, h10", {"tipo": "revolucao", "pontos": TUBO}, k(lados(20)) * 75 * 10, [20, 20, 10])
confere_malha("revolucao de 180°", {"tipo": "revolucao", "pontos": TUBO, "angulo": 180},
              k(lados(20)) * 75 * 10 / 2, [20, 10, 10])
for direcao, posicao in (("-z", [10, 10, 20]), ("+z", [10, 10, 0]), ("+x", [0, 10, 10]),
                         ("-x", [20, 10, 10]), ("+y", [10, 0, 10]), ("-y", [10, 20, 10])):
    confere_malha(f"furo cego d4 × 5 mm em {direcao}", {"tipo": "subtracao", "itens": [CUBO20, {
        "tipo": "furo", "diametro": 4, "posicao": posicao, "direcao": direcao, "profundidade": 5}]},
        8000 - area(4) * 5, [20, 20, 20], rel=1e-5)
confere_malha("furo com \"mover\" no lugar de \"posicao\" (não move duas vezes)", {"tipo": "subtracao", "itens": [
    CUBO20, {"tipo": "furo", "diametro": 4, "mover": [10, 10, 20], "profundidade": 5}]}, 8000 - area(4) * 5,
    [20, 20, 20], rel=1e-5)
r, R, n = 1.7, 3.5, lados(7)
confere_malha("furo passante M3 escareado (D7) entrando em -x", {"tipo": "subtracao", "itens": [
    {"tipo": "caixa", "tamanho": [20, 20, 10]},
    {"tipo": "furo", "diametro": 3.4, "posicao": [20, 10, 5], "direcao": "-x", "escareado": {"diametro": 7}}]},
    4000 - k(n) * (r * r * 20 + (R - r) / 3 * (R * R + R * r + r * r) - r * r * (R - r)), [20, 20, 10], rel=1e-4)
R, n = 3.25, lados(6.5)
confere_malha("furo passante M3 com rebaixo (D6,5 × 3) entrando em +z", {"tipo": "subtracao", "itens": [
    {"tipo": "caixa", "tamanho": [20, 20, 10]},
    {"tipo": "furo", "diametro": 3.4, "posicao": [10, 10, 0], "direcao": "+z",
     "rebaixo": {"diametro": 6.5, "profundidade": 3}}]},
    4000 - k(n) * (r * r * 10 + (R * R - r * r) * 3), [20, 20, 10], rel=1e-4)
CUBO10 = {"tipo": "caixa", "tamanho": [10, 10, 10]}
confere_malha("uniao de caixas sobrepostas", {"tipo": "uniao", "itens": [CUBO10, dict(CUBO10, mover=[5, 0, 0])]},
              1500, [15, 10, 10])
confere_malha("intersecao de caixas", {"tipo": "intersecao", "itens": [CUBO10, dict(CUBO10, mover=[5, 5, 5])]},
              125, [5, 5, 5])
confere_malha("matriz 3 × 2 de cilindros d5", {"tipo": "matriz", "item": {"tipo": "cilindro", "diametro": 5, "altura": 2},
                                               "copias": [3, 2, 1], "passo": [10, 10, 0]}, 6 * area(5) * 2, [25, 15, 2])
BLOCO = {"tipo": "caixa", "tamanho": [4, 2, 2], "mover": [10, -1, 0]}
confere_malha("circular: 4 cópias em 360°", {"tipo": "circular", "item": BLOCO, "copias": 4}, 64, [28, 28, 2])
confere_malha("circular: 3 cópias em 90°", {"tipo": "circular", "item": BLOCO, "copias": 3, "angulo": 90}, 48, [15, 15, 2])
confere_malha("espelhar x", {"tipo": "uniao", "itens": [CUBO10, dict(CUBO10, espelhar="x")]}, 2000, [20, 10, 10])
confere_malha("girar [0, 0, 90]", {"tipo": "caixa", "tamanho": [10, 20, 5], "girar": [0, 0, 90]}, 1000, [20, 10, 5])
confere_malha("girar [90, 0, 0]", {"tipo": "caixa", "tamanho": [10, 20, 5], "girar": [90, 0, 0]}, 1000, [10, 5, 20])
confere_malha("mover", {"tipo": "uniao", "itens": [CUBO10, dict(CUBO10, mover=[20, 0, 0])]}, 2000, [30, 10, 10])
FURO_CEGO = {"tipo": "furo", "diametro": 4, "posicao": [10, 10, 20], "direcao": "-z", "profundidade": 5}
confere_malha("furo dentro de uniao vira subtração", {"tipo": "uniao", "itens": [CUBO20, FURO_CEGO]},
              8000 - area(4) * 5, [20, 20, 20], rel=1e-5)
confere_malha("subtracao que começa pelo furo usa a caixa como base", {"tipo": "subtracao", "itens": [FURO_CEGO, CUBO20]},
              8000 - area(4) * 5, [20, 20, 20], rel=1e-5)
confere_malha("girar antes de mover", {"tipo": "uniao", "itens": [
    {"tipo": "caixa", "tamanho": [10, 20, 5], "girar": [0, 0, 90], "mover": [100, 0, 0]},
    {"tipo": "caixa", "tamanho": [1, 1, 1]}]}, 1001, [100, 10, 5])

# --- chaves e tipos em inglês, acentos nas chaves ---------------------------------------------
print("-- inglês nas chaves")
confere_malha("{\"type\": \"box\", \"size\": [...]} sem envelope", {"type": "box", "size": [10, 20, 30]}, 6000, [10, 20, 30])
confere_malha("difference/cylinder/radius/hole/position/direction/depth", {"name": "en", "part": {
    "type": "difference", "items": [{"type": "cylinder", "radius": 10, "height": 5},
                                    {"type": "hole", "diameter": 5, "position": [0, 0, 5], "direction": "-z", "depth": 2}]}},
    area(20) * 5 - area(5) * 2, [20, 20, 5], rel=1e-5)
confere_malha("array/cuboid/copies/spacing/translate", {"type": "array", "item": {
    "type": "cuboid", "size": [2, 2, 2], "translate": [0, 0, 0]}, "copies": [3, 1, 1], "spacing": [5, 0, 0]}, 24, [12, 2, 2])
confere_malha("polar/count", {"type": "polar", "item": {"type": "box", "size": [4, 2, 2], "translate": [10, -1, 0]},
                              "count": 4}, 64, [28, 28, 2])
confere_malha("revolve/points/angle", {"type": "revolve", "points": TUBO, "angle": 180},
              k(lados(20)) * 75 * 10 / 2, [20, 10, 10])
# espelhar x e depois girar 90° em Z deixa a caixa em y < 0; na ordem contrária ela ficaria em y > 0 (vazia)
confere_malha("intersection/rotate/mirror (espelhar antes de girar)", {"type": "intersection", "items": [
    {"type": "box", "size": [10, 20, 5], "rotate": [0, 0, 90], "mirror": "x"},
    {"type": "box", "size": [40, 15, 40], "translate": [-30, -15, -10]}]}, 1000, [20, 10, 5])
confere_malha("chave com acento (\"diâmetro\")", {"tipo": "cilindro", "diâmetro": 20, "altura": 10},
              area(20) * 10, [20, 20, 10])

# --- erros ------------------------------------------------------------------------------------
print("-- erros")


def teste_grande():
    antes = pastas()
    try:
        montar({"nome": "grande-demais", "peca": {"tipo": "caixa", "tamanho": [260, 10, 10]}})
        return False, "aceitou 260 mm"
    except m.ErroReceita as exc:
        msg = str(exc)
    return ("não cabe na Kobra S1" in msg and "X 260.0 mm" in msg and pastas() == antes,
            f"{msg} | pastas novas: {pastas() - antes}")


caso("peça de 260 mm recusada sem deixar pasta em saida\\pecas", teste_grande)
caso("peça de exatamente 250 mm aceita", lambda: mesmo_tamanho(
    montar({"nome": "limite-250", "peca": {"tipo": "caixa", "tamanho": [250, 250, 1]}}), [250, 250, 1]))
caso("tipo desconhecido", lambda: erro_de({"tipo": "piramide"}).startswith("peca: tipo desconhecido 'piramide'"))
caso("campo faltando (diametro)", lambda: erro_de({"tipo": "cilindro", "altura": 10}) == 'peca: falta "diametro".')
caso("campo faltando num nó de dentro mostra o caminho", lambda: erro_de(
    {"tipo": "uniao", "itens": [CUBO10, {"tipo": "esfera"}]}) == 'peca.itens[1]: falta "diametro".')
caso("tamanho com 2 números", lambda: '"tamanho" precisa ser uma lista de 3 números' in erro_de(
    {"tipo": "caixa", "tamanho": [10, 10]}))
caso("sem a chave peca", lambda: "Falta a chave \"peca\"" in erro_de({"nome": "x"}))
caso("nós demais (mais de 400)", lambda: "passou de 400 partes" in erro_de(
    {"tipo": "uniao", "itens": [{"tipo": "caixa", "tamanho": [1, 1, 1]}] * 401}))
caso("cópias demais numa matriz só (25 × 25)", lambda: "cópias demais" in erro_de(
    {"tipo": "matriz", "item": {"tipo": "caixa", "tamanho": [1, 1, 1]}, "copias": [25, 25, 1], "passo": [2, 2, 0]}))
caso("raio negativo na revolucao", lambda: "não pode ser negativo" in erro_de(
    {"tipo": "revolucao", "pontos": [[-1, 0], [5, 0], [5, 5]]}))
caso("direcao inválida", lambda: '"direcao" precisa ser' in erro_de({"tipo": "furo", "diametro": 3, "direcao": "cima"}))
caso("subtracao só de furos", lambda: "só há furos aqui" in erro_de({"tipo": "subtracao", "itens": [FURO_CEGO, FURO_CEGO]}))

# --- avisos -----------------------------------------------------------------------------------
print("-- avisos")
caso("parede de 0,6 mm avisa", lambda: (lambda a: len(a) == 1 and "a medida z de 0,6 mm" in a[0] and "0,8 mm" in a[0])(
    m.normalizar({"tipo": "caixa", "tamanho": [20, 20, 0.6]})[1]))
caso("parede de 1 mm não avisa", lambda: m.normalizar({"tipo": "caixa", "tamanho": [20, 20, 1]})[1] == [])
caso("furo de 0,8 mm avisa", lambda: any("furo de 0,8 mm" in a and "mínimo prático é 1 mm" in a for a in m.normalizar(
    {"tipo": "subtracao", "itens": [CUBO10, {"tipo": "furo", "diametro": 0.8, "posicao": [5, 5, 10]}]})[1]))
caso("material desconhecido avisa e usa PLA", lambda: (lambda c, a: c["material"] == "PLA" and "'NYLON'" in a[0])(
    *m.normalizar({"material": "nylon", "peca": CUBO10})))
r, R, n = 1.7, 3.5, lados(7)
ESCAREADO_CUBO = 8000 - k(n) * (r * r * 20 + (R - r) / 3 * (R * R + R * r + r * r) - r * r * (R - r))


def teste_entrada_no_meio():
    info = montar({"nome": "entrada-no-meio", "peca": {"tipo": "subtracao", "itens": [CUBO20, {
        "tipo": "furo", "diametro": 3.4, "posicao": [10, 10, 10], "direcao": "-z", "escareado": {"diametro": 7}}]}})
    return (perto(info["volume"], ESCAREADO_CUBO, 1e-4) and len(info["avisos"]) == 1
            and "começava dentro da peça (z = 10 mm)" in info["avisos"][0] and "(z = 20 mm)" in info["avisos"][0],
            f"volume {info['volume']:.3f} (esperado {ESCAREADO_CUBO:.3f}), avisos {info['avisos']}")


caso("furo que começa no meio da caixa passa para a face e avisa", teste_entrada_no_meio)

# --- resposta do modelo -----------------------------------------------------------------------
print("-- extrair_receita")
caso("bloco ```json com texto em volta", lambda: m.extrair_receita(
    "Claro! Aqui está:\n```json\n{\"nome\": \"x\", \"peca\": {\"tipo\": \"caixa\", \"tamanho\": [1, 2, 3]}}\n```\n"
    "Qualquer dúvida, pergunte.") == {"nome": "x", "peca": {"tipo": "caixa", "tamanho": [1, 2, 3]}})
caso("JSON solto no meio do texto", lambda: m.extrair_receita(
    'A receita é {"tipo": "caixa", "tamanho": [1, 1, 1]} e pronto.') == {"tipo": "caixa", "tamanho": [1, 1, 1]})


def erro_extrair(texto):
    try:
        m.extrair_receita(texto)
    except m.ErroReceita as exc:
        return str(exc)
    return ""


caso("JSON quebrado", lambda: "O JSON da receita está com erro" in erro_extrair(
    "```json\n{\"nome\": \"x\", \"peca\": {\"tipo\": \"caixa\",}\n```"))
caso("resposta sem JSON", lambda: "não trouxe uma receita" in erro_extrair("Não sei fazer essa peça."))

# --- comandos rápidos -------------------------------------------------------------------------
print("-- comando")
cfg = lambda: json.loads((casa / "impressao3d.json").read_text(encoding="utf-8"))  # noqa: E731
caso("/peca ajuda", lambda: (lambda t: "**Peças para impressão 3D**" in t and "Motor agora: auto" in t
                             and "manifold3d: instalada" in t)(m.comando("/peca ajuda")))
caso("/peca sozinho mostra a ajuda", lambda: m.comando("/peca") == m.comando("/peca ajuda"))
caso("/peca motor blender grava no perfil temporário", lambda: m.comando("/peca motor blender") ==
     "Motor das peças: **blender**." and cfg()["motor"] == "blender" and m.motor_escolhido() == "blender")
caso("/peca motor auto volta ao automático", lambda: m.comando("/peca motor auto") == "Motor das peças: **auto**."
     and cfg()["motor"] == "auto")
caso("/peca motor inválido não grava", lambda: m.comando("/peca motor turbo").startswith("Use `/peca motor auto`")
     and cfg()["motor"] == "auto")
caso("/peca ver pelo celular é recusado", lambda: "só pela janela do PC" in m.comando("/peca ver", "celular"))
caso("pedido de peça não é comando rápido", lambda: m.comando("/peca suporte 20 mm") is None and m.comando("oi") is None)

# --- relatório em português -------------------------------------------------------------------
print("-- relatório")


def teste_relatorio_pt():
    t = m.relatorio(info_l)
    partes = ("**Peça pronta: suporte-l**", "- Medidas: 40 × 30 × 20 mm (cabe na Kobra S1)", "Volume: 7,2 cm³ · PLA",
              'perfil "0.20mm Standard @Anycubic Kobra S1 0.4 nozzle"', "orientação: base na mesa", "sem suportes",
              "preenchimento 30%", "- Premissas: furos M4 com folga (4,5 mm)", info_l["tmf"], "`/peca abrir`")
    return all(x in t for x in partes), [x for x in partes if x not in t]


caso("relatório em português", teste_relatorio_pt)
caso("aviso aparece no relatório", lambda: "- Atenção: peca: a medida z de 0,6 mm" in m.relatorio(
    montar({"nome": "fina", "peca": {"tipo": "caixa", "tamanho": [20, 20, 0.6]}})))

# --- inglês -----------------------------------------------------------------------------------
print("-- inglês")
idioma.definir("en")
caso("instrução em inglês: chaves em português, bloco ```json, 'exactly as shown'", lambda: (lambda t: "Você" not in t
     and "```json" in t and "exactly as shown" in t and '{"tipo":"caixa","tamanho":[x,y,z]}' in t)(m.instrucao()))
try:
    info_en = montar(m.extrair_receita(m.instrucao()))
except Exception as exc:  # noqa: BLE001
    info_en = None
    confere("exemplo da instrução em inglês montado", False, f"{type(exc).__name__}: {exc}")
caso("exemplo em inglês tem a mesma geometria do L", lambda: perto(info_en["volume"], info_l["volume"], 1e-6)
     and mesmo_tamanho(info_en, [40, 30, 20], 1e-4))


def teste_relatorio_en():
    t = m.relatorio(info_en)
    partes = ("**Part ready: l-bracket**", "- Size: 40 × 30 × 20 mm (fits the Kobra S1)", "Volume: 7.2 cm³ · PLA",
              "orientation: base on the bed", "no supports", "infill 30%", "- Assumptions: M4 clearance holes (4.5 mm)",
              "`/part open`", "`/part adjust <change>`")
    pt = [x for x in ("Peça", "Medidas", "Arquivos", "Para imprimir", "preenchimento", "/peca") if x in t]
    virgula = re.findall(r"\d,\d", t)
    return all(x in t for x in partes) and not pt and not virgula, f"{[x for x in partes if x not in t]} {pt} {virgula}"


caso("relatório em inglês (texto e números com ponto)", teste_relatorio_en)
caso("relatório da peça em português, agora em inglês", lambda: "Volume: 7.2 cm³" in m.relatorio(info_l)
     and "**Part ready: suporte-l**" in m.relatorio(info_l))
caso("ajuda em inglês", lambda: (lambda t: "**3D printing parts**" in t and "`/part engine auto|manifold|blender`" in t
                                 and "Current engine: auto" in t and "manifold3d: installed" in t)(m.comando("/peca ajuda")))
caso("motor inválido em inglês", lambda: m.comando("/peca motor turbo").startswith("Use `/part engine auto`"))
caso("erro em inglês", lambda: erro_de({"tipo": "piramide"}).startswith("peca: unknown type 'piramide'. Use: caixa,"))
caso("aviso em inglês", lambda: m.normalizar({"type": "box", "size": [20, 20, 0.6]})[1] ==
     ["peca: the z size of 0.6 mm is thinner than 0.8 mm (two nozzle lines); it may not print."])


def teste_entrada_en():
    avisos = montar({"nome": "entrada-en", "peca": {"tipo": "subtracao", "itens": [
        CUBO20, dict(FURO_CEGO, posicao=[10, 10, 10])]}})["avisos"]
    return avisos == ["the 4 mm hole started inside the part (z = 10 mm); its entry was moved to the face (z = 20 mm)."], \
        str(avisos)


caso("aviso de entrada do furo em inglês", teste_entrada_en)
caso("pedido de ajuste em inglês", lambda: "Requested change: holes to 5 mm" in m.mensagem_para_o_modelo(
    {"modo": "ajustar", "texto": "holes to 5 mm", "anterior": SUPORTE_L}))
idioma.definir("pt")

# --- caixa oca e "posicao" como sinônimo de "mover" ----------------------------------------------
print("-- caixa oca")
def teste_caixa_oca_aberta():
    i = montar({"nome": "oca", "peca": {"tipo": "caixa", "tamanho": [100, 60, 40], "oca": {"parede": 2, "fundo": 2}}})
    return (perto(i["volume"], 100 * 60 * 40 - 96 * 56 * 38, 1e-9) and [round(t, 3) for t in i["tamanho"]] == [100, 60, 40],
            f"volume {i['volume']:.1f}, tamanho {i['tamanho']}")


caso("caixa oca aberta: 100x60x40, paredes e fundo de 2 mm", teste_caixa_oca_aberta)
caso("caixa oca fechada: interior 96x56x36", lambda: perto(montar({"nome": "fechada", "peca": {
    "tipo": "caixa", "tamanho": [100, 60, 40], "oca": {"parede": 2, "fundo": 2, "aberta": False}}})["volume"],
    100 * 60 * 40 - 96 * 56 * 36, 1e-9))
caso("paredes grossas demais é erro", lambda: "grossas demais" in erro_de({"tipo": "caixa", "tamanho": [10, 10, 10],
                                                                           "oca": {"parede": 6}}))
caso("\"posicao\" numa caixa vale como \"mover\"", lambda: m.normalizar(
    {"tipo": "caixa", "tamanho": [5, 5, 5], "posicao": [1, 2, 3]})[0]["peca"]["mover"] == [1, 2, 3])

# --- defeitos conhecidos de impressao3d.py (falham até a correção) ------------------------------
print("-- defeitos")
caso("L do exemplo: furos que já começam na face da base (z = 4) não geram aviso de entrada", lambda: (
    not any("começava dentro" in a for a in info_l["avisos"]), str(info_l["avisos"])))
r, R, n = 2.25, 4.5, lados(9)
L_ESCAREADO = 40 * 30 * 4 + 40 * 4 * 16 - 2 * k(n) * (r * r * 4 + (R - r) / 3 * (R * R + R * r + r * r) - r * r * (R - r))


def teste_l_escareado():
    receita = json.loads(json.dumps(SUPORTE_L).replace('"furo", "diametro": 4.5,',
                                                       '"furo", "diametro": 4.5, "escareado": {"diametro": 9},'))
    receita["nome"] = "l-escareado"
    info = montar(receita)
    return (json.dumps(receita["peca"]).count("escareado") == 2 and perto(info["volume"], L_ESCAREADO, 1e-4),
            f"volume {info['volume']:.2f} (esperado {L_ESCAREADO:.2f}), avisos {info['avisos']}")


caso("L com escareado D9 nos furos da base: o escareado fica na base", teste_l_escareado)
caso("matriz 10 × 10 e circular de 8 na mesma peça (108 cópias) é aceita", lambda: (lambda e: (e == "", e))(erro_de(
    {"tipo": "subtracao", "itens": [{"tipo": "caixa", "tamanho": [120, 120, 5]},
                                    {"tipo": "matriz", "item": {"tipo": "furo", "diametro": 3, "posicao": [10, 10, 5]},
                                     "copias": [10, 10, 1], "passo": [10, 10, 0]},
                                    {"tipo": "circular", "item": {"tipo": "furo", "diametro": 3, "posicao": [55, 0, 5]},
                                     "copias": 8, "mover": [60, 60, 0]}]})))
caso("mensagem do escareado inválido sem chaves dobradas", lambda: (lambda e: ('{"diametro": D}' in e and "{{" not in e, e))(
    erro_de({"tipo": "furo", "diametro": 3, "escareado": 7})))


def teste_cone_ponta():
    info, _ = malha({"tipo": "cilindro", "diametro": 20, "diametro_topo": 0, "altura": 10})
    return perto(info["volume"], area(20) * 10 / 3), f"volume {info['volume']:.2f}"


caso("cone de ponta (diametro_topo 0)", teste_cone_ponta)


class _MesmoSegundo(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime(2026, 12, 6, 12, 0, 0)


def teste_mesmo_segundo():
    original = m.datetime
    m.datetime = _MesmoSegundo
    try:
        boa = montar({"nome": "mesmo-segundo", "peca": CUBO10})
        try:
            montar({"nome": "mesmo-segundo", "peca": {"tipo": "caixa", "tamanho": [300, 10, 10]}})
        except m.ErroReceita:
            pass
        return Path(boa["stl"]).is_file(), f"{boa['stl']} foi apagado"
    finally:
        m.datetime = original


caso("peça recusada não apaga a peça boa de mesmo nome gravada no mesmo segundo", teste_mesmo_segundo)

shutil.rmtree(casa, ignore_errors=True)
print(f"\n{sum(ok)}/{len(ok)} passaram")
sys.exit(0 if all(ok) else 1)
