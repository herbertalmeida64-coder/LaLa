"""O único sítio do LaLa que usa partes internas do OpenJarvis (escrito para a v1.0.4).

O SDK público (Jarvis.ask_stream) só recebe um texto. A conversa do LaLa precisa de uma lista de
mensagens e das opções do Ollama (think, num_ctx, num_gpu), por isso usa Jarvis._ensure_engine() e
Jarvis._engine.stream(). Se uma versão nova do OpenJarvis mudar estes internos, muda-se só este
arquivo; o testes/t_motor_openjarvis.py e o conferir_contrato() mostram o que quebrou.
"""
from __future__ import annotations

import inspect
from typing import Any, AsyncIterator, Sequence

PARAMETROS_STREAM = ("model", "temperature", "max_tokens")


def abrir(engine_key: str = "ollama") -> Any:
    """Cria o Jarvis com o motor pedido e liga-o já (falha cedo se o motor não responder)."""
    from openjarvis import Jarvis

    jarvis = Jarvis(engine_key=engine_key)
    jarvis._ensure_engine()
    return jarvis


def motor_pronto(jarvis: Any) -> bool:
    return getattr(jarvis, "_engine", None) is not None


def mensagens(sistema: str, historico: Sequence[tuple[str, str]]) -> list:
    """O prompt de sistema seguido da conversa, como mensagens do OpenJarvis."""
    from openjarvis.core.types import Message, Role

    papeis = {"user": Role.USER, "assistant": Role.ASSISTANT}
    return [Message(role=Role.SYSTEM, content=sistema)] + [
        Message(role=papeis[papel], content=texto) for papel, texto in historico]


async def stream(jarvis: Any, msgs: Sequence[Any], *, model: str, temperature: float,
                 max_tokens: int, **opcoes: Any) -> AsyncIterator[str]:
    """Os pedaços de texto do motor, pela ordem e sem filtro (o chamador ignora os vazios)."""
    async for pedaco in jarvis._engine.stream(
            msgs, model=model, temperature=temperature, max_tokens=max_tokens, **opcoes):
        yield pedaco


def temperatura_omissao(jarvis: Any) -> float:
    return float(jarvis.config.intelligence.temperature)


def analytics_ligado(jarvis: Any) -> bool:
    return bool(jarvis.config.analytics.enabled)


def conferir_contrato() -> list[str]:
    """Os problemas do OpenJarvis instalado com o que este adaptador espera; vazio se estiver tudo certo."""
    problemas: list[str] = []
    try:
        from openjarvis import Jarvis
        from openjarvis.core.types import Message, Role  # noqa: F401
        from openjarvis.engine.ollama import OllamaEngine
    except ImportError as exc:
        return [f"importação: {exc}"]
    if not callable(getattr(Jarvis, "_ensure_engine", None)):
        problemas.append("Jarvis._ensure_engine não existe")
    for papel in ("SYSTEM", "USER", "ASSISTANT"):
        if not hasattr(Role, papel):
            problemas.append(f"Role.{papel} não existe")
    return problemas + _conferir_stream(OllamaEngine)


def conferir_instancia(jarvis: Any) -> list[str]:
    """Como conferir_contrato(), mas no motor que o Jarvis aberto usa de verdade (o OllamaEngine vem
    embrulhado pelo InstrumentedEngine e pelas proteções de segurança, que também têm de passar as opções)."""
    if not motor_pronto(jarvis):
        return ["o motor não está ligado"]
    return _conferir_stream(type(jarvis._engine))


def _conferir_stream(classe: type) -> list[str]:
    nome = f"{classe.__name__}.stream"
    metodo = getattr(classe, "stream", None)
    if not inspect.isasyncgenfunction(metodo):
        return [f"{nome} não é um gerador assíncrono"]
    assinatura = inspect.signature(metodo).parameters
    problemas = []
    faltam = [p for p in PARAMETROS_STREAM if p not in assinatura]
    if faltam:
        problemas.append(f"{nome} sem {', '.join(faltam)}")
    if not any(p.kind is inspect.Parameter.VAR_KEYWORD for p in assinatura.values()):
        problemas.append(f"{nome} já não aceita opções extra (**kwargs)")
    return problemas
