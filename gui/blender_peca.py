"""Motor reserva (Blender) e prévia das peças de impressão 3D do LaLa. Roda DENTRO do Blender (bpy).

Chamado por impressao3d.py:
  blender.exe -b --factory-startup --python blender_peca.py -- construir <canonica.json> <saida.stl>
  blender.exe -b --factory-startup --python blender_peca.py -- previa <peca.stl> <previa.png>

- construir: lê a receita canônica (o formato está no docstring de impressao3d.py; a árvore fica em "peca"),
  monta o sólido e grava um STL binário em milímetros (1 unidade = 1 mm, sem escala de unidade da cena).
  Cada primitiva é gerada com os MESMOS vértices da manifold3d (mesmos "segmentos", mesmos ângulos, seno e
  cosseno exatos nos múltiplos de 90°), para os dois motores darem a mesma peça. As booleanas usam o
  modificador Boolean com o solver Manifold (ou Exact, se faltar), sempre aplicado; o resultado é fechado.
- previa: abre o STL e renderiza um PNG de 1000 × 750 no Workbench: câmera ortográfica isométrica que
  enquadra a peça inteira (das quatro vistas diagonais, a que mostra mais superfície), peça verde-água com
  contorno sobre fundo cinza bem claro, luz de estúdio.
- Em qualquer falha imprime UMA linha "LALA_ERRO: <mensagem>" e sai com código 1 (impressao3d lê essa linha).
Só usa bpy, mathutils e a biblioteca padrão.
"""
import json
import math
import random
import struct
import sys
from array import array
from typing import NamedTuple

import bpy
from mathutils import Vector, geometry
from mathutils.bvhtree import BVHTree

PREFIXO_ERRO = "LALA_ERRO:"
EPS_EIXO = 1e-9          # raio abaixo disso é o próprio eixo (vértice único na revolução)
EPS_CDT = 1e-6           # mm: pontos mais próximos que isso viram um só na triangulação 2D
COMPLETO = 360.0 - 1e-9  # ângulo a partir do qual a volta é inteira (igual ao impressao3d)

# mesma tabela de impressao3d.DIRECOES: graus de Euler XYZ que levam o eixo +Z para a direção do furo
DIRECOES = {"-z": (180.0, 0.0, 0.0), "+z": (0.0, 0.0, 0.0), "z": (0.0, 0.0, 0.0),
            "+x": (0.0, 90.0, 0.0), "x": (0.0, 90.0, 0.0), "-x": (0.0, -90.0, 0.0),
            "+y": (-90.0, 0.0, 0.0), "y": (-90.0, 0.0, 0.0), "-y": (90.0, 0.0, 0.0)}
OPERACOES = {"uniao": "UNION", "subtracao": "DIFFERENCE", "intersecao": "INTERSECT"}
IDENTIDADE = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))

# prévia
LARGURA, ALTURA = 1000, 750
COR_PECA = (0.045, 1.0, 0.6, 1.0)        # com a luz de estúdio a face de cima sai perto de #2DD4A7
COR_FUNDO = (0.86, 0.88, 0.90)           # cinza bem claro (cor linear)
COR_CONTORNO = (0.02, 0.16, 0.12)
LUZES_ESTUDIO = ("outdoor.sl", "Default")  # a primeira que existir nesta versão do Blender
MARGEM = 1.18                            # folga em volta da peça no quadro
ELEVACAO = 35.0                          # graus acima do horizonte (isométrica verdadeira: 35,26)
AZIMUTES = (45.0, -45.0, 135.0, -135.0)  # frente-direita, frente-esquerda, trás-direita, trás-esquerda
PREFERENCIA = 0.03                       # vantagem da frente-direita nos empates
AMOSTRAS = 1500                          # pontos da superfície usados para escolher a vista


class ErroPeca(Exception):
    """Falha que vira a linha LALA_ERRO."""


class Malha(NamedTuple):
    """Malha em mm (precisão dupla). Faces: triângulos ou polígonos convexos e planos, normais para fora."""
    v: list
    f: list
    fechada: bool | None = None  # None = ainda não conferida (as cópias herdam a conferência)


VAZIA = Malha([], [], True)


# --- trigonometria em graus (igual à manifold3d: exata nos múltiplos de 90°) -------------------
def sind(x: float) -> float:
    if not math.isfinite(x):
        return math.sin(x)
    if x < 0.0:
        return -sind(-x)
    resto = math.remainder(x, 90.0)
    quadrante = int(round((x - resto) / 90.0)) % 4
    rad = math.radians(resto)
    return (math.sin(rad), math.cos(rad), -math.sin(rad), -math.cos(rad))[quadrante]


def cosd(x: float) -> float:
    return sind(x + 90.0)


def _produto(a, b):
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def _rotacao(graus) -> tuple:
    """Matriz de Euler XYZ em graus: gira em X, depois Y, depois Z (Rz·Ry·Rx, como Manifold.rotate)."""
    ax, ay, az = graus
    cx, sx, cy, sy, cz, sz = cosd(ax), sind(ax), cosd(ay), sind(ay), cosd(az), sind(az)
    rx = ((1.0, 0.0, 0.0), (0.0, cx, -sx), (0.0, sx, cx))
    ry = ((cy, 0.0, sy), (0.0, 1.0, 0.0), (-sy, 0.0, cy))
    rz = ((cz, -sz, 0.0), (sz, cz, 0.0), (0.0, 0.0, 1.0))
    return _produto(rz, _produto(ry, rx))


def _espelho(eixo: str) -> tuple:
    return tuple(tuple((-1.0 if (i == j and "xyz"[i] == eixo) else float(i == j)) for j in range(3))
                 for i in range(3))


def _transformar(m: Malha, matriz=IDENTIDADE, deslocamento=(0.0, 0.0, 0.0)) -> Malha:
    """Nova malha com matriz·v + deslocamento; se a matriz inverte o sólido (espelho), inverte as faces."""
    (a, b, c), (d, e, f), (g, h, i) = matriz
    dx, dy, dz = deslocamento
    v = [(a * x + b * y + c * z + dx, d * x + e * y + f * z + dy, g * x + h * y + i * z + dz) for x, y, z in m.v]
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    return Malha(v, m.f if det > 0 else [tuple(reversed(face)) for face in m.f], m.fechada)


def _mover(m: Malha, deslocamento) -> Malha:
    return _transformar(m, IDENTIDADE, tuple(deslocamento))


def _compactar(m: Malha) -> Malha:
    """Tira vértices que nenhuma face usa (o solver Manifold não gosta de vértice solto)."""
    novo: dict[int, int] = {}
    for face in m.f:
        for k in face:
            novo.setdefault(k, len(novo))
    v = [None] * len(novo)
    for antigo, k in novo.items():
        v[k] = m.v[antigo]
    return Malha(v, [tuple(novo[k] for k in face) for face in m.f], m.fechada)


def _fechada(m: Malha) -> bool:
    """Cada aresta usada por exatamente duas faces, em sentidos opostos (sólido fechado e orientado)."""
    if not m.f:
        return True
    n = len(m.v)
    diretas = [face[k - 1] * n + face[k] for face in m.f for k in range(len(face))]  # origem·n + destino
    conjunto = set(diretas)
    if len(conjunto) != len(diretas) or not conjunto.isdisjoint(range(0, n * n, n + 1)):  # repetida ou laço
        return False
    return {(c % n) * n + c // n for c in conjunto} == conjunto


def _conferida(m: Malha) -> Malha:
    return m if m.fechada is not None else m._replace(fechada=_fechada(m))


# --- regiões 2D (regra par-ímpar, como FillRule.EvenOdd) ----------------------------------------
def _sem_repetidos(pontos) -> list:
    saida = []
    for p in pontos:
        p = (float(p[0]), float(p[1]))
        if not saida or p != saida[-1]:
            saida.append(p)
    while len(saida) > 1 and saida[0] == saida[-1]:
        saida.pop()
    return saida


def _area2(vs, tri) -> float:
    (ax, ay), (bx, by), (cx, cy) = (vs[k] for k in tri)
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


def _regiao(contornos) -> tuple[list, list]:
    """Triangula a área dos contornos pela regra par-ímpar (furos, cruzamentos e sobreposições inclusos).

    Devolve (vértices 2D, triângulos em sentido anti-horário)."""
    pontos, faces = [], []
    for contorno in contornos:
        c = _sem_repetidos(contorno)
        if len(c) >= 3:
            faces.append(list(range(len(pontos), len(pontos) + len(c))))
            pontos.extend(c)
    if not faces:
        return [], []
    # tipo de saída 2 = triângulos dentro das restrições, descontando os furos (paridade de cruzamentos)
    saida = geometry.delaunay_2d_cdt([Vector(p) for p in pontos], [], faces, 2, EPS_CDT)
    vs = [(float(p[0]), float(p[1])) for p in saida[0]]
    tris = []
    for face in saida[2]:
        for k in range(1, len(face) - 1):
            t = (face[0], face[k], face[k + 1])
            tris.append(t if _area2(vs, t) >= 0 else (t[0], t[2], t[1]))
    return vs, tris


def _bordas(tris) -> list:
    """Arestas de contorno da triangulação, com a área à esquerda (a -> b)."""
    usadas = set()
    for a, b, c in tris:
        usadas.update(((a, b), (b, c), (c, a)))
    return [(a, b) for a, b in usadas if (b, a) not in usadas]


def _extrudar(vs, tris, altura: float) -> Malha:
    """Região 2D extrudada de z=0 a z=altura."""
    n = len(vs)
    v = [(x, y, 0.0) for x, y in vs] + [(x, y, altura) for x, y in vs]
    f = [(a, c, b) for a, b, c in tris] + [(a + n, b + n, c + n) for a, b, c in tris]
    f += [(a, b, b + n, a + n) for a, b in _bordas(tris)]
    return _compactar(Malha(v, f))


def _revolver(vs, tris, segmentos: int, angulo: float) -> Malha:
    """Região (r, z) girada em volta de Z, como Manifold.revolve: 'segmentos' divisões no ângulo dado."""
    n = max(3, int(segmentos))
    completo = angulo >= COMPLETO
    passo = (360.0 if completo else angulo) / n
    fatias = n if completo else n + 1
    giro = [(cosd(s * passo), sind(s * passo)) for s in range(fatias)]
    v: list = []
    indice: dict = {}

    def ponto(k: int, s: int) -> int:
        r, z = vs[k]
        chave = (k, 0) if r <= EPS_EIXO else (k, s % fatias)
        if chave not in indice:
            c, sn = giro[chave[1]]
            raio = 0.0 if r <= EPS_EIXO else r
            indice[chave] = len(v)
            v.append((raio * c, raio * sn, z))
        return indice[chave]

    f = []
    for a, b in _bordas(tris):
        if vs[a][0] <= EPS_EIXO and vs[b][0] <= EPS_EIXO:
            continue  # aresta sobre o eixo não gera superfície
        for s in range(n):
            face: list = []
            for k in (ponto(a, s), ponto(a, s + 1), ponto(b, s + 1), ponto(b, s)):
                if k not in face:
                    face.append(k)
            if len(face) >= 3:
                f.append(tuple(face))
    if not completo:  # tampas: em 0° olhando para -Y, no fim olhando para o sentido do giro
        f += [(ponto(a, 0), ponto(b, 0), ponto(c, 0)) for a, b, c in tris]
        f += [(ponto(a, n), ponto(c, n), ponto(b, n)) for a, b, c in tris]
    return Malha(v, f)


# --- primitivas ----------------------------------------------------------------------------------
def _prisma(contorno, altura: float, escala_topo: float = 1.0) -> Malha:
    """Polígono convexo anti-horário extrudado de z=0 a z=altura (o topo escalado em volta da origem)."""
    n = len(contorno)
    v = [(x, y, 0.0) for x, y in contorno] + [(x * escala_topo, y * escala_topo, altura) for x, y in contorno]
    f = [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))]
    f += [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    return Malha(v, f)


def _retangulo_arredondado(x: float, y: float, r: float, segmentos: int) -> list:
    """Como CrossSection.square(...).offset(r, Round, n): cada canto é um arco de n/4 lados com vértices no arco."""
    lados = max(1, math.ceil(segmentos / 4 - 1e-9))
    passo = 90.0 / lados
    pontos = []
    for cx, cy, inicio in ((x - r, r, -90.0), (x - r, y - r, 0.0), (r, y - r, 90.0), (r, r, 180.0)):
        pontos += [(cx + r * cosd(inicio + k * passo), cy + r * sind(inicio + k * passo)) for k in range(lados + 1)]
    return pontos


def _caixa(no: dict) -> Malha:
    x, y, z = no["tamanho"]
    r = no.get("raio_cantos") or 0.0
    contorno = _retangulo_arredondado(x, y, r, no["segmentos"]) if r > 0 else [(0, 0), (x, 0), (x, y), (0, y)]
    corpo = _prisma(contorno, z)
    return _mover(corpo, (-x / 2, -y / 2, -z / 2)) if no.get("centro") else corpo


def _cilindro(no: dict) -> Malha:
    """Como Manifold.cylinder: vértices em 0°, 360/n, ...; diametro_topo 0 vira cone de ponta única."""
    n, h = int(no["segmentos"]), no["altura"]
    r1, r2 = no["diametro"] / 2, no["diametro_topo"] / 2
    passo = 360.0 / n
    base = [(r1 * cosd(passo * i), r1 * sind(passo * i)) for i in range(n)]
    if r2 > 0:
        corpo = _prisma(base, h, r2 / r1)
    else:
        corpo = Malha([(x, y, 0.0) for x, y in base] + [(0.0, 0.0, h)],
                      [tuple(range(n - 1, -1, -1))] + [(i, (i + 1) % n, n) for i in range(n)])
    return _mover(corpo, (0.0, 0.0, -h / 2)) if no.get("centro") else corpo


def _esfera(no: dict) -> Malha:
    """Como Manifold.sphere: octaedro com cada aresta em n/4 partes, v -> sen(90°·v), normalizado."""
    raio = no["diametro"] / 2
    k = max(1, int(no["segmentos"]) // 4)
    v: list = []
    indice: dict = {}

    def ponto(inteiro) -> int:
        if inteiro not in indice:
            p = [math.sin(math.pi / 2 * c / k) for c in inteiro]
            tam = math.sqrt(sum(c * c for c in p))
            indice[inteiro] = len(v)
            v.append(tuple(raio * c / tam for c in p))
        return indice[inteiro]

    f = []
    for sx in (1, -1):
        for sy in (1, -1):
            for sz in (1, -1):
                a, b, c = (sx, 0, 0), (0, sy, 0), (0, 0, sz)
                if sx * sy * sz < 0:
                    b, c = c, b  # mantém a normal para fora

                def p(i: int, j: int) -> int:  # i passos rumo a b, j rumo a c (coordenadas inteiras)
                    return ponto(tuple((k - i - j) * a[e] + i * b[e] + j * c[e] for e in range(3)))

                for i in range(k):
                    for j in range(k - i):
                        f.append((p(i, j), p(i + 1, j), p(i, j + 1)))
                        if i + j < k - 1:
                            f.append((p(i + 1, j), p(i + 1, j + 1), p(i, j + 1)))
    return Malha(v, f)


def _perfil(no: dict) -> Malha:
    vs, tris = _regiao([no["pontos"], *(no.get("furos") or [])])
    return _extrudar(vs, tris, no["altura"]) if tris else VAZIA


def _revolucao(no: dict) -> Malha:
    vs, tris = _regiao([[(max(0.0, r), z) for r, z in no["pontos"]]])
    return _compactar(_revolver(vs, tris, no["segmentos"], no.get("angulo", 360.0))) if tris else VAZIA


def _contorno_furo(no: dict) -> list:
    """Perfil (r, z) da união furo + escareado + rebaixo (todos coaxiais, de z=-1 para cima)."""
    r = no["diametro"] / 2
    partes = [(-1.0, no["profundidade"], r, 0.0)]  # (z0, z1, a, b): raio = a + b·z
    if no.get("escareado"):
        grande = max(no["escareado"]["diametro"] / 2, r)
        partes.append((-1.0, grande - r, grande, -1.0))  # cone de 90°: raio grande+1 em z=-1, r no fundo
    if no.get("rebaixo"):
        grande = max(no["rebaixo"]["diametro"] / 2, r)
        partes.append((-1.0, no["rebaixo"]["profundidade"], grande, 0.0))
    cortes = {z for p in partes for z in p[:2]}
    for i, p in enumerate(partes):
        for q in partes[i + 1:]:
            if p[3] != q[3]:
                z = (q[2] - p[2]) / (p[3] - q[3])
                if max(p[0], q[0]) < z < min(p[1], q[1]):
                    cortes.add(z)
    cortes = sorted(cortes)
    contorno = [(0.0, -1.0)]
    for z0, z1 in zip(cortes, cortes[1:]):
        meio = (z0 + z1) / 2
        ativas = [p for p in partes if p[0] <= meio <= p[1]]
        if z1 - z0 <= 1e-12 or not ativas:
            continue
        _, _, a, b = max(ativas, key=lambda p: p[2] + p[3] * meio)
        contorno += [(a + b * z0, z0), (a + b * z1, z1)]
    contorno.append((0.0, cortes[-1]))
    return _sem_colineares(_sem_repetidos(contorno))


def _sem_colineares(pontos) -> list:
    """Tira pontos do meio de trechos retos (anéis a menos na revolução do furo; o volume não muda)."""
    saida = list(pontos)
    k = 1
    while 0 < k < len(saida) - 1 and len(saida) > 3:
        (ax, ay), (bx, by), (cx, cy) = saida[k - 1], saida[k], saida[k + 1]
        alinhado = abs((bx - ax) * (cy - by) - (by - ay) * (cx - bx)) <= 1e-12
        mesmo_sentido = (bx - ax) * (cx - bx) + (by - ay) * (cy - by) > 0
        if alinhado and mesmo_sentido:
            del saida[k]
        else:
            k += 1
    return saida


def _furo(no: dict) -> Malha:
    vs, tris = _regiao([_contorno_furo(no)])
    corpo = _compactar(_revolver(vs, tris, no["segmentos"], 360.0))
    return _transformar(corpo, _rotacao(DIRECOES[no["direcao"]]), tuple(no["posicao"]))


# --- booleanas no Blender -----------------------------------------------------------------------
def _solver_preferido() -> str:
    itens = bpy.types.BooleanModifier.bl_rna.properties["solver"].enum_items
    return "MANIFOLD" if "MANIFOLD" in itens.keys() else "EXACT"


SOLVER = _solver_preferido()


def _objeto(m: Malha, nome: str, colecao):
    malha = bpy.data.meshes.new(nome)
    try:
        malha.from_pydata(m.v, [], m.f, shade_flat=False)  # sombreamento não importa e custa caro
    except TypeError:  # Blender antigo, sem o parâmetro
        malha.from_pydata(m.v, [], m.f)
    malha.update()
    ob = bpy.data.objects.new(nome, malha)
    colecao.objects.link(ob)
    return ob


def _ler_avaliada(ob) -> Malha:
    """A malha do objeto com os modificadores aplicados, em triângulos."""
    avaliado = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    malha = avaliado.to_mesh()
    try:
        malha.calc_loop_triangles()
        co = array("f", bytes(4 * 3 * len(malha.vertices)))  # buffers: foreach_get copia direto, sem listas
        malha.vertices.foreach_get("co", co)
        tri = array("i", bytes(4 * 3 * len(malha.loop_triangles)))
        malha.loop_triangles.foreach_get("vertices", tri)
    finally:
        avaliado.to_mesh_clear()
    m = Malha(list(zip(co[0::3], co[1::3], co[2::3])), list(zip(tri[0::3], tri[1::3], tri[2::3])))
    return m if len(set(tri)) == len(m.v) else _compactar(m)


def _aplicar_booleana(operacao: str, malhas: list, solver: str) -> Malha:
    cena = bpy.context.scene
    operandos = bpy.data.collections.new("lala_operandos")
    objetos = [_objeto(malhas[0], "lala_base", cena.collection)]
    try:
        objetos += [_objeto(m, f"lala_op{i}", operandos) for i, m in enumerate(malhas[1:])]
        mod = objetos[0].modifiers.new("lala", "BOOLEAN")
        mod.operation = operacao
        mod.operand_type = "COLLECTION"
        mod.collection = operandos
        mod.solver = solver
        return _ler_avaliada(objetos[0])
    finally:
        for ob in objetos:
            dados = ob.data
            bpy.data.objects.remove(ob)
            bpy.data.meshes.remove(dados)
        bpy.data.collections.remove(operandos)


def _booleana(tipo: str, malhas: list) -> Malha:
    """União, subtração (o primeiro menos os outros) ou interseção; o resultado é aplicado e fechado."""
    if tipo == "uniao":
        malhas = [m for m in malhas if m.f]
    elif tipo == "subtracao":
        if not malhas[0].f:
            return VAZIA
        malhas = [malhas[0]] + [m for m in malhas[1:] if m.f]
    elif any(not m.f for m in malhas):
        return VAZIA
    if not malhas:
        return VAZIA
    if len(malhas) == 1:
        return malhas[0]
    malhas = [_conferida(m) for m in malhas]
    # o solver Manifold recusa (em silêncio, devolvendo a base) entrada aberta; nesse caso vai direto o Exact
    solver = SOLVER if all(m.fechada for m in malhas) else "EXACT"
    resultado = _conferida(_aplicar_booleana(OPERACOES[tipo], malhas, solver))
    if solver != "EXACT" and not resultado.fechada:
        resultado = _conferida(_aplicar_booleana(OPERACOES[tipo], malhas, "EXACT"))
    return resultado


# --- a árvore da receita ------------------------------------------------------------------------
PRIMITIVAS = {"caixa": _caixa, "cilindro": _cilindro, "esfera": _esfera, "perfil": _perfil,
              "revolucao": _revolucao, "furo": _furo}


def montar(no: dict) -> Malha:
    """Monta um nó da receita canônica e aplica espelhar, girar e mover, nessa ordem."""
    if not isinstance(no, dict):
        raise ErroPeca("cada parte da peça precisa ser um objeto com \"tipo\"")
    tipo = no.get("tipo")
    if tipo in PRIMITIVAS:
        corpo = _conferida(PRIMITIVAS[tipo](no))  # uma vez só: cópias de matriz/circular herdam
    elif tipo in OPERACOES:
        corpo = _booleana(tipo, [montar(item) for item in no["itens"]])
    elif tipo == "matriz":
        item = montar(no["item"])
        nx, ny, nz = (int(c) for c in no["copias"])
        dx, dy, dz = no["passo"]
        corpo = _booleana("uniao", [_mover(item, (i * dx, j * dy, k * dz))
                                    for i in range(nx) for j in range(ny) for k in range(nz)])
    elif tipo == "circular":
        item = montar(no["item"])
        n, angulo = int(no["copias"]), float(no["angulo"])
        passo = angulo / n if angulo >= COMPLETO else (angulo / (n - 1) if n > 1 else 0.0)
        corpo = _booleana("uniao", [_transformar(item, _rotacao((0.0, 0.0, i * passo))) for i in range(n)])
    else:
        raise ErroPeca(f"tipo desconhecido {tipo!r}")
    if no.get("espelhar"):
        corpo = _transformar(corpo, _espelho(no["espelhar"]))
    if any(no.get("girar") or ()):
        corpo = _transformar(corpo, _rotacao(no["girar"]))
    if any(no.get("mover") or ()):
        corpo = _mover(corpo, no["mover"])
    return corpo


def _triangulos(m: Malha) -> list:
    return [(face[0], face[k], face[k + 1]) for face in m.f for k in range(1, len(face) - 1)]


def gravar_stl(caminho: str, m: Malha) -> None:
    """STL binário em mm (sem escala de unidade); cabeçalho que não começa com 'solid'."""
    tris = _triangulos(m)
    registro = struct.Struct("<12fH")
    dados = bytearray(b"LaLa blender_peca".ljust(80, b" "))
    dados += struct.pack("<I", len(tris))
    for a, b, c in tris:
        (ax, ay, az), (bx, by, bz), (cx, cy, cz) = m.v[a], m.v[b], m.v[c]
        ux, uy, uz, wx, wy, wz = bx - ax, by - ay, bz - az, cx - ax, cy - ay, cz - az
        nx, ny, nz = uy * wz - uz * wy, uz * wx - ux * wz, ux * wy - uy * wx
        tam = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
        dados += registro.pack(nx / tam, ny / tam, nz / tam, ax, ay, az, bx, by, bz, cx, cy, cz, 0)
    with open(caminho, "wb") as arq:
        arq.write(dados)


def _limpar_cena() -> None:
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)


def construir(receita_json: str, saida_stl: str) -> None:
    try:
        with open(receita_json, encoding="utf-8") as arq:
            receita = json.load(arq)
    except (OSError, ValueError) as exc:
        raise ErroPeca(f"não consegui ler a receita: {exc}") from exc
    if not isinstance(receita, dict):
        raise ErroPeca("a receita precisa ser um objeto JSON")
    _limpar_cena()
    corpo = montar(receita["peca"] if "peca" in receita else receita)
    gravar_stl(saida_stl, corpo)  # vazia vira STL sem triângulos: impressao3d avisa "a peça ficou vazia"


# --- prévia -------------------------------------------------------------------------------------
def _ler_stl(caminho: str) -> Malha:
    """Leitor simples (binário ou texto), usado se o importador do Blender falhar."""
    with open(caminho, "rb") as arq:
        dados = arq.read()
    if len(dados) < 84:
        raise ErroPeca("o STL veio vazio")
    n = struct.unpack("<I", dados[80:84])[0]
    if 84 + 50 * n == len(dados):
        pontos = []
        for i in range(n):
            valores = struct.unpack_from("<12f", dados, 84 + 50 * i)
            pontos += [valores[3:6], valores[6:9], valores[9:12]]
    else:
        texto = dados.decode("ascii", "replace").split()
        pontos = [tuple(float(x) for x in texto[i + 1:i + 4]) for i, p in enumerate(texto) if p == "vertex"]
    return Malha(pontos, [(i, i + 1, i + 2) for i in range(0, len(pontos) - 2, 3)])


def _importar_stl(caminho: str):
    antes = set(bpy.data.objects)
    try:
        bpy.ops.wm.stl_import(filepath=caminho, global_scale=1.0, use_scene_unit=False,
                              forward_axis="Y", up_axis="Z")
        novos = [ob for ob in bpy.data.objects if ob not in antes and ob.type == "MESH"]
    except (AttributeError, RuntimeError, TypeError):
        novos = []
    if novos and len(novos[0].data.polygons):
        ob = novos[0]
        ob.data.transform(ob.matrix_world)  # tudo em coordenadas do mundo, matriz do objeto = identidade
        ob.matrix_world.identity()
        return ob
    for ob in novos:
        bpy.data.objects.remove(ob)
    m = _ler_stl(caminho)
    if not m.f:
        raise ErroPeca("o STL não tem triângulos")
    return _objeto(m, "peca", bpy.context.scene.collection)


def _vertices(ob) -> list:
    """Vértices da peça (a transformação do objeto já foi aplicada na malha)."""
    co = [0.0] * (3 * len(ob.data.vertices))
    ob.data.vertices.foreach_get("co", co)
    return [Vector((co[i], co[i + 1], co[i + 2])) for i in range(0, len(co), 3)]


def _direcao(azimute: float) -> Vector:
    """Da peça para a câmera: azimute 0 = de frente (-Y), 90 = da direita (+X); sobe ELEVACAO graus."""
    el, az = math.radians(ELEVACAO), math.radians(azimute)
    return Vector((math.cos(el) * math.sin(az), -math.cos(el) * math.cos(az), math.sin(el))).normalized()


def _amostras(ob) -> list:
    """Pontos sorteados na superfície (proporcionais à área), com a normal do triângulo de cada um."""
    malha = ob.data
    malha.calc_loop_triangles()
    n = len(malha.loop_triangles)
    areas, normais, indices = [0.0] * n, [0.0] * (3 * n), [0] * (3 * n)
    malha.loop_triangles.foreach_get("area", areas)
    malha.loop_triangles.foreach_get("normal", normais)
    malha.loop_triangles.foreach_get("vertices", indices)
    if n == 0 or sum(areas) <= 0:
        return []
    co = _vertices(ob)
    sorteio = random.Random(7)  # fixo: a mesma peça sempre sai com a mesma vista
    saida = []
    for t in sorteio.choices(range(n), weights=areas, k=AMOSTRAS):
        a, b, c = (co[k] for k in indices[3 * t:3 * t + 3])
        u, w = sorteio.random(), sorteio.random()
        if u + w > 1.0:
            u, w = 1.0 - u, 1.0 - w
        saida.append((a + (b - a) * u + (c - a) * w, Vector(normais[3 * t:3 * t + 3])))
    return saida


def _melhor_azimute(ob, tamanho: float) -> float:
    """Entre as quatro vistas diagonais, a que mostra mais superfície (raios contra a própria peça).

    Assim um suporte em L é visto pelo lado de dentro e os furos aparecem; empate fica com frente-direita."""
    amostras = _amostras(ob)
    if not amostras:
        return AZIMUTES[0]
    arvore = BVHTree.FromObject(ob, bpy.context.evaluated_depsgraph_get())
    folga = max(tamanho, 1.0) * 1e-4
    notas = []
    for azimute in AZIMUTES:
        d = _direcao(azimute)
        vistos = sum(1 for p, n in amostras
                     if n.dot(d) > 0.02 and arvore.ray_cast(p + (n + d) * folga, d, tamanho * 4)[0] is None)
        notas.append(vistos * (1.0 + PREFERENCIA if azimute == AZIMUTES[0] else 1.0))
    return AZIMUTES[notas.index(max(notas))]


def _camera(pontos: list, centro: Vector, azimute: float) -> float:
    """Câmera ortográfica isométrica (elevação ELEVACAO) que enquadra todos os pontos com folga."""
    direcao = _direcao(azimute)
    giro = (-direcao).to_track_quat("-Z", "Y")
    rot = giro.to_matrix()
    direita, cima = rot.col[0], rot.col[1]
    xs = [(p - centro).dot(direita) for p in pontos]
    ys = [(p - centro).dot(cima) for p in pontos]
    largura, altura = max(xs) - min(xs), max(ys) - min(ys)
    meio = centro + direita * (max(xs) + min(xs)) / 2 + cima * (max(ys) + min(ys)) / 2
    escala = max(largura, altura * LARGURA / ALTURA, 1.0) * MARGEM
    distancia = max((p - centro).length for p in pontos) * 4 + escala * 4 + 10.0
    dados = bpy.data.cameras.new("camera")
    dados.type = "ORTHO"
    dados.ortho_scale = escala
    dados.sensor_fit = "HORIZONTAL"
    dados.clip_start = 0.1
    dados.clip_end = distancia + escala * 40
    cam = bpy.data.objects.new("camera", dados)
    cam.location = meio + direcao * distancia
    cam.rotation_euler = giro.to_euler()
    bpy.context.scene.collection.objects.link(cam)
    bpy.context.scene.camera = cam
    return escala


def _ajustar_render(cena) -> None:
    """Workbench: luz de estúdio relativa à vista (igual em qualquer azimute), cor única, contorno e cavidade."""
    cena.render.engine = "BLENDER_WORKBENCH"
    cena.render.resolution_x, cena.render.resolution_y = LARGURA, ALTURA
    cena.render.resolution_percentage = 100
    cena.render.film_transparent = False
    imagem = cena.render.image_settings
    imagem.file_format = "PNG"
    imagem.color_mode = "RGB"
    imagem.color_depth = "8"
    try:
        cena.view_settings.view_transform = "Standard"  # cores fiéis (o AgX desbota o verde)
        cena.view_settings.look = "None"
    except TypeError:
        pass
    if cena.world is None:
        cena.world = bpy.data.worlds.new("fundo")
    cena.world.color = COR_FUNDO
    cena.display.render_aa = "16"
    s = cena.display.shading
    s.light = "STUDIO"
    for luz in LUZES_ESTUDIO:
        try:
            s.studio_light = luz
            break
        except TypeError:
            continue
    s.use_world_space_lighting = False
    s.color_type = "OBJECT"
    s.show_specular_highlight = True
    s.show_shadows = False  # sem piso, a sombra só escureceria a peça
    s.show_cavity = True
    s.cavity_type = "BOTH"
    s.show_object_outline = True
    s.object_outline_color = COR_CONTORNO


def previa(stl: str, png: str) -> None:
    _limpar_cena()
    peca = _importar_stl(stl)
    peca.color = COR_PECA
    pontos = _vertices(peca)
    minimo = Vector((min(p.x for p in pontos), min(p.y for p in pontos), min(p.z for p in pontos)))
    maximo = Vector((max(p.x for p in pontos), max(p.y for p in pontos), max(p.z for p in pontos)))
    centro, tamanho = (minimo + maximo) / 2, (maximo - minimo).length
    _camera(pontos, centro, _melhor_azimute(peca, tamanho))
    cena = bpy.context.scene
    _ajustar_render(cena)
    bpy.ops.render.render()
    # save_render grava no caminho literal (render.filepath trocaria "#" e "{...}" do nome da pasta)
    bpy.data.images["Render Result"].save_render(filepath=png)
    try:
        with open(png, "rb") as arq:
            if arq.read(8) != b"\x89PNG\r\n\x1a\n":
                raise ErroPeca("o render não gravou um PNG")
    except OSError as exc:
        raise ErroPeca(f"o render não gravou a prévia: {exc}") from exc


# --- entrada ------------------------------------------------------------------------------------
def main() -> None:
    try:  # o Python do Blender no Windows escreve em cp1252 no pipe; impressao3d lê UTF-8 (acentos da mensagem)
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    argv = sys.argv
    args = argv[argv.index("--") + 1:] if "--" in argv else []
    try:
        if len(args) != 3 or args[0] not in ("construir", "previa"):
            raise ErroPeca("uso: -- construir <canonica.json> <saida.stl> | -- previa <peca.stl> <previa.png>")
        modo, entrada, saida = args
        (construir if modo == "construir" else previa)(entrada, saida)
    except Exception as exc:  # noqa: BLE001 - toda falha vira a linha LALA_ERRO
        texto = " ".join(str(exc).split()) or type(exc).__name__
        if not isinstance(exc, ErroPeca):
            texto = f"{type(exc).__name__}: {texto}"
        print(f"{PREFIXO_ERRO} {texto[:400]}", flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
