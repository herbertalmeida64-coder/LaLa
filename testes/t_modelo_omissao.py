"""lala-1-2-6: sem config.toml (ou com o default_model vazio) o modelo por omissão segue a regra da placa do Instalar.ps1?

Uso: python t_modelo_omissao.py <raiz do LaLa>
Testa o gui/modelo_omissao.py sozinho: a regra (4b com 4 GB de vídeo ou mais, senão 2b), a escolha entre os modelos
instalados e a leitura da memória de vídeo. Não toca no Ollama nem descarrega nada.
"""
import os
import re
import sys
from pathlib import Path

raiz = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(raiz / "gui"))
import modelo_omissao as mo  # noqa: E402

ok = []


def confere(nome, cond, extra=""):
    ok.append(bool(cond))
    print(("OK   " if cond else "FALHA"), nome, ("  [" + str(extra)[:300] + "]") if not cond else "", flush=True)


def placa(gb):
    """Uma memória de vídeo falsa que conta as leituras (a placa só se lê quando é preciso)."""
    def ler():
        ler.vezes += 1
        return gb
    ler.vezes = 0
    return ler


NOVE = "qwen3.5:9b-q4_K_M"
EMB = "qwen3-embedding:0.6b"
TODOS = [NOVE, mo.MODELO_4B, mo.MODELO_2B, EMB]

# --- 1. a regra é a do Instalar.ps1 -------------------------------------------
instalar = (raiz / "empacotar" / "Instalar.ps1").read_text(encoding="utf-8-sig")
confere("a regra do Instalar.ps1 é a mesma (4 GB)",
        "function SugestaoDeModelo($gb) { if ($gb -ge 4) { return '4b' } return '2b' }" in instalar and mo.LIMIAR_GB == 4)
confere("os nomes do 4b e do 2b são os do Instalar.ps1",
        f"'4b' = @{{ nome = '{mo.MODELO_4B}'" in instalar and f"'2b' = @{{ nome = '{mo.MODELO_2B}'" in instalar)
for gb, esperado in ((8.0, mo.MODELO_4B), (4.0, mo.MODELO_4B), (3.9, mo.MODELO_2B), (0.0, mo.MODELO_2B)):
    confere(f"sugestão com {gb} GB -> {esperado}", mo.sugestao(gb) == esperado, mo.sugestao(gb))

# --- 2. a escolha ------------------------------------------------------------
e = mo.escolher("", TODOS, placa(8.0))
confere("sem config (default_model vazio), 8 GB: o 4b, sem aviso; o 9b nunca", e == (mo.MODELO_4B, None, mo.MODELO_4B), e)
e = mo.escolher(None, TODOS, placa(2.0))
confere("default_model ausente (None), 2 GB: o 2b, sem aviso", e == (mo.MODELO_2B, None, mo.MODELO_2B), e)
e = mo.escolher("", [NOVE, mo.MODELO_2B, EMB], placa(8.0))
confere("8 GB mas o 4b em falta: o 2b, com aviso «outro»", e == (mo.MODELO_2B, "outro", mo.MODELO_4B), e)
e = mo.escolher("", [NOVE, mo.MODELO_4B, EMB], placa(2.0))
confere("2 GB mas o 2b em falta: o 4b, com aviso «outro»", e == (mo.MODELO_4B, "outro", mo.MODELO_2B), e)
e = mo.escolher("", [NOVE, EMB], placa(8.0))
confere("nem o 4b nem o 2b: o primeiro instalado, com aviso «primeiro»", e == (NOVE, "primeiro", mo.MODELO_4B), e)
ler = placa(8.0)
e = mo.escolher(NOVE, TODOS, ler)
confere("default_model escolhido e instalado (o 9b) ganha, sem aviso", e == (NOVE, None, ""), e)
confere("... e não lê a placa", ler.vezes == 0, ler.vezes)
e = mo.escolher("llama3:70b", TODOS, placa(8.0))
confere("default_model que não está instalado: a regra (o 4b), com aviso «regra»", e == (mo.MODELO_4B, "regra", mo.MODELO_4B), e)
e = mo.escolher("", [], placa(8.0))
confere("nenhum modelo instalado: vazio e sem aviso (a ponte já diz que o Ollama falhou)", e == ("", None, ""), e)
e = mo.escolher("qwen3:4b", [], placa(8.0))
confere("nenhum modelo instalado, com default_model: fica o configurado, nada se descarrega", e.modelo == "qwen3:4b", e)

# --- 3. a leitura da placa ---------------------------------------------------
gb = mo.memoria_de_video_gb()
confere("memória de vídeo: um número >= 0 com uma casa decimal", isinstance(gb, float) and gb >= 0 and round(gb, 1) == gb, gb)
real = mo._maior_no_cim
mo._maior_no_cim = lambda: (_ for _ in ()).throw(OSError("sem powershell"))
registo = mo._maior_no_registro
mo._maior_no_registro = lambda: 0.0
try:
    confere("sem registo nem CIM: 0 (e a regra dá o 2b), sem exceção", mo.memoria_de_video_gb() == 0.0)
finally:
    mo._maior_no_cim, mo._maior_no_registro = real, registo
mo._maior_no_registro = lambda: 6 * 1024 ** 3
try:
    confere("registo com 6 GB -> 6.0", mo.memoria_de_video_gb() == 6.0, mo.memoria_de_video_gb())
finally:
    mo._maior_no_registro = registo

# --- 4. a janela e a ponte usam este módulo ----------------------------------
gui = (raiz / "gui" / "jarvis_gui.pyw").read_text(encoding="utf-8")
confere("a janela (Motor.iniciar) escolhe pelo modelo_omissao e já não cai no modelos[0]",
        "modelo_omissao.escolher(configurado, modelos, modelo_omissao.memoria_de_video_gb)" in gui
        and "default_model or (modelos[0]" not in gui)
ponte = (raiz / "ponte" / "jarvis_ponte.py").read_text(encoding="utf-8")
confere("a ponte já não troca a omissão pelo modelos[0] e mostra a nota",
        "Estado.omissao = Estado.modelos[0]" not in ponte and "nota_omissao" in ponte)
caminho_ps = mo._powershell()
confere("reserva CIM: o powershell.exe pelo caminho completo do System32 (reparo LOW da lala-1-2-6)",
        os.path.isabs(caminho_ps) and caminho_ps.lower().endswith(r"\system32\windowspowershell\v1.0\powershell.exe"),
        caminho_ps)
fonte_mo = (raiz / "gui" / "modelo_omissao.py").read_text(encoding="utf-8")
confere("reserva CIM: o subprocess usa _powershell(), nunca \"powershell\" pelo nome",
        "[_powershell()," in fonte_mo and '["powershell"' not in fonte_mo)
confere("o módulo não descarrega nada (sem pull nem rede)",
        not re.search(r"\bpull\b|urllib|requests|http", (raiz / "gui" / "modelo_omissao.py").read_text(encoding="utf-8")))

print(f"\n{sum(ok)}/{len(ok)} certas")
sys.exit(0 if all(ok) else 1)
