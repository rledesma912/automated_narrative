"""Factorías para la creación de componentes de infraestructura."""

import logging

from src.config import LLM_ROLES, settings
from src.domain.interfaces import LLMProvider
from src.infrastructure.adapters import (
    AnthropicAdapter,
    FreeLLMAPIAdapter,
    GeminiCLIAdapter,
    MockLLMAdapter,
    OllamaAdapter,
    OpenAIAdapter,
    RoleRoutingAdapter,
)
from src.infrastructure.adapters.registro_llm import RegistroLLM

logger = logging.getLogger(__name__)


class LLMFactory:
    """Factoría para instanciar proveedores de LLM."""

    @staticmethod
    def get_provider(use_mock: bool = False, provider: str | None = None) -> LLMProvider:
        """Retorna una instancia de LLMProvider según la configuración.

        Spec-480: si los roles del perfil usan proveedores distintos (p. ej. la Voz en
        Anthropic y el resto en Ollama), devuelve un `RoleRoutingAdapter` con un adapter
        por proveedor. Con un solo proveedor, el adapter de siempre.
        """
        return RegistroLLM(LLMFactory._build(use_mock, provider))  # Spec-740 B3

    @staticmethod
    def _build(use_mock: bool, provider: str | None) -> LLMProvider:
        if use_mock:
            logger.info("[FACTORY] Usando proveedor Mock (Simulado)")
            return MockLLMAdapter()

        if provider:
            return LLMFactory._single(provider)

        # Spec-840: las miniaturas pueden ir en otro proveedor (gemma4 local en `openai-sol`);
        # entran en el ruteo solo si el perfil declara el rol (no cuentan en el costo del relato).
        roles = LLM_ROLES + (("miniatura",) if settings.has_role("miniatura") else ())
        by_role = {role: settings.role_provider(role) for role in roles}
        # Spec-720 D6: el respaldo de un rol (otro proveedor) también entra en el ruteo.
        respaldo = {
            role: cfg
            for role in LLM_ROLES
            if isinstance(cfg := settings.role_config(role).get("respaldo"), dict)
        }
        providers = set(by_role.values()) | {
            cfg.get("provider") or settings.llm_provider for cfg in respaldo.values()
        }
        if len(providers) <= 1:
            return LLMFactory._single(providers.pop() if providers else settings.llm_provider)

        adapters = {p: LLMFactory._single(p) for p in sorted(providers)}
        default = adapters.get(settings.llm_provider) or next(iter(adapters.values()))
        logger.info(f"[FACTORY] Perfil mixto por rol: {by_role}")
        return RoleRoutingAdapter(
            {r: adapters[p] for r, p in by_role.items()},
            default=default,
            respaldo={
                r: (adapters[cfg.get("provider") or settings.llm_provider], cfg)
                for r, cfg in respaldo.items()
            },
        )

    @staticmethod
    def _single(selected_provider: str) -> LLMProvider:
        if selected_provider == "gemini":
            logger.info(
                f"[FACTORY] Instanciando proveedor Gemini CLI ({settings.gemini_model_name})"
            )
            return GeminiCLIAdapter()

        if selected_provider == "anthropic":
            logger.info(f"[FACTORY] Instanciando proveedor Anthropic ({settings.anthropic_model})")
            return AnthropicAdapter()

        if selected_provider == "freellmapi":
            logger.info(f"[FACTORY] Instanciando proveedor FreeLLMAPI ({settings.freellmapi_url})")
            return FreeLLMAPIAdapter()

        if selected_provider == "openai":  # Spec-740 Parte F
            logger.info(f"[FACTORY] Instanciando proveedor OpenAI ({settings.openai_model})")
            return OpenAIAdapter()

        ollama_model = settings.role_config("voz").get("model", "mistral:latest")
        logger.info(f"[FACTORY] Instanciando proveedor Ollama ({ollama_model})")
        return OllamaAdapter()
