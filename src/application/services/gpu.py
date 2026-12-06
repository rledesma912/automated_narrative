"""La GPU por turnos (Spec-790 D10, Spec-830): la comparten las miniaturas, el video de la
Calabaza y audiogen. Antes de pedirle algo pesado a ComfyUI se libera lo que se pueda y, si
no alcanza la VRAM, se espera (audiogen se duerme solo al minuto sin pedidos)."""

import asyncio
import time
from collections.abc import AsyncIterator, Awaitable, Callable

CADA_S = 15


async def esperar_gpu(
    comfy,
    necesaria_mb: float,
    espera_s: float,
    error: Callable[[], Exception],
    liberar_llm: Callable[[], Awaitable[None]] | None = None,
    cada_s: float = CADA_S,
) -> AsyncIterator[None]:
    """Libera y espera hasta tener `necesaria_mb` libres. Avisa una vez (`yield`) si tiene
    que esperar; pasado `espera_s` levanta `error()`."""
    if liberar_llm is not None:
        await liberar_llm()
    await comfy.liberar()
    inicio = time.monotonic()
    avisado = False
    while await comfy.vram_libre_mb() < necesaria_mb:
        if not avisado:
            avisado = True
            yield None
        if time.monotonic() - inicio > espera_s:
            raise error()
        await asyncio.sleep(cada_s)
        await comfy.liberar()  # ComfyUI descarga sus modelos recién cuando queda libre
