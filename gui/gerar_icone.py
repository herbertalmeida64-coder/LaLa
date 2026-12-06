"""Gera o ícone da janela (PNG em vários tamanhos + .ico), só com a biblioteca padrão.

Uso:  python gerar_icone.py
Cria icone_<n>.png e jarvis.ico ao lado deste arquivo.

Identidade "Bancada": monograma LL em grafite, em degrau, sobre um quadrado verde-água de
cantos pouco arredondados.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

AQUI = Path(__file__).resolve().parent
TAMANHOS = (16, 24, 32, 48, 64, 96, 128, 256)
COR_A = (63, 224, 180)  # canto superior esquerdo  (#3fe0b4)
COR_B = (12, 155, 123)  # canto inferior direito   (#0c9b7b)
TINTA = (7, 24, 26)  # as letras                (#07181a)
RAIO = 0.15  # raio dos cantos, em fração do lado
# Cada L: (x, y) do canto superior esquerdo; altura, largura do pé e espessura (frações do lado).
LETRAS = ((0.19, 0.19), (0.53, 0.33))
ALTURA, PE, ESPESSURA = 0.47, 0.27, 0.118


def escrever_png(caminho: Path | None, largura: int, altura: int, rgba: bytes) -> bytes:
    """Codifica RGBA de 8 bits como PNG. Devolve os bytes; grava se houver caminho."""

    def bloco(tipo: bytes, dados: bytes) -> bytes:
        corpo = tipo + dados
        return struct.pack(">I", len(dados)) + corpo + struct.pack(">I", zlib.crc32(corpo))

    linhas = bytearray()
    passo = largura * 4
    for y in range(altura):
        linhas.append(0)
        linhas += rgba[y * passo : (y + 1) * passo]
    png = (
        b"\x89PNG\r\n\x1a\n"
        + bloco(b"IHDR", struct.pack(">IIBBBBB", largura, altura, 8, 6, 0, 0, 0))
        + bloco(b"IDAT", zlib.compress(bytes(linhas), 9))
        + bloco(b"IEND", b"")
    )
    if caminho is not None:
        caminho.write_bytes(png)
    return png


def _dentro_quadrado(x: float, y: float) -> bool:
    """Quadrado arredondado que ocupa de 3% a 97% do lado; coordenadas em [0, 1]."""
    cx, cy = abs(x - 0.5), abs(y - 0.5)
    meio = 0.47
    if cx > meio or cy > meio:
        return False
    qx, qy = cx - (meio - RAIO), cy - (meio - RAIO)
    if qx > 0 and qy > 0:
        return qx * qx + qy * qy <= RAIO * RAIO
    return True


def _dentro_letra(x: float, y: float) -> bool:
    for lx, ly in LETRAS:
        if lx <= x <= lx + ESPESSURA and ly <= y <= ly + ALTURA:
            return True  # haste
        if lx <= x <= lx + PE and ly + ALTURA - ESPESSURA <= y <= ly + ALTURA:
            return True  # pé
    return False


def desenhar(n: int, amostras: int = 4) -> bytes:
    saida = bytearray(n * n * 4)
    total = amostras * amostras
    for py in range(n):
        for px in range(n):
            r = g = b = a = 0.0
            for sy in range(amostras):
                for sx in range(amostras):
                    x = (px + (sx + 0.5) / amostras) / n
                    y = (py + (sy + 0.5) / amostras) / n
                    if not _dentro_quadrado(x, y):
                        continue
                    if _dentro_letra(x, y):
                        cr, cg, cb = TINTA
                    else:
                        t = min(1.0, max(0.0, (x + y) / 2))
                        cr = COR_A[0] + (COR_B[0] - COR_A[0]) * t
                        cg = COR_A[1] + (COR_B[1] - COR_A[1]) * t
                        cb = COR_A[2] + (COR_B[2] - COR_A[2]) * t
                    r += cr
                    g += cg
                    b += cb
                    a += 1
            i = (py * n + px) * 4
            if a:
                saida[i] = int(r / a + 0.5)
                saida[i + 1] = int(g / a + 0.5)
                saida[i + 2] = int(b / a + 0.5)
                saida[i + 3] = int(255 * a / total + 0.5)
    return bytes(saida)


def main() -> None:
    pngs: dict[int, bytes] = {}
    for n in TAMANHOS:
        pngs[n] = escrever_png(AQUI / f"icone_{n}.png", n, n, desenhar(n))

    # .ico com entradas PNG (suportado pelo Explorador do Windows).
    entradas = [n for n in TAMANHOS if n in (16, 24, 32, 48, 64, 256)]
    cabecalho = struct.pack("<HHH", 0, 1, len(entradas))
    deslocamento = 6 + 16 * len(entradas)
    diretorio = b""
    corpo = b""
    for n in entradas:
        dados = pngs[n]
        diretorio += struct.pack(
            "<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(dados), deslocamento
        )
        deslocamento += len(dados)
        corpo += dados
    (AQUI / "jarvis.ico").write_bytes(cabecalho + diretorio + corpo)
    print("ok:", ", ".join(f"icone_{n}.png" for n in TAMANHOS), "+ jarvis.ico")


if __name__ == "__main__":
    main()
