"""Ollama adapter for LLM."""

import logging
import time

import httpx

from src.config import settings
from src.domain.interfaces import ImagenEntrada, LLMResponse

logger = logging.getLogger(__name__)


class OllamaAdapter:
    """Adapter for Ollama API."""

    def __init__(self, host: str | None = None):
        self.base_url = (host or settings.ollama_host).rstrip("/") + "/api/generate"
        self.timeout = httpx.Timeout(1200.0, connect=10.0)

    async def generate(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        model: str | None = None,
        temperature: float | None = None,
        role: str | None = None,
        num_ctx: int | None = None,
        num_predict: int | None = None,
        response_schema: dict | None = None,
        images: list[ImagenEntrada] | None = None,
        **kwargs,
    ) -> LLMResponse:
        """Generate text with Ollama.

        role: si se especifica, carga num_ctx/num_predict/stop desde llm_core_definitions.yaml.
        """
        role_cfg = settings.role_config(role) if role else {}

        model_name = model or role_cfg.get("model") or "mistral:latest"
        temp = temperature if temperature is not None else float(role_cfg.get("temperature", 0.6))

        full_prompt = f"{system_prompt}\n\n{prompt}" if system_prompt else prompt

        options: dict = {
            "temperature": temp,
            "top_p": 0.9,
            "repeat_penalty": 1.15,
            "num_ctx": int(num_ctx if num_ctx is not None else role_cfg.get("num_ctx", 4096)),
            "num_predict": int(
                num_predict if num_predict is not None else role_cfg.get("num_predict", 2048)
            ),
        }

        payload: dict = {
            "model": model_name,
            "prompt": full_prompt,
            "stream": False,
            "options": options,
            "keep_alive": "30m",
        }

        if images:
            # Spec-790 T6.5: los modelos que miran imágenes (gemma3) las reciben en base64.
            payload["images"] = [i.base64() for i in images]

        if response_schema:
            # Spec-530: Ollama restringe la salida al esquema (structured outputs).
            payload["format"] = response_schema

        if "think" in role_cfg:
            # Spec-840: los modelos que piensan (qwen3-vl) gastan el num_predict pensando.
            payload["think"] = bool(role_cfg["think"])

        stop_sequences = role_cfg.get("stop", [])
        if stop_sequences:
            payload["stop"] = stop_sequences

        logger.debug(
            f"[OLLAMA] model={model_name}, role={role}, temp={temp}, "
            f"num_ctx={options['num_ctx']}, num_predict={options['num_predict']}, "
            f"stop={stop_sequences}"
        )
        logger.debug(f"[OLLAMA] ===PROMPT_START===\n{full_prompt}\n===PROMPT_END===")

        t0 = time.perf_counter()
        async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True) as client:
            response = await client.post(self.base_url, json=payload)
            response.raise_for_status()
            data = response.json()
            content = data.get("response", "")

        elapsed = time.perf_counter() - t0
        logger.debug(f"[OLLAMA] ===RESPONSE_START===\n{content}\n===RESPONSE_END===")
        logger.debug(f"[OLLAMA] elapsed={elapsed:.2f}s, len={len(content)}")

        return LLMResponse(
            text=content,
            elapsed_s=elapsed,
            provider="ollama",
            model=data.get("model") or model_name,
        )

    async def close(self) -> None:
        """Close connection (no-op for Ollama)."""
        pass


async def descargar_modelo(model: str, host: str | None = None) -> None:
    """Spec-840: saca el modelo de la VRAM ya (keep_alive 0) para que ComfyUI tenga la GPU.

    Sin Ollama no hay nada que liberar: el error se ignora.
    """
    url = (host or settings.ollama_host).rstrip("/") + "/api/generate"
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            await client.post(url, json={"model": model, "keep_alive": 0})
    except httpx.HTTPError:
        pass
