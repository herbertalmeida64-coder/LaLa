"""Conduz a janela real e grava capturas PNG (PrintWindow), sem dependências."""
import ctypes
import importlib.machinery
import importlib.util
import sys
import time
from ctypes import wintypes
from pathlib import Path

gui_dir = Path(sys.argv[1])
destino = Path(sys.argv[2])
destino.mkdir(parents=True, exist_ok=True)


def carregar(nome, caminho):
    loader = importlib.machinery.SourceFileLoader(nome, str(caminho))
    spec = importlib.util.spec_from_loader(nome, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


icone = carregar("gerar_icone", gui_dir / "gerar_icone.py")
gui = carregar("jarvis_gui", gui_dir / "jarvis_gui.pyw")

user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
user32.GetParent.restype = wintypes.HWND
user32.GetWindowDC.restype = wintypes.HDC
user32.GetWindowDC.argtypes = [wintypes.HWND]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, ctypes.c_uint]
gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, ctypes.c_uint, ctypes.c_uint,
                            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wintypes.HDC]
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32), ("biHeight", ctypes.c_int32),
                ("biPlanes", ctypes.c_uint16), ("biBitCount", ctypes.c_uint16),
                ("biCompression", ctypes.c_uint32), ("biSizeImage", ctypes.c_uint32),
                ("biXPelsPerMeter", ctypes.c_int32), ("biYPelsPerMeter", ctypes.c_int32),
                ("biClrUsed", ctypes.c_uint32), ("biClrImportant", ctypes.c_uint32)]


def capturar(raiz, nome):
    raiz.update()
    hwnd = user32.GetParent(raiz.winfo_id())
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    hdc = user32.GetWindowDC(hwnd)
    mem = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    gdi32.SelectObject(mem, bmp)
    ok = user32.PrintWindow(hwnd, mem, 2)
    bi = BITMAPINFOHEADER()
    bi.biSize = ctypes.sizeof(bi)
    bi.biWidth, bi.biHeight, bi.biPlanes, bi.biBitCount = w, -h, 1, 32
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(mem, bmp, 0, h, buf, ctypes.byref(bi), 0)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mem)
    user32.ReleaseDC(hwnd, hdc)
    dados = bytearray(buf.raw)
    dados[0::4], dados[2::4] = dados[2::4], dados[0::4]  # BGRA -> RGBA
    dados[3::4] = b"\xff" * (w * h)
    # Recortar as margens invisíveis da janela (limites reais segundo o DWM).
    f = wintypes.RECT()
    ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(f), ctypes.sizeof(f))
    x1, y1 = max(0, f.left - r.left), max(0, f.top - r.top)
    x2, y2 = min(w, f.right - r.left), min(h, f.bottom - r.top)
    if x2 > x1 and y2 > y1:
        recorte = bytearray()
        for y in range(y1, y2):
            recorte += dados[(y * w + x1) * 4 : (y * w + x2) * 4]
        dados, w, h = recorte, x2 - x1, y2 - y1
    icone.escrever_png(destino / nome, w, h, bytes(dados))
    print(f"captura {nome}: {w}x{h} ok={ok}")


j = gui.Janela()
j.raiz.attributes("-topmost", True)
PERGUNTAS = [
    "Dá-me 3 dicas para dormir melhor. Usa um título, uma lista numerada com a ideia principal a negrito, e uma frase final.",
    "Mostra um exemplo curto em Python que soma os números de 1 a 10.",
]
est = {"fase": 0, "t0": time.time(), "espera": 0}


def passo():
    if time.time() - est["t0"] > 240:
        print("TIMEOUT fase", est["fase"])
        j._sair()
        return
    f = est["fase"]
    if f == 0 and j.pronto:
        capturar(j.raiz, "1-inicio.png")
        j.entrada.insert("1.0", PERGUNTAS[0]); j._enviar(); est["fase"] = 1
    elif f == 1 and not j.ocupado:
        j.entrada.insert("1.0", PERGUNTAS[1]); j._enviar(); est["fase"] = 2
    elif f == 2 and not j.ocupado:
        est["fase"] = 3; est["espera"] = time.time()
    elif f == 3 and time.time() - est["espera"] > 0.6:
        j.cv.yview_moveto(0.0)
        j.raiz.update()
        capturar(j.raiz, "2-conversa.png")
        j.cv.yview_moveto(1.0)
        j.raiz.update()
        capturar(j.raiz, "3-conversa-fim.png")
        j._mudar_tema(False); est["fase"] = 4; est["espera"] = time.time()
    elif f == 4 and time.time() - est["espera"] > 0.8:
        j.cv.yview_moveto(0.0)
        j.raiz.update()
        capturar(j.raiz, "4-tema-claro.png")
        for papel, t in j.conversa:
            print(f"[{papel}] {t[:400]!r}")
        j._sair()
        return
    j.raiz.after(200, passo)


j.raiz.after(600, passo)
j.correr()
print("SAIU LIMPO")
