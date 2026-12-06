"""Ícones da interface do LaLa, desenhados só com a biblioteca padrão.

O tkinter não desenha imagem vetorial e as linhas do Canvas saem serrilhadas. Aqui cada ícone é
uma lista de formas (distância até a borda), amostrada várias vezes por pixel e devolvida como PNG
com transparência, na cor pedida. A janela guarda o resultado em memória.
"""

from __future__ import annotations

import math
import struct
import zlib

TRACO = 1.5      # espessura do traço, numa grade de 24 unidades
AMOSTRAS = 4     # amostras por eixo em cada pixel

NOMES = ("nova", "historico", "config", "ferramentas", "microfone", "enviar", "copiar", "ouvir",
         "perfil", "web", "pc", "raciocinio", "lua", "sol", "refazer", "busca", "fechar", "seta",
         "parar", "certo")


def _png(largura: int, altura: int, rgba: bytes) -> bytes:
    def bloco(tipo: bytes, dados: bytes) -> bytes:
        corpo = tipo + dados
        return struct.pack(">I", len(dados)) + corpo + struct.pack(">I", zlib.crc32(corpo))

    linhas = bytearray()
    passo = largura * 4
    for y in range(altura):
        linhas.append(0)
        linhas += rgba[y * passo:(y + 1) * passo]
    return (b"\x89PNG\r\n\x1a\n"
            + bloco(b"IHDR", struct.pack(">IIBBBBB", largura, altura, 8, 6, 0, 0, 0))
            + bloco(b"IDAT", zlib.compress(bytes(linhas), 6)) + bloco(b"IEND", b""))


# ---- formas: devolvem d(x, y) <= 0 quando o ponto está dentro ----------------
def _disco(cx, cy, r):
    return lambda x, y: math.hypot(x - cx, y - cy) - r


def _caixa(x1, y1, x2, y2, r=0.0):
    cx, cy, hx, hy = (x1 + x2) / 2, (y1 + y2) / 2, (x2 - x1) / 2, (y2 - y1) / 2
    r = min(r, hx, hy)

    def d(x, y):
        qx, qy = abs(x - cx) - (hx - r), abs(y - cy) - (hy - r)
        return math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - r
    return d


def _contorno(forma, w=TRACO):
    return lambda x, y: abs(forma(x, y)) - w / 2


def _traco(x1, y1, x2, y2, w=TRACO):
    dx, dy = x2 - x1, y2 - y1
    comp = math.hypot(dx, dy) or 1e-9
    ux, uy = dx / comp, dy / comp

    def d(x, y):
        px, py = x - x1, y - y1
        u, v = px * ux + py * uy, -px * uy + py * ux
        return max(abs(u - comp / 2) - (comp / 2 + w / 2), abs(v) - w / 2)
    return d


def _arco(cx, cy, r, a0=0.0, a1=360.0, w=TRACO):
    """Ângulos em graus; 0 = direita, crescendo para baixo (eixos da tela)."""
    inteiro = a1 - a0 >= 359.999

    def d(x, y):
        if not inteiro and (math.degrees(math.atan2(y - cy, x - cx)) - a0) % 360.0 > a1 - a0:
            return 1.0
        return abs(math.hypot(x - cx, y - cy) - r) - w / 2
    return d


def _poligono(pontos):
    n = len(pontos)

    def d(x, y):
        dentro = False
        j = n - 1
        for i in range(n):
            xi, yi = pontos[i]
            xj, yj = pontos[j]
            if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                dentro = not dentro
            j = i
        return -1.0 if dentro else 1.0
    return d


def _formas(nome: str):
    """Lista de ("+" soma | "-" recorta, forma) do ícone."""
    T = lambda *a: ("+", _traco(*a))                                   # noqa: E731
    A = lambda *a: ("+", _arco(*a))                                    # noqa: E731
    C = lambda x1, y1, x2, y2, r=0.6: ("+", _contorno(_caixa(x1, y1, x2, y2, r)))  # noqa: E731

    if nome == "nova":
        return [T(12, 5, 12, 19), T(5, 12, 19, 12)]
    if nome == "historico":
        return [A(12, 12, 8.5), T(12, 7.6, 12, 12), T(12, 12, 15.4, 14)]
    if nome == "config":
        ops = [T(4, 7, 20, 7), T(4, 12, 20, 12), T(4, 17, 20, 17)]
        for x, y in ((9, 7), (15.5, 12), (8, 17)):
            ops.append(("-", _caixa(x - 3.3, y - 3.3, x + 3.3, y + 3.3)))
            ops.append(("+", _caixa(x - 2.2, y - 2.2, x + 2.2, y + 2.2)))
        return ops
    if nome == "ferramentas":
        return [C(4.5, 4.5, 10.5, 10.5), ("+", _caixa(13.5, 4.5, 19.5, 10.5, 0.5)),
                C(4.5, 13.5, 10.5, 19.5), C(13.5, 13.5, 19.5, 19.5)]
    if nome == "microfone":
        return [C(9, 3, 15, 14, 3), A(12, 11.5, 6.5, 0, 180), T(12, 18, 12, 21), T(8.5, 21, 15.5, 21)]
    if nome == "enviar":
        return [T(12, 19, 12, 5.5), T(12, 5, 6, 11), T(12, 5, 18, 11)]
    if nome == "parar":
        return [("+", _caixa(7, 7, 17, 17, 0.5))]
    if nome == "copiar":
        return [C(4, 4, 14.5, 14.5), ("-", _caixa(7.4, 7.4, 22, 22, 1)), C(9, 9, 20, 20)]
    if nome == "ouvir":
        return [("+", _poligono([(3.5, 9.5), (7.5, 9.5), (12, 5.5), (12, 18.5), (7.5, 14.5), (3.5, 14.5)])),
                A(12, 12, 4.4, -42, 42), A(12, 12, 8.2, -42, 42)]
    if nome == "perfil":
        return [A(12, 8.3, 3.8), A(12, 21.5, 7.6, 196, 344)]
    if nome == "web":
        return [A(12, 12, 8.5), T(3.5, 12, 20.5, 12), A(5.5, 12, 10.6, -52, 52), A(18.5, 12, 10.6, 128, 232)]
    if nome == "pc":
        return [C(3, 4.5, 21, 16.5, 1), T(12, 16.5, 12, 20), T(8, 20, 16, 20)]
    if nome == "raciocinio":
        return [A(12, 10, 6, 125, 415), T(9.6, 17.6, 14.4, 17.6), T(10.6, 20.8, 13.4, 20.8)]
    if nome == "lua":
        return [("+", _disco(12, 12, 8.6)), ("-", _disco(15.8, 8.4, 7.4))]
    if nome == "sol":
        raios = []
        for k in range(8):
            a = math.radians(45 * k)
            raios.append(T(12 + 7.2 * math.cos(a), 12 + 7.2 * math.sin(a),
                           12 + 9.6 * math.cos(a), 12 + 9.6 * math.sin(a)))
        return [A(12, 12, 4.2)] + raios
    if nome == "refazer":
        return [A(12, 12, 7.5, 30, 320), T(18.2, 3.8, 18.4, 8.4), T(18.4, 8.4, 13.8, 8.6)]
    if nome == "busca":
        return [A(10.5, 10.5, 6), T(15.2, 15.2, 20, 20)]
    if nome == "fechar":
        return [T(6, 6, 18, 18), T(18, 6, 6, 18)]
    if nome == "seta":
        return [T(7, 10, 12, 15), T(12, 15, 17, 10)]
    if nome == "certo":
        return [T(5, 12.5, 10, 17.5), T(10, 17.5, 19, 7)]
    raise KeyError(nome)


_mascaras: dict[tuple[str, int], bytes] = {}


def mascara(nome: str, px: int) -> bytes:
    """Cobertura (0..255) de cada pixel do ícone num quadrado de `px` pixels."""
    chave = (nome, px)
    if chave not in _mascaras:
        ops = _formas(nome)
        total = AMOSTRAS * AMOSTRAS
        passo = 24.0 / (px * AMOSTRAS)
        saida = bytearray(px * px)
        for py in range(px):
            for pxx in range(px):
                c = 0
                for sy in range(AMOSTRAS):
                    y = (py * AMOSTRAS + sy + 0.5) * passo
                    for sx in range(AMOSTRAS):
                        x = (pxx * AMOSTRAS + sx + 0.5) * passo
                        dentro = False
                        for op, forma in ops:
                            if forma(x, y) <= 0:
                                dentro = op == "+"
                        c += dentro
                saida[py * px + pxx] = 255 * c // total
        _mascaras[chave] = bytes(saida)
    return _mascaras[chave]


def png(nome: str, px: int, cor: str) -> bytes:
    """PNG do ícone `nome`, com `px` pixels de lado, na cor "#rrggbb"."""
    cor = cor.lstrip("#")
    rgb = bytes(int(cor[i:i + 2], 16) for i in (0, 2, 4))
    rgba = bytearray()
    for a in mascara(nome, px):
        rgba += rgb
        rgba.append(a)
    return _png(px, px, bytes(rgba))
