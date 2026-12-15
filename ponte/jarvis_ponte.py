"""Ponte HTTP local para o LaLa (para a app Android, através da Tailscale).

- Escuta SÓ em 127.0.0.1. Quem a expõe ao telemóvel é o `tailscale serve`,
  dentro da tua tailnet, com HTTPS. Este programa nunca abre uma porta na rede.
- Todos os pedidos exigem `Authorization: Bearer <código de acesso>`.
- Só biblioteca padrão do Python + o mesmo núcleo que a janela do LaLa usa
  (perfil, memória, proteções do OpenJarvis, motor Ollama pedido explicitamente).
- Idioma: o mesmo que o usuário escolheu na janela ("idioma" em gui.json, no perfil), relido no
  arranque e a cada pedido. Os nomes dos campos JSON não mudam com o idioma (a app depende deles).

Arranque: "LaLa remoto.cmd" na pasta acima. Fechar a janela desliga o acesso.
"""

from __future__ import annotations

import hmac
import importlib.machinery
import importlib.util
import json
import queue
import secrets
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote

ENDERECO = "127.0.0.1"  # não alterar: a exposição é feita pelo `tailscale serve`
PORTA = 8765
MAX_CORPO = 2 * 1024 * 1024
MAX_MENSAGENS = 200
ALFABETO = "abcdefghjkmnpqrstuvwxyz23456789"  # sem caracteres ambíguos (i, l, o, 0, 1)

RAIZ = Path(__file__).resolve().parent.parent
PASTA_GUI = RAIZ / "gui"
# Os módulos do LaLa (idioma, voz, lembretes...) ficam ao lado da janela; o núcleo e esta ponte
# precisam usar o mesmo módulo "idioma" para o idioma escolhido valer nos dois.
if str(PASTA_GUI) not in sys.path:
    sys.path.insert(0, str(PASTA_GUI))

import idioma  # noqa: E402
from idioma import trad  # noqa: E402


def _carregar_nucleo():
    """Carrega gui/jarvis_gui.pyw como módulo (define o modo local e o Motor)."""
    caminho = RAIZ / "gui" / "jarvis_gui.pyw"
    loader = importlib.machinery.SourceFileLoader("jarvis_gui", str(caminho))
    spec = importlib.util.spec_from_loader("jarvis_gui", loader)
    modulo = importlib.util.module_from_spec(spec)
    loader.exec_module(modulo)
    return modulo


nucleo = _carregar_nucleo()
FICHEIRO_TOKEN = nucleo.PASTA_PERFIL / "ponte_token.txt"
FICHEIRO_PREFS = nucleo.PASTA_PERFIL / "gui.json"


def usar_idioma_escolhido() -> str:
    """Passa a usar o idioma escolhido na janela ("idioma" em gui.json); sem escolha, português."""
    try:
        dados = json.loads(FICHEIRO_PREFS.read_text(encoding="utf-8"))
        codigo = dados.get("idioma") if isinstance(dados, dict) else None
    except (OSError, ValueError):
        codigo = None
    return idioma.definir(codigo)


def normalizar(codigo: str) -> str:
    return "".join(c for c in codigo.lower() if c.isalnum())


def obter_token() -> str:
    """Lê o código de acesso, ou cria um novo (20 caracteres, ~98 bits)."""
    try:
        atual = FICHEIRO_TOKEN.read_text(encoding="utf-8").strip()
        if len(normalizar(atual)) >= 20:
            return atual
    except OSError:
        pass
    bruto = "".join(secrets.choice(ALFABETO) for _ in range(20))
    novo = "-".join(bruto[i : i + 5] for i in range(0, 20, 5))
    FICHEIRO_TOKEN.parent.mkdir(parents=True, exist_ok=True)
    FICHEIRO_TOKEN.write_text(novo + "\n", encoding="utf-8")
    return novo


class Estado:
    token = ""
    modelos: list[str] = []
    omissao = ""
    versao = ""
    fila: "queue.Queue[tuple]" = queue.Queue()
    motor = None
    trinco = threading.Lock()  # uma resposta de cada vez


def escolher_modelo(dados: dict, instalados: list[str], omissao: str) -> str:
    """O modelo do pedido, se for texto e estiver instalado; senão a omissão (o default_model do config.toml).

    O IDE com o modelo vazio nas definições não manda «modelo»: fica o do instalador (qwen3:4b no perfil
    DartRAD, lala-1-1-7). Um modelo que não está instalado nunca se descarrega: cai na omissão."""
    modelo = dados.get("modelo")
    return modelo if isinstance(modelo, str) and modelo in instalados else omissao


def registar(texto: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {texto}", flush=True)


class Pedido(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "JarvisPonte"
    sys_version = ""

    def log_message(self, *_args) -> None:  # silencia o registo por omissão
        pass

    # ---- utilitários -----------------------------------------------------
    def _quem(self) -> str:
        return self.headers.get("Tailscale-User-Login") or "local"

    def _json(self, codigo: int, corpo: dict) -> None:
        dados = json.dumps(corpo, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(dados)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(dados)

    def _autorizado(self) -> bool:
        cabecalho = self.headers.get("Authorization", "")
        dado = cabecalho[7:] if cabecalho[:7].lower() == "bearer " else ""
        ok = hmac.compare_digest(normalizar(dado).encode(), normalizar(Estado.token).encode())
        if not ok:
            time.sleep(0.6)  # trava tentativas em série
            registar(f"401 {self.command} {self.path.split('?')[0]} ({self._quem()})")
            self._json(401, {"erro": trad("Código de acesso em falta ou errado.")})
        return ok

    def _corpo(self) -> dict | None:
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            n = -1
        if n < 0 or n > MAX_CORPO:
            self._json(400, {"erro": trad("Pedido demasiado grande ou sem tamanho.")})
            return None
        try:
            dados = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        except (ValueError, UnicodeDecodeError):
            self._json(400, {"erro": trad("JSON inválido.")})
            return None
        if not isinstance(dados, dict):
            self._json(400, {"erro": trad("JSON inválido.")})
            return None
        return dados

    def _vencidos(self) -> str:
        """Lembretes que venceram e ainda não foram mostrados no celular (vão no fim da resposta)."""
        itens = nucleo.avisos_vencidos("celular")
        if not itens:
            return ""
        return "\n\n" + trad("**Lembretes vencidos**") + "\n" + "\n".join(
            f"- #{i['id']} {i['texto']}" for i in itens) + "\n\n" + trad("Para concluir: `/feito <número>`.")

    def _linha(self, objeto: dict) -> None:
        dados = (json.dumps(objeto, ensure_ascii=False) + "\n").encode("utf-8")
        self.wfile.write(f"{len(dados):x}\r\n".encode() + dados + b"\r\n")
        self.wfile.flush()

    # ---- rotas -----------------------------------------------------------
    def do_GET(self) -> None:  # noqa: N802
        usar_idioma_escolhido()  # barato: um gui.json pequeno; a troca na janela vale no pedido seguinte
        if not self._autorizado():
            return
        if self.path.split("?")[0] == "/api/estado":
            self._json(200, {
                "ok": True, "nome": "Jarvis", "versao": Estado.versao, "modelo": Estado.omissao,
                "modelos": Estado.modelos, "ocupado": Estado.trinco.locked(),
                "web": nucleo.instalacao.ativa("pesquisa_web"), "perfil": nucleo.instalacao.nome(),
            })
        elif self.path.split("?")[0] == "/api/lembretes":
            # Só leitura: o celular agenda as notificações dele a partir desta lista.
            self._json(200, {"ok": True, "itens": nucleo.lembretes_com_data()})
        else:
            self._json(404, {"erro": trad("Não existe.")})

    def do_POST(self) -> None:  # noqa: N802
        usar_idioma_escolhido()
        if not self._autorizado():
            return
        rota = self.path.split("?")[0]
        if rota == "/api/conversa":
            self._conversa()
        elif rota == "/api/lembrar":
            self._lembrar()
        else:
            self._json(404, {"erro": trad("Não existe.")})

    def _lembrar(self) -> None:
        dados = self._corpo()
        if dados is None:
            return
        facto = str(dados.get("facto", "")).strip()
        if not facto or len(facto) > 500:
            self._json(400, {"erro": trad("Escreve um facto com 1 a 500 caracteres.")})
            return
        try:
            nucleo.lembrar(" ".join(facto.split()))
        except OSError as exc:
            self._json(500, {"erro": trad("Não consegui gravar: {erro}", erro=exc)})
            return
        registar(trad("200 lembrar ({quem})", quem=self._quem()))
        self._json(200, {"ok": True})

    def _conversa(self) -> None:
        dados = self._corpo()
        if dados is None:
            return
        historico: list[tuple[str, str]] = []
        mensagens = dados.get("mensagens")
        if not isinstance(mensagens, list) or len(mensagens) > MAX_MENSAGENS:
            self._json(400, {"erro": trad("Campo 'mensagens' em falta ou demasiado longo.")})
            return
        for m in mensagens:
            if not isinstance(m, dict):
                continue
            papel, texto = m.get("papel"), str(m.get("texto", "")).strip()
            if papel in ("user", "assistant") and texto:
                historico.append((papel, texto))
        if not historico or historico[-1][0] != "user":
            self._json(400, {"erro": trad("A última mensagem tem de ser do utilizador.")})
            return
        # Comandos em inglês (/voice on, /done 3...) viram o nome em português, como na janela.
        # Texto livre e comandos em português ficam iguais.
        historico[-1] = ("user", idioma.normalizar_comando(historico[-1][1]))
        modelo = escolher_modelo(dados, Estado.modelos, Estado.omissao)
        # pesquisa na web: só quando a app pede, pedido a pedido, e só se o perfil a tiver
        web = dados.get("web") is True and nucleo.instalacao.ativa("pesquisa_web")

        # Lembretes e tarefas: resolvidos por regras, sem chamar o modelo.
        pronta = nucleo.comando_local(historico[-1][1], "celular")
        if pronta is not None:
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
            self.send_header("Transfer-Encoding", "chunked")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self._linha({"t": "fim", "v": pronta + self._vencidos()})
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()
            registar(trad("200 lembretes ({quem})", quem=self._quem()))
            return
        if not Estado.trinco.acquire(blocking=False):
            self._json(429, {"erro": trad("O LaLa está a responder a outro pedido. Tenta daqui a pouco.")})
            return

        futuro = None
        inicio = time.time()
        try:
            while True:  # limpa restos de um pedido anterior
                try:
                    Estado.fila.get_nowait()
                except queue.Empty:
                    break
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
            self.send_header("Transfer-Encoding", "chunked")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()

            futuro = Estado.motor.submeter(
                Estado.motor.perguntar(historico, modelo, nucleo.montar_instrucao(
                    modelo, nucleo.pedido_recente(historico)), "rapido", web))
            bruto, enviado, ultimo = "", None, 0.0
            self._linha({"t": "pensar"})
            while True:
                try:
                    tipo, *resto = Estado.fila.get(timeout=1.0)
                except queue.Empty:
                    tipo, resto = "", []
                if tipo == "pedaco":
                    bruto += resto[0]
                elif tipo == "etapa" and resto[0]:
                    self._linha({"t": "etapa", "v": str(resto[0])})
                limpo = nucleo.separar_raciocinio(bruto)[1].strip()
                if tipo == "fim":
                    self._linha({"t": "fim", "v": limpo + self._vencidos()})
                    break
                if tipo == "erro":
                    self._linha({"t": "erro", "v": str(resto[0])})
                    break
                agora = time.time()
                if limpo and limpo != enviado and agora - ultimo >= 0.08:
                    self._linha({"t": "texto", "v": limpo})
                    enviado, ultimo = limpo, agora
                elif not limpo and agora - ultimo >= 1.0:
                    self._linha({"t": "pensar"})  # também mantém a ligação viva
                    ultimo = agora
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()
            registar(trad("200 conversa {modelo}{web} {segundos}s ({quem})", modelo=modelo,
                          web=" +web" if web else "", segundos=f"{time.time() - inicio:.1f}", quem=self._quem()))
        except (BrokenPipeError, ConnectionError, OSError):
            registar(trad("--- conversa interrompida pelo cliente ({quem})", quem=self._quem()))
            self.close_connection = True
        finally:
            if futuro is not None and not futuro.done():
                futuro.cancel()
                limite = time.time() + 15
                while time.time() < limite:  # espera o motor confirmar a paragem
                    try:
                        if Estado.fila.get(timeout=0.5)[0] in ("fim", "erro"):
                            break
                    except queue.Empty:
                        pass
            Estado.trinco.release()


def _nome_tailscale() -> str:
    try:
        saida = subprocess.run(["tailscale", "status", "--json"], capture_output=True, text=True,
                               timeout=8, encoding="utf-8", errors="replace").stdout
        return str(json.loads(saida)["Self"]["DNSName"]).rstrip(".")
    except Exception:  # noqa: BLE001
        return ""


def main() -> int:
    usar_idioma_escolhido()
    print(trad("LaLa remoto — ponte local para a app Android") + "\n")
    Estado.token = obter_token()
    Estado.motor = nucleo.Motor(Estado.fila)
    Estado.motor.submeter(Estado.motor.iniciar()).result(timeout=90)
    msg = Estado.fila.get(timeout=5)
    while msg[0] == "aviso":
        print(trad("AVISO:"), msg[1])
        msg = Estado.fila.get(timeout=5)
    if msg[0] != "pronto":
        print(trad("Não consegui ligar ao Ollama local:"), msg[1] if len(msg) > 1 else "")
        print(trad("Confirma que o Ollama está a correr e volta a abrir."))
        return 1
    _, Estado.modelos, Estado.omissao, Estado.versao = msg
    # lala-1-2-6: a omissão já vem do Motor pela regra da placa (gui/modelo_omissao.py); aqui só se mostra a nota.
    if getattr(Estado.motor, "nota_omissao", ""):
        print(trad("AVISO:"), Estado.motor.nota_omissao)

    try:
        servidor = ThreadingHTTPServer((ENDERECO, PORTA), Pedido)
    except OSError as exc:
        print(trad("Não consegui abrir {endereco}:{porta} ({erro}). Já estará aberto noutra janela?",
                   endereco=ENDERECO, porta=PORTA, erro=exc))
        return 1
    servidor.daemon_threads = True

    nome = _nome_tailscale()
    url = f"https://{nome}" if nome else trad("(nome Tailscale não encontrado)")
    # Rótulos alinhados em 17 colunas, nos dois idiomas.
    print(trad("  A escutar em     http://{endereco}:{porta}  (só neste PC)", endereco=ENDERECO, porta=PORTA))
    print(trad("  Modelo           {modelo}", modelo=Estado.omissao))
    print(trad("  Endereço na app  {url}", url=url))
    print(trad("  Código de acesso {token}", token=Estado.token))
    if nome:
        # O endereço jarvis:// é lido pela app: igual nos dois idiomas.
        ligacao = f"jarvis://ligar?url={quote(url, safe='')}&token={Estado.token}"
        print("\n" + trad("  Ligação rápida   {ligacao}", ligacao=ligacao))
    print("\n" + trad("  O telemóvel só chega aqui se o `tailscale serve` estiver ativo (ver INSTALACAO.md)."))
    print(trad("  Fecha esta janela (ou Ctrl+C) para desligar o acesso remoto.") + "\n")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        servidor.server_close()
        try:
            Estado.motor.submeter(Estado.motor.fechar()).result(timeout=3)
        except Exception:  # noqa: BLE001
            pass
    print(trad("Acesso remoto desligado."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
