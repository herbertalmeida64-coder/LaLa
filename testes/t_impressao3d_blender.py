"""Peças 3D: o motor Blender (gui\\blender_peca.py) monta a MESMA peça que a manifold3d, fechada, e a prévia sai.

Uso:  OpenJarvis\\.venv\\Scripts\\python.exe testes\\t_impressao3d_blender.py <pasta gui> [--manter]
Precisa da manifold3d (venv do OpenJarvis) e do Blender instalado. Usa um OPENJARVIS_HOME temporário, apagado
no fim (com --manter a pasta fica, para olhar a prévia).
Para cada receita: mesmas medidas (até 0,05 mm), volume igual (1%; 2% nas curvas) e malha do Blender fechada
(cada aresta em exatamente dois triângulos, em sentidos opostos).
"""
import os
import shutil
import struct
import sys
import tempfile
import time
from pathlib import Path

gui = Path(sys.argv[1]).resolve()
manter = "--manter" in sys.argv
casa = Path(tempfile.mkdtemp(prefix="lala_t3d_"))
os.environ["OPENJARVIS_HOME"] = str(casa)  # nunca o perfil real
sys.path.insert(0, str(gui))
import numpy as np  # noqa: E402

import impressao3d as i3d  # noqa: E402

ok = []
tempos = []
desvios = []


def confere(nome, cond, extra=""):
    ok.append(bool(cond))
    print(("OK   " if cond else "FALHA"), nome, (f"-> {extra}" if extra and not cond else ""), flush=True)


def fechada(stl: Path) -> tuple[bool, str]:
    """Cada aresta em exatamente dois triângulos e cada aresta orientada uma só vez (normais coerentes)."""
    _, t = i3d.ler_stl(stl)
    if len(t) == 0:
        return False, "sem triângulos"
    dirigidas = np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
    _, por_aresta = np.unique(np.sort(dirigidas, axis=1), axis=0, return_counts=True)
    _, por_sentido = np.unique(dirigidas, axis=0, return_counts=True)
    sem_par, repetidas = int((por_aresta != 2).sum()), int((por_sentido != 1).sum())
    return sem_par == 0 and repetidas == 0, f"{sem_par} arestas sem par, {repetidas} repetidas, {len(t)} triângulos"


# --- receitas ---------------------------------------------------------------------------------------
def caixa(tam, **extra):
    return {"tipo": "caixa", "tamanho": tam, **extra}


def furo(d, pos, direcao, **extra):
    return {"tipo": "furo", "diametro": d, "posicao": pos, "direcao": direcao, **extra}


CUBO = caixa([30, 30, 30])
L_INSTRUCAO = {"nome": "suporte-L", "material": "PLA", "peca": {"tipo": "subtracao", "itens": [
    {"tipo": "uniao", "itens": [caixa([40, 30, 4]), caixa([40, 4, 20])]},
    furo(4.5, [10, 17, 4], "-z"), furo(4.5, [30, 17, 4], "-z")]},
    "imprimir": {"orientacao": "base na mesa", "suportes": False, "preenchimento": 30},
    "notas": "furos M4 com folga (4,5 mm)"}
PERFIL_L = {"tipo": "perfil", "pontos": [[0, 0], [30, 0], [30, 6], [8, 6], [8, 25], [0, 25]], "altura": 7}
CURVA, RETA = 0.02, 0.01

RECEITAS = [
    ("caixa simples", caixa([20, 15, 10]), RETA),
    ("caixa com raio_cantos", caixa([40, 30, 10], raio_cantos=3), RETA),
    ("caixa centro + raio_cantos", caixa([30, 20, 8], raio_cantos=4, centro=True), RETA),
    ("caixa centro sem raio", caixa([12, 18, 6], centro=True), RETA),
    ("cilindro", {"tipo": "cilindro", "diametro": 20, "altura": 15}, CURVA),
    ("cone centro", {"tipo": "cilindro", "diametro": 20, "diametro_topo": 8, "altura": 12, "centro": True}, CURVA),
    ("cone invertido", {"tipo": "cilindro", "diametro": 6, "diametro_topo": 18, "altura": 9}, CURVA),
    ("cone pontudo (diametro_topo 0)", {"tipo": "cilindro", "diametro": 16, "diametro_topo": 0, "altura": 20}, CURVA),
    ("caixa oca (pote) com raio", caixa([50, 40, 30], raio_cantos=5, oca={"parede": 2, "fundo": 3}), RETA),
    ("furo dentro de uniao (vira subtracao)", {"tipo": "uniao", "itens": [
        caixa([30, 20, 6]), furo(5, [15, 10, 6], "-z", escareado={"diametro": 10})]}, CURVA),
    ("esfera", {"tipo": "esfera", "diametro": 25}, CURVA),
    ("esfera pequena (24 lados)", {"tipo": "esfera", "raio": 2}, CURVA),
    ("perfil com dois furos", {"tipo": "perfil", "pontos": [[0, 0], [50, 0], [50, 20], [30, 40], [0, 40]],
                               "furos": [[[10, 10], [20, 10], [20, 20], [10, 20]], [[35, 5], [45, 5], [40, 14]]],
                               "altura": 5}, RETA),
    ("perfil horário (orientação invertida)", {"tipo": "perfil", "pontos": [[0, 0], [0, 10], [25, 10], [25, 0]],
                                               "furos": [[[5, 3], [9, 3], [9, 7], [5, 7]]], "altura": 3}, RETA),
    ("revolucao 360 (vaso no eixo)", {"tipo": "revolucao", "pontos": [[0, 0], [15, 0], [12, 10], [16, 25],
                                                                       [14, 26], [0, 26]]}, CURVA),
    ("revolucao 360 (anel fora do eixo)", {"tipo": "revolucao", "pontos": [[8, 0], [14, 0], [14, 6], [8, 6]]},
     CURVA),
    ("revolucao parcial 120", {"tipo": "revolucao", "pontos": [[5, 0], [12, 0], [12, 6], [5, 6]], "angulo": 120},
     CURVA),
    ("revolucao parcial 270 no eixo", {"tipo": "revolucao", "pontos": [[0, 0], [10, 0], [6, 8], [0, 8]],
                                       "angulo": 270}, CURVA),
    ("furo -z escareado", {"tipo": "subtracao", "itens": [CUBO, furo(3.4, [15, 15, 30], "-z",
                                                                     escareado={"diametro": 8})]}, CURVA),
    ("furo +z cego com rebaixo", {"tipo": "subtracao", "itens": [CUBO, furo(3.4, [10, 10, 0], "+z", profundidade=12,
                                  rebaixo={"diametro": 6.5, "profundidade": 3})]}, CURVA),
    ("furo -x cego escareado", {"tipo": "subtracao", "itens": [CUBO, furo(4.5, [30, 15, 15], "-x", profundidade=8,
                                escareado={"diametro": 9})]}, CURVA),
    ("furo +x passante com rebaixo", {"tipo": "subtracao", "itens": [CUBO, furo(5.5, [0, 20, 10], "+x",
                                      rebaixo={"diametro": 10, "profundidade": 4})]}, CURVA),
    ("furo -y escareado + rebaixo", {"tipo": "subtracao", "itens": [CUBO, furo(3.4, [15, 30, 20], "-y",
                                     escareado={"diametro": 7}, rebaixo={"diametro": 6, "profundidade": 2})]}, CURVA),
    ("furo +y cego", {"tipo": "subtracao", "itens": [CUBO, furo(6.6, [20, 0, 10], "+y", profundidade=10)]}, CURVA),
    ("furo sozinho girado (sólido)", furo(4, [5, 5, 5], "-y", profundidade=10, escareado={"diametro": 9},
                                          rebaixo={"diametro": 7, "profundidade": 3}, girar=[10, 20, 30]), CURVA),
    ("suporte em L da INSTRUCAO", L_INSTRUCAO, RETA),
    ("uniao caixa + cilindro + esfera", {"tipo": "uniao", "itens": [
        caixa([30, 20, 5]), {"tipo": "cilindro", "diametro": 12, "altura": 20, "mover": [15, 10, 0]},
        {"tipo": "esfera", "diametro": 10, "mover": [15, 10, 20]}]}, CURVA),
    ("intersecao caixa e esfera", {"tipo": "intersecao", "itens": [
        caixa([20, 20, 20], centro=True), {"tipo": "esfera", "diametro": 26}]}, CURVA),
    ("intersecao de tres", {"tipo": "intersecao", "itens": [
        caixa([20, 20, 20]), caixa([20, 20, 20], mover=[5, 5, 5]), caixa([20, 20, 20], mover=[8, -3, 2])]}, RETA),
    ("matriz de pinos sobre placa", {"tipo": "uniao", "itens": [
        caixa([40, 30, 3]), {"tipo": "matriz", "copias": [4, 3, 1], "passo": [9, 9, 0],
                             "item": {"tipo": "cilindro", "diametro": 5, "altura": 6, "mover": [6, 6, 3]}}]}, CURVA),
    ("matriz 3D separada", {"tipo": "matriz", "copias": [2, 2, 2], "passo": [15, 15, 15], "item": caixa([10, 10, 10])},
     RETA),
    ("circular completa", {"tipo": "uniao", "itens": [
        {"tipo": "cilindro", "diametro": 20, "altura": 5},
        {"tipo": "circular", "copias": 6, "angulo": 360, "item": caixa([12, 4, 5], mover=[8, -2, 0])}]}, CURVA),
    ("circular parcial 90", {"tipo": "circular", "copias": 4, "angulo": 90,
                             "item": {"tipo": "cilindro", "diametro": 6, "altura": 4, "mover": [20, 0, 0]}}, CURVA),
    ("espelhar x + girar + mover", {**PERFIL_L, "espelhar": "x", "girar": [30, 45, 60], "mover": [5, -3, 2]}, RETA),
    ("espelhar y + girar 90 num grupo", {"tipo": "uniao", "espelhar": "y", "girar": [90, 0, 0], "mover": [0, 0, 10],
                                         "itens": [PERFIL_L, caixa([5, 5, 12], mover=[20, 10, 0])]}, RETA),
    ("espelhar z + mover", caixa([10, 20, 5], espelhar="z", mover=[0, 0, 5]), RETA),
    ("cone girado 90 em Y", {"tipo": "cilindro", "diametro": 10, "diametro_topo": 4, "altura": 20,
                             "girar": [0, 90, 0]}, CURVA),
    ("girar composto em subtracao", {"tipo": "subtracao", "girar": [15, -25, 40], "mover": [3, 4, 5], "itens": [
        caixa([20, 20, 10], raio_cantos=2), furo(5, [10, 10, 10], "-z", escareado={"diametro": 10})]}, CURVA),
]

for nome, receita, tolerancia in RECEITAS:
    try:
        manifold = i3d.construir(receita, previa=False, motor="manifold")
        inicio = time.perf_counter()
        blender = i3d.construir(receita, previa=False, motor="blender")
        tempos.append(time.perf_counter() - inicio)
    except Exception as exc:  # noqa: BLE001
        confere(nome, False, f"{type(exc).__name__}: {exc}")
        continue
    dif_medidas = max(abs(a - b) for a, b in zip(manifold["tamanho"], blender["tamanho"]))
    dif_volume = abs(manifold["volume"] - blender["volume"]) / max(manifold["volume"], 1e-9)
    desvios.append((dif_volume, dif_medidas, nome))
    fecha, detalhe = fechada(Path(blender["stl"]))
    confere(nome, dif_medidas <= 0.05 and dif_volume <= tolerancia and fecha,
            f"medidas manifold {np.round(manifold['tamanho'], 3).tolist()} blender "
            f"{np.round(blender['tamanho'], 3).tolist()}; volume {manifold['volume']:.3f} x {blender['volume']:.3f} "
            f"({dif_volume:.3%}); {detalhe}")

# peça que some na subtração: o Blender grava um STL vazio e o LaLa avisa
vazia = {"tipo": "subtracao", "itens": [caixa([10, 10, 10]), caixa([20, 20, 20], mover=[-5, -5, -5])]}
try:
    i3d.construir(vazia, previa=False, motor="blender")
    confere("blender: peça vazia vira erro de receita", False, "não deu erro")
except i3d.ErroReceita as exc:
    confere("blender: peça vazia vira erro de receita", "vazia" in str(exc), str(exc))

# falha dentro do Blender: linha LALA_ERRO e código de saída diferente de zero
ruim = casa / "ruim.json"
ruim.write_text("{isto não é json", encoding="utf-8")
try:
    i3d._rodar_blender("construir", str(ruim), str(casa / "ruim.stl"))
    confere("blender: receita quebrada vira LALA_ERRO", False, "não deu erro")
except i3d.ErroReceita as exc:  # a mensagem chega inteira, com acentos (UTF-8), sem o traceback
    confere("blender: receita quebrada vira LALA_ERRO", "não consegui ler a receita" in str(exc)
            and "Traceback" not in str(exc), str(exc))

# prévia: peça montada pela manifold3d, PNG renderizado pelo Blender
inicio = time.perf_counter()
info = i3d.construir(L_INSTRUCAO, previa=True, motor="manifold")
tempo_previa = time.perf_counter() - inicio
png = Path(info["previa"]) if info["previa"] else None
cabecalho = png.read_bytes()[:24] if png and png.is_file() else b""
largura, altura = struct.unpack(">II", cabecalho[16:24]) if len(cabecalho) == 24 else (0, 0)
confere("prévia gravada", bool(png) and png.is_file(), str(info.get("previa")))
confere("prévia é PNG válido", cabecalho[:8] == b"\x89PNG\r\n\x1a\n" and cabecalho[12:16] == b"IHDR")
confere("prévia com tamanho razoável (>10 KB, largura >= 800)",
        bool(png) and png.is_file() and png.stat().st_size > 10_000 and largura >= 800,
        f"{png.stat().st_size if png and png.is_file() else 0} bytes, {largura}x{altura}")

if desvios:
    pior = max(desvios)
    print(f"\nMaior diferença de volume: {pior[0]:.1e} (relativa; {pior[2]}); maior diferença de medida: "
          f"{max(d[1] for d in desvios):.1e} mm")
if tempos:
    print(f"Blender (construir): {sum(tempos) / len(tempos):.1f} s em média, {max(tempos):.1f} s no pior caso; "
          f"construir + prévia: {tempo_previa:.1f} s")
print(f"\n{sum(ok)}/{len(ok)} passaram" + (f" | pasta de teste mantida: {casa}" if manter else ""))
if not manter:
    shutil.rmtree(casa, ignore_errors=True)
sys.exit(0 if all(ok) else 1)
