"""Peças para impressão 3D (Anycubic Kobra S1): receita em JSON -> sólido -> .3mf e .stl prontos para o fatiador.

Como funciona
- O modelo NÃO desenha a malha nem escreve código: ele escreve uma RECEITA em JSON com uma lista fechada de
  operações (abaixo). O LaLa confere a receita, monta o sólido e grava os arquivos. Nada do que o modelo escreve
  é executado.
- Motor principal: manifold3d (sólido sempre fechado). Reserva: Blender (blender_peca.py), se instalado.
- A prévia em imagem é feita pelo Blender, quando houver.

Receita canônica (depois de normalizar() — é o que os dois motores recebem)
  {"nome": str, "material": "PLA", "peca": NÓ, "imprimir": {...}, "notas": str}
  NÓ: {"tipo": T, ..., "espelhar": ""|"x"|"y"|"z", "girar": [ax, ay, az], "mover": [x, y, z]}
      transformações aplicadas nesta ordem, em relação à origem; ângulos em graus (X, depois Y, depois Z)
  T = "caixa"      tamanho [x, y, z], raio_cantos r (arestas verticais), centro bool, segmentos n
      "cilindro"   diametro d, diametro_topo d2, altura h, centro bool, segmentos n  (base em z=0, eixo Z)
      "esfera"     diametro d, segmentos n (centro na origem)
      "perfil"     pontos [[x, y], ...], furos [[[x, y], ...], ...], altura h  (XY extrudado de z=0 a h)
      "revolucao"  pontos [[r, z], ...] (r >= 0), angulo a, segmentos n  (gira em volta de Z)
      "furo"       diametro d, posicao [x, y, z], direcao "-z"|"+z"|"-x"|"+x"|"-y"|"+y", profundidade p,
                   escareado {"diametro": D} ou None, rebaixo {"diametro": D, "profundidade": q} ou None, segmentos n
                   (sólido para subtrair: começa 1 mm fora da superfície e entra p mm na direção dada)
      "uniao" | "subtracao" | "intersecao"   itens [NÓ, ...]  (subtracao: o primeiro menos os outros)
      "matriz"     item NÓ, copias [nx, ny, nz], passo [dx, dy, dz]
      "circular"   item NÓ, copias n, angulo a  (cópias girando em volta de Z)
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import struct
import subprocess
import unicodedata
import zipfile
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np

import idioma
from idioma import N_, trad

PASTA = Path(os.environ.get("OPENJARVIS_HOME") or (Path.home() / ".openjarvis"))
SAIDA = PASTA / "saida" / "pecas"
ARQUIVO_CONFIG = PASTA / "impressao3d.json"
AQUI = Path(__file__).resolve().parent
SCRIPT_BLENDER = AQUI / "blender_peca.py"

IMPRESSORA = {"nome": "Anycubic Kobra S1", "volume": (250.0, 250.0, 250.0), "bico": 0.4,
              "perfil": "0.20mm Standard @Anycubic Kobra S1 0.4 nozzle"}
DENSIDADE = {"PLA": 1.24, "PLA+": 1.24, "PETG": 1.27, "ABS": 1.04, "ASA": 1.07, "TPU": 1.21}  # g/cm³
FILAMENTO_MM = 1.75
MOTORES = ("auto", "manifold", "blender")
FATIADOR = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "AnycubicSlicerNext" / "AnycubicSlicerNext.exe"

MAX_NOS = 400            # nós na receita
MAX_PROFUNDIDADE = 16    # aninhamento
MAX_INSTANCIAS = 600     # cópias somadas (matriz/circular)
MAX_MEDIDA = 1000.0      # mm, por primitiva (a peça final ainda precisa caber em 250)
MAX_POSICAO = 2000.0
MAX_PONTOS = 600
PAREDE_MINIMA = 0.8      # mm: abaixo disso o bico de 0,4 não faz duas linhas
FURO_MINIMO = 1.0
PASSANTE = 1000.0        # profundidade de um furo sem "profundidade"
CREATE_NO_WINDOW = 0x08000000


class ErroReceita(ValueError):
    """Receita inválida (a mensagem já vem no idioma atual)."""


# --- chaves e tipos em português ou inglês ------------------------------------
def _sem_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", str(texto)) if unicodedata.category(c) != "Mn").lower()


CHAVES = {
    "type": "tipo", "kind": "tipo", "size": "tamanho", "dimensions": "tamanho", "dimensoes": "tamanho",
    "diameter": "diametro", "radius": "raio", "height": "altura", "length": "altura",
    "top_diameter": "diametro_topo", "diameter_top": "diametro_topo", "points": "pontos",
    "holes": "furos", "angle": "angulo", "items": "itens", "children": "itens", "item": "item",
    "copies": "copias", "count": "copias", "step": "passo", "spacing": "passo", "position": "posicao",
    "direction": "direcao", "depth": "profundidade", "countersink": "escareado", "counterbore": "rebaixo",
    "rotate": "girar", "rotation": "girar", "move": "mover", "translate": "mover", "offset": "mover",
    "mirror": "espelhar", "center": "centro", "centered": "centro", "corner_radius": "raio_cantos",
    "name": "nome", "part": "peca", "root": "peca", "print": "imprimir", "notes": "notas",
    "segments": "segmentos",
}
TIPOS = {
    "box": "caixa", "cube": "caixa", "cuboid": "caixa", "cylinder": "cilindro", "cone": "cilindro",
    "sphere": "esfera", "profile": "perfil", "extrude": "perfil", "extrusion": "perfil", "polygon": "perfil",
    "revolve": "revolucao", "revolution": "revolucao", "lathe": "revolucao", "hole": "furo",
    "union": "uniao", "add": "uniao", "difference": "subtracao", "subtract": "subtracao",
    "intersection": "intersecao", "intersect": "intersecao", "array": "matriz", "grid": "matriz",
    "pattern": "matriz", "linear": "matriz", "polar": "circular",
}
DIRECOES = {"-z": (180.0, 0.0, 0.0), "+z": (0.0, 0.0, 0.0), "z": (0.0, 0.0, 0.0),
            "+x": (0.0, 90.0, 0.0), "x": (0.0, 90.0, 0.0), "-x": (0.0, -90.0, 0.0),
            "+y": (-90.0, 0.0, 0.0), "y": (-90.0, 0.0, 0.0), "-y": (90.0, 0.0, 0.0)}


def _chaves(no: dict) -> dict:
    return {CHAVES.get(k2, k2): v for k2, v in ((_sem_acentos(k).strip().replace(" ", "_"), v) for k, v in no.items())}


# --- normalização e conferência -----------------------------------------------
class _Normalizador:
    def __init__(self) -> None:
        self.nos = 0
        self.instancias = 1
        self.avisos: list[str] = []

    def erro(self, caminho: str, texto: str, **campos) -> ErroReceita:
        return ErroReceita(f"{caminho}: " + trad(texto, **campos))

    def numero(self, valor, caminho: str, nome: str, minimo: float | None = None, maximo: float = MAX_MEDIDA) -> float:
        if isinstance(valor, str):
            valor = valor.strip().replace(",", ".")
        try:
            x = float(valor)
        except (TypeError, ValueError):
            raise self.erro(caminho, "\"{nome}\" precisa ser um número (veio {valor!r}).", nome=nome, valor=valor)
        if not math.isfinite(x) or abs(x) > maximo:
            raise self.erro(caminho, "\"{nome}\" fora do limite ({valor}).", nome=nome, valor=valor)
        if minimo is not None and x < minimo:
            raise self.erro(caminho, "\"{nome}\" precisa ser no mínimo {minimo} (veio {valor}).",
                            nome=nome, minimo=minimo, valor=x)
        return x

    def vetor(self, valor, caminho: str, nome: str, n: int = 3, positivo: bool = False,
              maximo: float = MAX_POSICAO) -> list[float]:
        if not isinstance(valor, (list, tuple)) or len(valor) != n:
            raise self.erro(caminho, "\"{nome}\" precisa ser uma lista de {n} números.", nome=nome, n=n)
        return [self.numero(v, caminho, nome, 1e-6 if positivo else None, maximo) for v in valor]

    def diametro(self, no: dict, caminho: str, chave: str = "diametro", obrigatorio: bool = True,
                 minimo: float = 1e-3) -> float | None:
        if chave in no:
            return self.numero(no[chave], caminho, chave, minimo)
        if chave == "diametro" and "raio" in no:
            return 2 * self.numero(no["raio"], caminho, "raio", 1e-3)
        if obrigatorio:
            raise self.erro(caminho, "falta \"{nome}\".", nome=chave)
        return None

    @staticmethod
    def segmentos(diametro: float) -> int:
        """Lados de um círculo: cordas de ~0,4 mm (o bico), entre 24 e 192, múltiplo de 4."""
        n = int(math.ceil(math.pi * diametro / 0.4))
        return int(min(192, max(24, (n + 3) // 4 * 4)))

    def pontos(self, valor, caminho: str, nome: str = "pontos") -> list[list[float]]:
        if not isinstance(valor, (list, tuple)) or not 3 <= len(valor) <= MAX_PONTOS:
            raise self.erro(caminho, "\"{nome}\" precisa ter de 3 a {maximo} pontos [x, y].", nome=nome, maximo=MAX_PONTOS)
        return [self.vetor(p, caminho, nome, n=2) for p in valor]

    def aviso_espessura(self, caminho: str, valor: float, nome: str) -> None:
        if 0 < valor < PAREDE_MINIMA:
            self.avisos.append(trad("{caminho}: {nome} de {valor} mm é mais fino que 0,8 mm (duas linhas do bico); "
                                    "pode não sair na impressão.", caminho=caminho, nome=nome,
                                    valor=idioma.numero(valor, 2)))

    def caixa_oca(self, caixa: dict, oca: dict, caminho: str) -> dict:
        """Caixa oca (pote, gabinete): vira caixa externa menos a interna, já com as contas feitas aqui."""
        parede = self.numero(oca.get("parede", 2), caminho, "parede", 0.4)
        fundo = self.numero(oca.get("fundo", parede), caminho, "fundo", 0.4)
        aberta = bool(oca.get("aberta", True))
        x, y, z = caixa["tamanho"]
        ix, iy, iz = x - 2 * parede, y - 2 * parede, z - fundo - (0.0 if aberta else fundo)
        if min(ix, iy, iz) <= 0:
            raise self.erro(caminho, "as paredes são grossas demais para o tamanho da caixa.")
        self.aviso_espessura(caminho, parede, trad("a parede"))
        dx, dy, dz = (-x / 2, -y / 2, -z / 2) if caixa["centro"] else (0.0, 0.0, 0.0)
        r = max(caixa["raio_cantos"] - parede, 0.0)
        externa = {**caixa, "centro": False, "espelhar": "", "girar": [0.0, 0.0, 0.0], "mover": [dx, dy, dz]}
        interna = {"tipo": "caixa", "tamanho": [ix, iy, iz + (1.0 if aberta else 0.0)], "raio_cantos": r,
                   "centro": False, "segmentos": self.segmentos(2 * r) if r else 0, "espelhar": "",
                   "girar": [0.0, 0.0, 0.0], "mover": [dx + parede, dy + parede, dz + fundo]}
        return {"tipo": "subtracao", "itens": [externa, interna]}

    def no(self, bruto, caminho: str = "peca", profundidade: int = 0, fator: int = 1) -> dict:
        """fator: quantas vezes este nó será copiado pelas matrizes/circulares acima dele."""
        if not isinstance(bruto, dict):
            raise self.erro(caminho, "cada parte da peça precisa ser um objeto JSON com \"tipo\".")
        self.nos += 1
        if self.nos > MAX_NOS:
            raise self.erro(caminho, "a receita passou de {maximo} partes.", maximo=MAX_NOS)
        if profundidade > MAX_PROFUNDIDADE:
            raise self.erro(caminho, "a receita está aninhada demais (mais de {maximo} níveis).", maximo=MAX_PROFUNDIDADE)
        no = _chaves(bruto)
        tipo = TIPOS.get(_sem_acentos(no.get("tipo", "")), _sem_acentos(no.get("tipo", "")))
        if tipo != "furo" and "posicao" in no and "mover" not in no:
            no["mover"] = no.pop("posicao")  # os modelos escrevem "posicao" em qualquer peça
        saida: dict = {"tipo": tipo}
        if tipo == "caixa":
            saida["tamanho"] = self.vetor(no.get("tamanho"), caminho, "tamanho", positivo=True, maximo=MAX_MEDIDA)
            for eixo, v in zip("xyz", saida["tamanho"]):
                self.aviso_espessura(caminho, v, trad("a medida {eixo}", eixo=eixo))
            r = self.numero(no.get("raio_cantos", 0) or 0, caminho, "raio_cantos", 0.0)
            menor = min(saida["tamanho"][0], saida["tamanho"][1]) / 2
            saida["raio_cantos"] = min(r, menor * 0.999) if r > 0 else 0.0
            saida["centro"] = bool(no.get("centro", False))
            saida["segmentos"] = self.segmentos(2 * saida["raio_cantos"]) if saida["raio_cantos"] else 0
            oca = no.get("oca")
            if isinstance(oca, dict):
                saida = self.caixa_oca(saida, _chaves(oca), caminho)
            elif oca not in (None, False):
                raise self.erro(caminho, "\"oca\" precisa ser {exemplo}.", exemplo='{"parede": 2, "fundo": 2, "aberta": true}')
        elif tipo == "cilindro":
            d = self.diametro(no, caminho)
            d2 = self.diametro(no, caminho, "diametro_topo", obrigatorio=False, minimo=0.0)  # 0 = cone pontudo
            saida.update(diametro=d, diametro_topo=d if d2 is None else d2,
                         altura=self.numero(no.get("altura"), caminho, "altura", 1e-3),
                         centro=bool(no.get("centro", False)), segmentos=self.segmentos(max(d, d2 or 0)))
            self.aviso_espessura(caminho, d, trad("o diâmetro"))
            self.aviso_espessura(caminho, saida["altura"], trad("a altura"))
        elif tipo == "esfera":
            d = self.diametro(no, caminho)
            saida.update(diametro=d, segmentos=self.segmentos(d))
        elif tipo == "perfil":
            saida["pontos"] = self.pontos(no.get("pontos"), caminho)
            furos = no.get("furos") or []
            if not isinstance(furos, list):
                raise self.erro(caminho, "\"furos\" precisa ser uma lista de contornos.")
            saida["furos"] = [self.pontos(f, caminho, "furos") for f in furos[:50]]
            saida["altura"] = self.numero(no.get("altura"), caminho, "altura", 1e-3)
            self.aviso_espessura(caminho, saida["altura"], trad("a altura"))
        elif tipo == "revolucao":
            pts = self.pontos(no.get("pontos"), caminho)
            if any(p[0] < -1e-9 for p in pts):
                raise self.erro(caminho, "na revolução o raio (primeiro número de cada ponto) não pode ser negativo.")
            saida["pontos"] = [[max(0.0, p[0]), p[1]] for p in pts]
            saida["angulo"] = self.numero(no.get("angulo", 360), caminho, "angulo", 1.0, 360.0)
            saida["segmentos"] = self.segmentos(2 * max(p[0] for p in pts))
        elif tipo == "furo":
            d = self.diametro(no, caminho)
            if d < FURO_MINIMO:
                self.avisos.append(trad("{caminho}: furo de {d} mm é pequeno demais para sair limpo; "
                                        "o mínimo prático é 1 mm.", caminho=caminho, d=idioma.numero(d, 2)))
            direcao = _sem_acentos(no.get("direcao", "-z") or "-z").replace(" ", "")
            if direcao not in DIRECOES:
                raise self.erro(caminho, "\"direcao\" precisa ser -z, +z, -x, +x, -y ou +y (veio {valor!r}).", valor=direcao)
            prof = no.get("profundidade")
            saida.update(diametro=d, direcao=direcao if direcao[0] in "+-" else "+" + direcao,
                         posicao=self.vetor(no.get("posicao", no.get("mover", [0, 0, 0])), caminho, "posicao"),
                         profundidade=PASSANTE if prof in (None, "", "passante", "through")
                         else self.numero(prof, caminho, "profundidade", 1e-3),
                         escareado=None, rebaixo=None, segmentos=self.segmentos(d))
            esc = no.get("escareado")
            if isinstance(esc, dict):
                esc = _chaves(esc)
                saida["escareado"] = {"diametro": self.diametro(esc, caminho + ".escareado")}
            elif esc not in (None, False):
                raise self.erro(caminho, "\"escareado\" precisa ser {exemplo}.", exemplo='{"diametro": D}')
            reb = no.get("rebaixo")
            if isinstance(reb, dict):
                reb = _chaves(reb)
                saida["rebaixo"] = {"diametro": self.diametro(reb, caminho + ".rebaixo"),
                                    "profundidade": self.numero(reb.get("profundidade"), caminho + ".rebaixo",
                                                                "profundidade", 1e-3)}
            elif reb not in (None, False):
                raise self.erro(caminho, "\"rebaixo\" precisa ser {exemplo}.",
                                exemplo='{"diametro": D, "profundidade": p}')
            if saida["escareado"] or saida["rebaixo"]:
                saida["segmentos"] = self.segmentos(max(d, (saida["escareado"] or saida["rebaixo"])["diametro"]))
            no = {k: v for k, v in no.items() if k != "mover"}  # num furo, "mover" já virou a posição
        elif tipo in ("uniao", "subtracao", "intersecao"):
            itens = no.get("itens")
            if not isinstance(itens, list) or not itens:
                raise self.erro(caminho, "\"{tipo}\" precisa de \"itens\" (uma lista de partes).", tipo=tipo)
            saida["itens"] = [self.no(item, f"{caminho}.itens[{i}]", profundidade + 1, fator)
                              for i, item in enumerate(itens)]
            # Um furo é sempre algo a tirar: furo dentro de "uniao" vira subtração do resto, e numa "subtracao"
            # que começa por furo a base passa a ser a primeira parte que não é furo (erros comuns dos modelos).
            corpos = [i for i in saida["itens"] if not _so_furos(i)]
            furos = [i for i in saida["itens"] if _so_furos(i)]
            if furos and not corpos:
                raise self.erro(caminho, "só há furos aqui: falta a peça de onde tirá-los.")
            if furos and tipo == "uniao":
                base = corpos[0] if len(corpos) == 1 else {"tipo": "uniao", "itens": corpos, "espelhar": "",
                                                            "girar": [0.0, 0.0, 0.0], "mover": [0.0, 0.0, 0.0]}
                saida = {"tipo": "subtracao", "itens": [base, *furos]}
            elif tipo == "subtracao" and _so_furos(saida["itens"][0]):
                primeiro = next(i for i in saida["itens"] if not _so_furos(i))
                saida["itens"] = [primeiro] + [i for i in saida["itens"] if i is not primeiro]
        elif tipo == "matriz":
            copias = no.get("copias", [1, 1, 1])
            if isinstance(copias, (int, float, str)):
                copias = [copias, 1, 1]
            copias = (list(copias) + [1, 1, 1])[:3]
            saida["copias"] = [int(self.numero(c, caminho, "copias", 1, 500)) for c in copias]
            passo = no.get("passo", [0, 0, 0])
            passo = (list(passo) + [0, 0, 0])[:3] if isinstance(passo, (list, tuple)) else passo
            saida["passo"] = self.vetor(passo, caminho, "passo")
            n = saida["copias"][0] * saida["copias"][1] * saida["copias"][2]
            self.instancias += fator * (n - 1)  # cópias lado a lado somam; uma dentro da outra multiplica
            saida["item"] = self.no(no.get("item"), caminho + ".item", profundidade + 1, fator * n)
        elif tipo == "circular":
            saida["copias"] = int(self.numero(no.get("copias"), caminho, "copias", 1, 500))
            saida["angulo"] = self.numero(no.get("angulo", 360), caminho, "angulo", 0.0, 360.0)
            self.instancias += fator * (saida["copias"] - 1)
            saida["item"] = self.no(no.get("item"), caminho + ".item", profundidade + 1, fator * saida["copias"])
        else:
            raise self.erro(caminho, "tipo desconhecido {tipo!r}. Use: caixa, cilindro, esfera, perfil, revolucao, furo, "
                                     "uniao, subtracao, intersecao, matriz ou circular.", tipo=no.get("tipo"))
        if self.instancias > MAX_INSTANCIAS:
            raise self.erro(caminho, "cópias demais (mais de {maximo} no total).", maximo=MAX_INSTANCIAS)
        esp = _sem_acentos(no.get("espelhar", "") or "")
        if esp not in ("", "x", "y", "z"):
            raise self.erro(caminho, "\"espelhar\" precisa ser x, y ou z.")
        saida["espelhar"] = esp
        saida["girar"] = self.vetor(no.get("girar", [0, 0, 0]), caminho, "girar", maximo=3600)
        saida["mover"] = self.vetor(no.get("mover", [0, 0, 0]), caminho, "mover")
        return saida


def _so_furos(no: dict) -> bool:
    """O nó é só furo(s)? (um furo, ou uma matriz/circular/união feita só de furos)"""
    if no["tipo"] == "furo":
        return True
    if no["tipo"] in ("matriz", "circular"):
        return _so_furos(no["item"])
    if no["tipo"] == "uniao":
        return all(_so_furos(i) for i in no["itens"])
    return False


def anotar(texto: str, novo: bool = False) -> None:
    """Guarda o pedido e a resposta bruta do modelo em saida\\pecas\\ultimo_pedido.log (para auditar)."""
    try:
        SAIDA.mkdir(parents=True, exist_ok=True)
        with open(SAIDA / "ultimo_pedido.log", "w" if novo else "a", encoding="utf-8") as f:
            f.write(texto.rstrip() + "\n\n")
    except OSError:
        pass


def _slug(texto: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", _sem_acentos(texto or "")).strip("-")
    return (s or "peca")[:40]


def normalizar(receita) -> tuple[dict, list[str]]:
    """Confere a receita e devolve a forma canônica (o que os motores recebem) e os avisos."""
    if not isinstance(receita, dict):
        raise ErroReceita(trad("A receita precisa ser um objeto JSON."))
    r = _chaves(receita)
    if "peca" not in r and "tipo" in r:  # aceita a peça direto, sem o envelope
        r = {"peca": receita}
    if "peca" not in r:
        raise ErroReceita(trad("Falta a chave \"peca\" com a forma da peça."))
    n = _Normalizador()
    material = str(r.get("material") or "PLA").upper().replace(" ", "")
    canonica = {
        "nome": _slug(str(r.get("nome") or "peca")),
        "material": material if material in DENSIDADE else "PLA",
        "peca": n.no(r["peca"]),
        "imprimir": r.get("imprimir") if isinstance(r.get("imprimir"), dict) else {},
        "notas": str(r.get("notas") or "")[:1500],
    }
    if material not in DENSIDADE:
        n.avisos.append(trad("Material {material!r} desconhecido; usei a densidade do PLA.", material=material))
    return canonica, n.avisos


# --- motor manifold3d --------------------------------------------------------------
def manifold_disponivel() -> bool:
    try:
        import manifold3d  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def _construir_manifold(no: dict):
    import manifold3d as mf

    M, C = mf.Manifold, mf.CrossSection
    tipo = no["tipo"]
    if tipo == "caixa":
        x, y, z = no["tamanho"]
        if no["raio_cantos"] > 0:
            r = no["raio_cantos"]
            base = C.square((x - 2 * r, y - 2 * r)).translate((r, r)).offset(r, mf.JoinType.Round, 2.0, no["segmentos"])
            corpo = M.extrude(base, z)
        else:
            corpo = M.cube((x, y, z))
        if no["centro"]:
            corpo = corpo.translate((-x / 2, -y / 2, -z / 2))
    elif tipo == "cilindro":
        corpo = M.cylinder(no["altura"], no["diametro"] / 2, no["diametro_topo"] / 2, no["segmentos"], no["centro"])
    elif tipo == "esfera":
        corpo = M.sphere(no["diametro"] / 2, no["segmentos"])
    elif tipo == "perfil":
        corpo = M.extrude(C([no["pontos"], *no["furos"]], mf.FillRule.EvenOdd), no["altura"])
    elif tipo == "revolucao":
        corpo = M.revolve(C([no["pontos"]], mf.FillRule.EvenOdd), no["segmentos"], no["angulo"])
    elif tipo == "furo":
        r, n = no["diametro"] / 2, no["segmentos"]
        partes = [M.cylinder(no["profundidade"] + 1.0, r, r, n).translate((0, 0, -1.0))]
        if no["escareado"]:
            R = max(no["escareado"]["diametro"] / 2, r)
            partes.append(M.cylinder(R - r + 1.0, R + 1.0, r, n).translate((0, 0, -1.0)))  # cone de 90°
        if no["rebaixo"]:
            R = max(no["rebaixo"]["diametro"] / 2, r)
            partes.append(M.cylinder(no["rebaixo"]["profundidade"] + 1.0, R, R, n).translate((0, 0, -1.0)))
        corpo = M.batch_boolean(partes, mf.OpType.Add) if len(partes) > 1 else partes[0]
        corpo = corpo.rotate(DIRECOES[no["direcao"]]).translate(tuple(no["posicao"]))
    elif tipo in ("uniao", "subtracao", "intersecao"):
        partes = [_construir_manifold(i) for i in no["itens"]]
        op = {"uniao": mf.OpType.Add, "subtracao": mf.OpType.Subtract, "intersecao": mf.OpType.Intersect}[tipo]
        corpo = M.batch_boolean(partes, op) if len(partes) > 1 else partes[0]
    elif tipo == "matriz":
        item = _construir_manifold(no["item"])
        nx, ny, nz = no["copias"]
        dx, dy, dz = no["passo"]
        copias = [item.translate((i * dx, j * dy, k * dz)) for i in range(nx) for j in range(ny) for k in range(nz)]
        corpo = M.batch_boolean(copias, mf.OpType.Add) if len(copias) > 1 else copias[0]
    elif tipo == "circular":
        item = _construir_manifold(no["item"])
        n, ang = no["copias"], no["angulo"]
        passo = ang / n if ang >= 360 - 1e-9 else (ang / (n - 1) if n > 1 else 0.0)
        copias = [item.rotate((0, 0, i * passo)) for i in range(n)]
        corpo = M.batch_boolean(copias, mf.OpType.Add) if len(copias) > 1 else copias[0]
    else:  # normalizar() já barrou
        raise ErroReceita(trad("tipo desconhecido {tipo!r}.", tipo=tipo))
    if no["espelhar"]:
        corpo = corpo.mirror({"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}[no["espelhar"]])
    if any(no["girar"]):
        corpo = corpo.rotate(tuple(no["girar"]))
    if any(no["mover"]):
        corpo = corpo.translate(tuple(no["mover"]))
    return corpo


def ajustar_entradas_de_furos(no: dict, avisos: list[str]) -> None:
    """Furo que começa DENTRO da peça (na direção em que entra) passa a começar na face da base.

    Erro comum dos modelos: pôr a "posicao" no meio da espessura; o furo cortava só uma parte e o escareado
    ou rebaixo ficava escondido. Só mexe em furos diretos de uma subtração, sem girar/mover próprios."""
    for filho in no.get("itens", []) + ([no["item"]] if "item" in no else []):
        ajustar_entradas_de_furos(filho, avisos)
    if no["tipo"] != "subtracao":
        return
    import manifold3d as mf

    base = _construir_manifold(no["itens"][0])
    for furo in no["itens"][1:]:
        if furo["tipo"] != "furo" or any(furo["girar"]) or any(furo["mover"]) or furo["espelhar"]:
            continue
        eixo = "xyz".index(furo["direcao"][1])
        para_fora = "+" if furo["direcao"][0] == "-" else "-"  # o lado de onde o furo vem
        p = furo["posicao"][eixo]
        # Sonda: cilindro um pouco mais fino que o furo, da entrada para fora. Só conta o material ENCOSTADO na
        # entrada (o L de exemplo tem a parede ao lado, não em cima dos furos; uma aba solta mais acima também não).
        r = furo["diametro"] / 2 * 0.9
        sonda = mf.Manifold.cylinder(PASSANTE, r, r, 24).rotate(DIRECOES[para_fora + "xyz"[eixo]])
        sonda = sonda.translate(tuple(furo["posicao"]))
        acima = mf.Manifold.batch_boolean([base, sonda], mf.OpType.Intersect)
        if acima.is_empty() or acima.volume() < 1e-6:
            continue
        lado = eixo if para_fora == "+" else 3 + eixo  # a ponta de cada pedaço do lado da entrada
        encostados = [m for m in acima.decompose() if abs(m.bounding_box()[lado] - p) < 1e-3]
        if not encostados:
            continue
        caixa = encostados[0].bounding_box()
        face = caixa[3 + eixo] if para_fora == "+" else caixa[eixo]
        if abs(face - p) > 1e-6:
            furo["posicao"][eixo] = face
            avisos.append(trad("o furo de {d} mm começava dentro da peça ({eixo} = {p} mm); a entrada passou para a "
                               "face ({eixo} = {face} mm).", d=idioma.numero(furo["diametro"], 2),
                               eixo="xyz"[eixo], p=idioma.numero(p, 2), face=idioma.numero(face, 2)))


def malha_manifold(canonica: dict) -> tuple[np.ndarray, np.ndarray]:
    corpo = _construir_manifold(canonica["peca"])
    if corpo.is_empty():
        raise ErroReceita(trad("A peça ficou vazia: a subtração removeu tudo ou as partes não se tocam."))
    malha = corpo.to_mesh()
    return np.asarray(malha.vert_properties, dtype=np.float64)[:, :3], np.asarray(malha.tri_verts, dtype=np.int64)


# --- Blender (motor reserva e prévia) ------------------------------------------------
def blender() -> Path | None:
    """O blender.exe instalado (LALA_BLENDER manda; senão a versão mais nova em Arquivos de Programas)."""
    escolhido = os.environ.get("LALA_BLENDER")
    if escolhido and Path(escolhido).is_file():
        return Path(escolhido)
    base = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Blender Foundation"
    achados = sorted(base.glob("Blender*/blender.exe"), key=lambda p: [int(x) if x.isdigit() else 0
                                                                        for x in re.findall(r"\d+", p.parent.name)])
    return achados[-1] if achados else None


def _rodar_blender(*argumentos: str, tempo: int = 180) -> None:
    exe = blender()
    if exe is None or not SCRIPT_BLENDER.is_file():
        raise ErroReceita(trad("O Blender não foi encontrado neste PC."))
    r = subprocess.run([str(exe), "-b", "--factory-startup", "--python", str(SCRIPT_BLENDER), "--", *argumentos],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=tempo,
                       creationflags=CREATE_NO_WINDOW)
    erro = next((linha[len("LALA_ERRO:"):].strip() for linha in (r.stdout + "\n" + r.stderr).splitlines()
                 if linha.startswith("LALA_ERRO:")), "")
    if r.returncode != 0 or erro:
        raise ErroReceita(trad("O Blender falhou: {erro}", erro=erro or (r.stderr or r.stdout).strip()[-300:]))


def malha_blender(canonica: dict, pasta: Path) -> tuple[np.ndarray, np.ndarray]:
    receita = pasta / "_canonica.json"
    bruto = pasta / "_blender.stl"
    receita.write_text(json.dumps(canonica, ensure_ascii=False), encoding="utf-8")
    try:
        _rodar_blender("construir", str(receita), str(bruto))
        return ler_stl(bruto)
    finally:
        for f in (receita, bruto):
            try:
                f.unlink()
            except OSError:
                pass


def previa_blender(stl: Path, png: Path) -> bool:
    try:
        _rodar_blender("previa", str(stl), str(png), tempo=120)
        return png.is_file()
    except (ErroReceita, OSError, subprocess.TimeoutExpired):
        return False


# --- malha: medidas, posição na mesa e arquivos --------------------------------------
def _soldar(vertices: np.ndarray, triangulos: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Junta vértices repetidos (STL vindo do Blender) para o 3MF ficar menor e fechado."""
    chave = np.round(vertices, 5)
    unicos, inverso = np.unique(chave, axis=0, return_inverse=True)
    tris = inverso.reshape(-1)[triangulos]
    boas = (tris[:, 0] != tris[:, 1]) & (tris[:, 1] != tris[:, 2]) & (tris[:, 0] != tris[:, 2])
    return unicos, tris[boas]


def medidas(vertices: np.ndarray, triangulos: np.ndarray) -> dict:
    a, b, c = (vertices[triangulos[:, i]] for i in range(3))
    volume = float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)
    area = float(np.linalg.norm(np.cross(b - a, c - a), axis=1).sum() / 2.0)
    minimo, maximo = vertices.min(axis=0), vertices.max(axis=0)
    return {"volume": abs(volume), "area": area, "minimo": minimo.tolist(), "maximo": maximo.tolist(),
            "tamanho": (maximo - minimo).tolist(), "triangulos": int(len(triangulos))}


def na_mesa(vertices: np.ndarray) -> np.ndarray:
    """Apoia a peça em z = 0 e centraliza no meio da mesa (125, 125)."""
    minimo, maximo = vertices.min(axis=0), vertices.max(axis=0)
    centro_mesa = np.array([IMPRESSORA["volume"][0] / 2, IMPRESSORA["volume"][1] / 2])
    deslocamento = np.array([*(centro_mesa - (minimo[:2] + maximo[:2]) / 2), -minimo[2]])
    return vertices + deslocamento


def gravar_stl(caminho: Path, vertices: np.ndarray, triangulos: np.ndarray, nome: str = "LaLa") -> None:
    v = vertices.astype(np.float32)
    a, b, c = v[triangulos[:, 0]], v[triangulos[:, 1]], v[triangulos[:, 2]]
    normais = np.cross(b - a, c - a)
    tam = np.linalg.norm(normais, axis=1, keepdims=True)
    normais = np.divide(normais, tam, out=np.zeros_like(normais), where=tam > 0)
    registro = np.zeros(len(triangulos), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    registro["n"], registro["v"] = normais, np.stack([a, b, c], axis=1)
    with open(caminho, "wb") as f:
        f.write(f"LaLa impressao3d: {nome}".encode("ascii", "replace")[:80].ljust(80, b" "))
        f.write(struct.pack("<I", len(triangulos)))
        f.write(registro.tobytes())


def ler_stl(caminho: Path) -> tuple[np.ndarray, np.ndarray]:
    dados = caminho.read_bytes()
    if len(dados) < 84:
        raise ErroReceita(trad("O arquivo STL veio vazio."))
    n = struct.unpack("<I", dados[80:84])[0]
    if 84 + 50 * n == len(dados):  # STL binário
        reg = np.frombuffer(dados[84:84 + 50 * n],
                            dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
        vertices = reg["v"].reshape(-1, 3).astype(np.float64)
    else:  # STL em texto
        numeros = re.findall(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)", dados)
        vertices = np.array(numeros, dtype=np.float64).reshape(-1, 3)
    triangulos = np.arange(len(vertices), dtype=np.int64).reshape(-1, 3)
    return _soldar(vertices, triangulos)


def gravar_3mf(caminho: Path, vertices: np.ndarray, triangulos: np.ndarray, nome: str) -> None:
    linhas_v = "".join(f'<vertex x="{x:.4f}" y="{y:.4f}" z="{z:.4f}"/>' for x, y, z in vertices.tolist())
    linhas_t = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in triangulos.tolist())
    nome_xml = escape(nome)
    modelo = ('<?xml version="1.0" encoding="UTF-8"?>\n'
              '<model unit="millimeter" xml:lang="en-US" '
              'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
              f'<metadata name="Title">{nome_xml}</metadata><metadata name="Application">LaLa</metadata>'
              f'<resources><object id="1" type="model" name="{nome_xml}"><mesh><vertices>{linhas_v}</vertices>'
              f'<triangles>{linhas_t}</triangles></mesh></object></resources>'
              '<build><item objectid="1"/></build></model>')
    tipos = ('<?xml version="1.0" encoding="UTF-8"?>\n'
             '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
             '</Types>')
    relacoes = ('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Target="/3D/3dmodel.model" Id="rel0" '
                'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
    with zipfile.ZipFile(caminho, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", tipos)
        z.writestr("_rels/.rels", relacoes)
        z.writestr("3D/3dmodel.model", modelo)


# --- configuração (motor) e última peça ---------------------------------------------
def _config() -> dict:
    try:
        dados = json.loads(ARQUIVO_CONFIG.read_text(encoding="utf-8"))
        return dados if isinstance(dados, dict) else {}
    except (OSError, ValueError):
        return {}


def _gravar_config(cfg: dict) -> None:
    PASTA.mkdir(parents=True, exist_ok=True)
    ARQUIVO_CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")


def motor_escolhido() -> str:
    m = _config().get("motor", "auto")
    return m if m in MOTORES else "auto"


def ultima() -> dict | None:
    """A última peça montada: {"pasta", "receita", "stl", "3mf", "png"} ou None."""
    pasta = _config().get("ultima")
    if not pasta or not (Path(pasta) / "receita.json").is_file():
        return None
    p = Path(pasta)
    try:
        dados = json.loads((p / "receita.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    resultado = dados.get("resultado") or {}
    nome = (dados.get("canonica") or {}).get("nome") or "peca"
    return {"pasta": p, "receita": dados.get("receita"), "stl": Path(resultado.get("stl") or p / f"{nome}.stl"),
            "3mf": Path(resultado.get("tmf") or p / f"{nome}.3mf"), "png": p / "previa.png"}


# --- montar e salvar --------------------------------------------------------------------
def construir(receita, previa: bool = True, motor: str | None = None) -> dict:
    """Confere, monta, apoia na mesa, grava .3mf/.stl/receita (e a prévia) e devolve o relatório."""
    canonica, avisos = normalizar(receita)
    motor = motor or motor_escolhido()
    if motor == "auto":
        motor = "manifold" if manifold_disponivel() else ("blender" if blender() else "")
    if not motor:
        raise ErroReceita(trad("Nenhum motor para montar a peça: instale a manifold3d (o instalador oferece) "
                               "ou o Blender."))
    if motor == "manifold" and not manifold_disponivel():
        raise ErroReceita(trad("A manifold3d não está instalada. Use `/peca motor blender` ou rode o instalador de novo."))
    if motor == "blender" and not blender():
        raise ErroReceita(trad("O Blender não foi encontrado neste PC. Use `/peca motor manifold`."))
    if manifold_disponivel():  # a conferência das entradas usa a manifold3d para medir a base
        ajustar_entradas_de_furos(canonica["peca"], avisos)
    base = SAIDA / f"{canonica['nome']}-{datetime.now():%Y%m%d-%H%M%S}"
    pasta, n = base, 1
    while pasta.exists():  # duas peças no mesmo segundo: cada uma na sua pasta (a recusada nunca apaga a boa)
        n += 1
        pasta = base.with_name(f"{base.name}-{n}")
    pasta.mkdir(parents=True)
    try:
        if motor == "manifold":
            vertices, triangulos = malha_manifold(canonica)
        else:
            vertices, triangulos = malha_blender(canonica, pasta)
        if len(triangulos) == 0:
            raise ErroReceita(trad("A peça ficou vazia: a subtração removeu tudo ou as partes não se tocam."))
        vertices = na_mesa(vertices)
        info = medidas(vertices, triangulos)
        limite = IMPRESSORA["volume"]
        estouro = [f"{e} {t:.1f} mm" for e, t, m in zip("XYZ", info["tamanho"], limite) if t > m + 1e-6]
        if estouro:
            raise ErroReceita(trad("A peça não cabe na Kobra S1 (máximo 250 × 250 × 250 mm): {medidas}. "
                                   "Divida a peça em partes ou diminua as medidas.", medidas=", ".join(estouro)))
    except Exception:
        shutil.rmtree(pasta, ignore_errors=True)  # peça recusada não deixa pasta vazia em saida\pecas
        raise
    nome = canonica["nome"]
    stl, tmf, png = pasta / f"{nome}.stl", pasta / f"{nome}.3mf", pasta / "previa.png"
    gravar_stl(stl, vertices, triangulos, nome)
    gravar_3mf(tmf, vertices, triangulos, nome)
    densidade = DENSIDADE[canonica["material"]]
    casca = min(info["volume"], info["area"] * 1.0)  # ~3 perímetros e camadas de topo/fundo
    estimado = casca + (info["volume"] - casca) * 0.15  # preenchimento de 15%
    info.update(motor=motor, avisos=avisos, material=canonica["material"],
                massa_macica=info["volume"] / 1000 * densidade, massa_estimada=estimado / 1000 * densidade,
                filamento_m=estimado / (math.pi * (FILAMENTO_MM / 2) ** 2) / 1000,
                pasta=str(pasta), stl=str(stl), tmf=str(tmf),
                previa=str(png) if previa and blender() and previa_blender(stl, png) else "")
    (pasta / "receita.json").write_text(json.dumps({"receita": receita, "canonica": canonica, "resultado": {
        k: v for k, v in info.items() if k not in ("avisos",)}, "avisos": avisos}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    cfg = _config()
    cfg["ultima"] = str(pasta)
    _gravar_config(cfg)
    info["canonica"] = canonica
    return info


def relatorio(info: dict) -> str:
    """Texto para a conversa, no idioma atual."""
    x, y, z = info["tamanho"]
    num = idioma.numero
    linhas = [trad("**Peça pronta: {nome}**", nome=info["canonica"]["nome"]), "",
              trad("- Medidas: {x} × {y} × {z} mm (cabe na Kobra S1)", x=num(x, 1), y=num(y, 1), z=num(z, 1)),
              trad("- Volume: {v} cm³ · {material}: cerca de {g} g e {m} m de filamento (com 15% de preenchimento; "
                   "maciça seria {gm} g)", v=num(info["volume"] / 1000, 1), material=info["material"],
                   g=num(info["massa_estimada"], 0), m=num(info["filamento_m"], 1), gm=num(info["massa_macica"], 0)),
              trad("- Arquivos: `{tmf}` e `{stl}`", tmf=info["tmf"], stl=info["stl"])]
    if info["previa"]:
        linhas.append(trad("- Prévia: `{png}` (`/peca ver` abre)", png=info["previa"]))
    imp = info["canonica"].get("imprimir") or {}
    sugestao = [trad("perfil \"{perfil}\"", perfil=IMPRESSORA["perfil"])]
    if imp.get("orientacao"):
        sugestao.append(trad("orientação: {o}", o=str(imp["orientacao"])[:120]))
    if "suportes" in imp:
        sugestao.append(trad("com suportes") if imp.get("suportes") else trad("sem suportes"))
    if imp.get("preenchimento"):
        sugestao.append(trad("preenchimento {p}%", p=imp["preenchimento"]))
    linhas.append(trad("- Para imprimir: {sugestao}.", sugestao="; ".join(sugestao)))
    if info["canonica"].get("notas"):
        linhas.append(trad("- Premissas: {notas}", notas=info["canonica"]["notas"]))
    for aviso in info["avisos"]:
        linhas.append(trad("- Atenção: {aviso}", aviso=aviso))
    linhas += ["", trad("`/peca abrir` abre no Anycubic Slicer Next: escolha o perfil da Kobra S1, clique em Fatiar e "
                        "envie para a impressora. `/peca ajustar <mudança>` refaz a peça.")]
    return "\n".join(linhas)


# --- conversa com o modelo ------------------------------------------------------------
INSTRUCAO = N_(
    "Você projeta peças para impressão 3D FDM na impressora Anycubic Kobra S1 (volume 250 × 250 × 250 mm, bico "
    "0,4 mm). Você NÃO desenha a malha: você escreve uma RECEITA em JSON que o LaLa transforma no arquivo de "
    "impressão. Responda SÓ com um bloco ```json contendo um objeto, sem texto antes ou depois.\n\n"
    "Formato:\n"
    "{\"nome\": \"nome-curto\", \"material\": \"PLA\", \"peca\": NÓ, \"imprimir\": {\"orientacao\": \"como apoiar na "
    "mesa\", \"suportes\": false, \"preenchimento\": 20}, \"notas\": \"premissas que você adotou\"}\n\n"
    "NÓS (medidas em mm, ângulos em graus; z para cima, a mesa em z = 0):\n"
    "- {\"tipo\":\"caixa\",\"tamanho\":[x,y,z]}: canto em (0,0,0). Opcional \"raio_cantos\" (arredonda as arestas "
    "verticais) e \"centro\": true. Para caixa, pote ou gabinete, use \"oca\":{\"parede\":e,\"fundo\":f,\"aberta\":true} "
    "(o LaLa tira o interior; \"aberta\": false fecha também o topo).\n"
    "- {\"tipo\":\"cilindro\",\"diametro\":d,\"altura\":h}: base em z=0, eixo Z passando por (0,0). Opcional "
    "\"diametro_topo\" (cone) e \"centro\": true.\n"
    "- {\"tipo\":\"esfera\",\"diametro\":d}: centro na origem.\n"
    "- {\"tipo\":\"perfil\",\"pontos\":[[x,y],...],\"altura\":h}: polígono no plano XY extrudado de z=0 até h. "
    "Opcional \"furos\":[[[x,y],...]] (contornos vazados).\n"
    "- {\"tipo\":\"revolucao\",\"pontos\":[[r,z],...]}: perfil (raio, altura) girado em volta do eixo Z, r >= 0.\n"
    "- {\"tipo\":\"furo\",\"diametro\":d,\"posicao\":[x,y,z],\"direcao\":\"-z\"}: sólido para SUBTRAIR. Começa no "
    "ponto da superfície e entra na peça na direção dada (-z, +z, -x, +x, -y, +y); sem \"profundidade\" atravessa "
    "tudo. Opcional \"escareado\":{\"diametro\":D} (cabeça chata) ou \"rebaixo\":{\"diametro\":D,\"profundidade\":p}.\n"
    "- {\"tipo\":\"uniao\",\"itens\":[...]}, {\"tipo\":\"subtracao\",\"itens\":[BASE, o que remover, ...]}, "
    "{\"tipo\":\"intersecao\",\"itens\":[...]}.\n"
    "- {\"tipo\":\"matriz\",\"item\":NÓ,\"copias\":[nx,ny,nz],\"passo\":[dx,dy,dz]}: cópias em grade.\n"
    "- {\"tipo\":\"circular\",\"item\":NÓ,\"copias\":n}: cópias girando em volta do eixo Z.\n"
    "Qualquer nó aceita \"espelhar\":\"x\"|\"y\"|\"z\", \"girar\":[ax,ay,az] e \"mover\":[x,y,z], aplicados nessa "
    "ordem em relação à origem.\n\n"
    "Regras de projeto para a Kobra S1:\n"
    "- Paredes com pelo menos 1,2 mm; detalhes com menos de 0,8 mm não saem.\n"
    "- Furos para parafuso (com folga): M3 3,4 mm; M4 4,5 mm; M5 5,5 mm; M6 6,6 mm; M8 8,8 mm. Porca M3: "
    "sextavado de 6,4 mm entre faces.\n"
    "- Encaixe entre peças impressas: folga de 0,2 mm (justo) a 0,4 mm (solto) por lado.\n"
    "- Apoie a maior face plana na mesa (z = 0); evite saliências acima de 45° e pontes longas. Se precisar de "
    "suporte, diga em \"imprimir\".\n"
    "- Arredondar cantos verticais (raio_cantos) deixa a peça mais forte.\n"
    "- A peça inteira precisa caber em 250 × 250 × 250 mm.\n"
    "- Use exatamente as medidas do usuário. Se faltar alguma, escolha um valor razoável e explique em \"notas\".\n"
    "- Faça cada furo começar numa superfície real da peça.\n"
    "- A \"posicao\" do furo fica NA FACE por onde ele entra: furando de cima para baixo (direcao -z), z é a altura "
    "do topo da peça; x e y são o centro do furo.\n"
    "- \"A N mm da borda\" quer dizer o CENTRO do furo a N mm da borda. Nunca mude posições que o usuário deu.\n"
    "- Escareado (cabeça chata): M3 6,5 mm; M4 8,5 mm; M5 10,5 mm. Rebaixo (cabeça cilíndrica): M3 6,5 mm com "
    "3,5 mm de fundo; M4 8,5 mm com 4,5 mm.\n\n"
    "Exemplo: suporte em L de 40 × 30 × 20 mm, 4 mm de espessura, dois furos M4 na base:\n"
    "```json\n"
    "{\"nome\":\"suporte-L\",\"material\":\"PLA\",\"peca\":{\"tipo\":\"subtracao\",\"itens\":[\n"
    " {\"tipo\":\"uniao\",\"itens\":[{\"tipo\":\"caixa\",\"tamanho\":[40,30,4]},{\"tipo\":\"caixa\",\"tamanho\":[40,4,20]}]},\n"
    " {\"tipo\":\"furo\",\"diametro\":4.5,\"posicao\":[10,17,4],\"direcao\":\"-z\"},\n"
    " {\"tipo\":\"furo\",\"diametro\":4.5,\"posicao\":[30,17,4],\"direcao\":\"-z\"}]},\n"
    " \"imprimir\":{\"orientacao\":\"base na mesa\",\"suportes\":false,\"preenchimento\":30},"
    "\"notas\":\"furos M4 com folga (4,5 mm)\"}\n"
    "```\n\n"
    "Exemplo: placa de 80 × 50 × 5 mm, cantos com raio de 5 mm, 4 furos M3 escareados a 5 mm das bordas:\n"
    "```json\n"
    "{\"nome\":\"placa-80x50\",\"material\":\"PLA\",\"peca\":{\"tipo\":\"subtracao\",\"itens\":[\n"
    " {\"tipo\":\"caixa\",\"tamanho\":[80,50,5],\"raio_cantos\":5},\n"
    " {\"tipo\":\"matriz\",\"item\":{\"tipo\":\"furo\",\"diametro\":3.4,\"posicao\":[5,5,5],\"direcao\":\"-z\","
    "\"escareado\":{\"diametro\":6.5}},\"copias\":[2,2,1],\"passo\":[70,40,0]}]},\n"
    " \"imprimir\":{\"orientacao\":\"face de 80 × 50 na mesa\",\"suportes\":false,\"preenchimento\":20},"
    "\"notas\":\"centro dos furos a 5 mm das bordas\"}\n"
    "```")


def instrucao() -> str:
    return trad(INSTRUCAO)


def mensagem_para_o_modelo(pedido: dict) -> str:
    """O texto do usuário para o modelo (pedido novo ou ajuste da última receita)."""
    if pedido["modo"] == "ajustar":
        return trad("Receita atual:\n```json\n{receita}\n```\nMudança pedida: {mudanca}\nResponda com a receita "
                    "COMPLETA atualizada.", receita=json.dumps(pedido["anterior"], ensure_ascii=False),
                    mudanca=pedido["texto"])
    return trad("Peça pedida: {texto}", texto=pedido["texto"])


def extrair_receita(texto: str) -> dict:
    """O objeto JSON da resposta do modelo (bloco ```json ou o primeiro {...} completo)."""
    bloco = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", texto or "", re.S)
    candidato = bloco.group(1) if bloco else ""
    if not candidato:
        inicio, fim = (texto or "").find("{"), (texto or "").rfind("}")
        candidato = texto[inicio:fim + 1] if 0 <= inicio < fim else ""
    if not candidato:
        raise ErroReceita(trad("A resposta não trouxe uma receita em JSON."))
    try:
        dados = json.loads(candidato)
    except ValueError as exc:
        raise ErroReceita(trad("O JSON da receita está com erro: {erro}", erro=exc)) from exc
    if not isinstance(dados, dict):
        raise ErroReceita(trad("A receita precisa ser um objeto JSON."))
    return dados


# --- comandos ---------------------------------------------------------------------------
AJUDA = N_(
    "**Peças para impressão 3D** (Anycubic Kobra S1)\n\n"
    "- `/peca <o que você precisa, com as medidas>`: o LaLa projeta a peça e grava `.3mf` e `.stl` prontos para o "
    "Anycubic Slicer Next. Ex.: `/peca suporte em L 40x30x20 mm, 4 mm de espessura, dois furos M4 na base`.\n"
    "- `/peca ajustar <mudança>`: refaz a última peça (ex.: `/peca ajustar furos de 5 mm`).\n"
    "- `/peca ver` abre a prévia; `/peca abrir` abre no Anycubic Slicer Next; `/peca pasta` abre a pasta.\n"
    "- `/peca arquivo <receita.json>`: monta uma receita escrita à mão, sem o modelo.\n"
    "- `/peca motor auto|manifold|blender`: escolhe quem monta a peça.")

_SUB = re.compile(r"^\s*/peca\b\s*(\S*)\s*(.*)$", re.S | re.I)


def pedido_com_modelo(pedido: str) -> dict | None:
    """Pedidos que o motor da janela trata (com ou sem o modelo): novo, ajustar, arquivo. None se não for /peca."""
    m = _SUB.match(pedido or "")
    if not m:
        return None
    sub, resto = _sem_acentos(m.group(1)), m.group(2).strip()
    if sub in ("", "ajuda", "ver", "abrir", "pasta", "motor"):
        return None  # comandos rápidos: comando()
    if sub == "ajustar":
        anterior = ultima()
        return {"modo": "ajustar", "texto": resto, "anterior": anterior["receita"] if anterior else None}
    if sub == "arquivo":
        return {"modo": "arquivo", "caminho": resto.strip().strip('"')}
    return {"modo": "novo", "texto": (m.group(1) + " " + resto).strip()}


def _abrir(caminho: Path, programa: Path | None = None) -> None:
    if programa and programa.is_file():
        subprocess.Popen([str(programa), str(caminho)], creationflags=CREATE_NO_WINDOW)
    else:
        os.startfile(str(caminho))  # noqa: S606 - arquivo gerado pelo próprio LaLa


def comando(pedido: str, canal: str = "pc") -> str | None:
    m = _SUB.match(pedido or "")
    if not m:
        return None
    sub, resto = _sem_acentos(m.group(1)), _sem_acentos(m.group(2).strip())
    if sub in ("", "ajuda"):
        return trad(AJUDA) + "\n\n" + trad("Motor agora: {motor} (manifold3d: {mf}; Blender: {bl}).",
                                           motor=motor_escolhido(),
                                           mf=trad("instalada") if manifold_disponivel() else trad("não instalada"),
                                           bl=trad("encontrado") if blender() else trad("não encontrado"))
    if sub == "motor":
        if resto not in MOTORES:
            return trad("Use `/peca motor auto`, `/peca motor manifold` ou `/peca motor blender`. Agora: {motor}.",
                        motor=motor_escolhido())
        cfg = _config()
        cfg["motor"] = resto
        _gravar_config(cfg)
        return trad("Motor das peças: **{motor}**.", motor=resto)
    if sub not in ("ver", "abrir", "pasta"):
        return None
    if canal != "pc":
        return trad("Abrir arquivos de peça só pela janela do PC.")
    u = ultima()
    if u is None:
        return trad("Ainda não há peça. Peça uma com `/peca <o que você precisa>`.")
    try:
        if sub == "ver":
            if not u["png"].is_file():
                return trad("Esta peça não tem prévia (o Blender não foi encontrado). Use `/peca abrir`.")
            _abrir(u["png"])
            return trad("Abri a prévia: `{arquivo}`", arquivo=u["png"])
        if sub == "abrir":
            _abrir(u["3mf"], FATIADOR)
            return trad("Abri `{arquivo}` no Anycubic Slicer Next. Escolha o perfil da Kobra S1, clique em Fatiar e "
                        "envie para a impressora.", arquivo=u["3mf"])
        _abrir(u["pasta"])
        return trad("Abri a pasta: `{pasta}`", pasta=u["pasta"])
    except OSError as exc:
        return trad("Não consegui abrir: {erro}", erro=exc)
