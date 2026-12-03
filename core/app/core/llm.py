"""LiteLLM chat model routing configured by provider profiles in JSON.

Each profile can define its own credential, general models, native-audio
models, API base, and other LiteLLM parameters. Profiles and model entries are
flattened in file order, which is also the failover order. Multiple profiles
for the same provider are supported so accounts with separate API keys can be
used as separate deployments.

If the configured file is absent, the legacy `LLM_PROVIDER` + `LLM_MODEL`
settings still build a single-model general pool.
"""

import json
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from dotenv import dotenv_values
from langchain_core.language_models import BaseChatModel
from langchain_litellm import ChatLiteLLM, ChatLiteLLMRouter
from litellm import Router

from app.core.config import settings

_LEGACY_PROVIDER_PREFIX = {
    "google": "gemini",
    "openrouter": "openrouter",
    "ollama": "ollama",
}
_CAPABILITY_PROVIDER = {
    "gemini": "google",
    "vertex_ai": "google",
    "ollama_chat": "ollama",
}
_SETTINGS_API_KEYS = {
    "gemini": ("gemini_api_key", "google_api_key"),
    "google": ("gemini_api_key", "google_api_key"),
    "anthropic": ("anthropic_api_key",),
    "openai": ("openai_api_key",),
    "openrouter": ("openrouter_api_key",),
    "groq": ("groq_api_key",),
}
_ENV_REFERENCE = re.compile(r"^\$\{([A-Za-z_][A-Za-z0-9_]*)\}$")


def _config_path() -> Path:
    path = Path(settings.llm_config_file).expanduser()
    if not path.is_absolute():
        # Resolve relative paths from the core project directory, regardless
        # of whether the app was launched by uv, Docker Compose, or Gunicorn.
        path = Path(__file__).resolve().parents[2] / path
    return path.resolve()


@lru_cache(maxsize=4)
def _read_provider_config(path: str) -> dict[str, Any] | None:
    config_path = Path(path)
    if not config_path.is_file():
        return None
    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read LLM provider config '{config_path}': {exc}") from exc

    if not isinstance(config, dict) or not isinstance(config.get("providers"), list):
        raise ValueError(
            f"LLM provider config '{config_path}' must contain a 'providers' array"
        )
    defaults = config.get("defaults", {})
    if not isinstance(defaults, dict):
        raise ValueError("LLM provider config 'defaults' must be an object")

    for index, profile in enumerate(config["providers"]):
        if not isinstance(profile, dict) or not isinstance(profile.get("provider"), str):
            raise ValueError(f"LLM provider entry {index} must include a provider string")
        for key in ("models", "vision_models", "voice_models", "live_models"):
            models = profile.get(key, [])
            if not isinstance(models, list) or any(not isinstance(m, str) for m in models):
                raise ValueError(
                    f"LLM provider entry {index} field '{key}' must be an array of strings"
                )
            if key == "live_models" and models and profile["provider"] not in (
                "gemini",
                "google",
            ):
                raise ValueError(
                    f"LLM provider entry {index} uses live_models, which requires "
                    "the Gemini Live API provider ('gemini')"
                )
        litellm_params = profile.get("litellm_params", {})
        if not isinstance(litellm_params, dict):
            raise ValueError(
                f"LLM provider entry {index} field 'litellm_params' must be an object"
            )
    return config


def provider_config() -> dict[str, Any] | None:
    """Load the JSON config, or None when using the legacy env settings."""
    return _read_provider_config(str(_config_path()))


def has_provider_config() -> bool:
    return provider_config() is not None


@lru_cache(maxsize=1)
def _dotenv_secrets() -> dict[str, str | None]:
    """Read .env values for JSON `api_key_env` references when locally used."""
    env_file = settings.model_config.get("env_file", ".env")
    if isinstance(env_file, (tuple, list)):
        env_file = env_file[0] if env_file else ".env"
    return dotenv_values(env_file)


def _read_secret_env(name: str) -> str | None:
    return os.getenv(name) or _dotenv_secrets().get(name)


def _provider_api_key(provider: str) -> str | None:
    """Resolve a conventional provider key for legacy or unkeyed profiles."""
    for setting_name in _SETTINGS_API_KEYS.get(provider, ()):
        if value := getattr(settings, setting_name, None):
            return value
    return _read_secret_env(f"{provider.upper()}_API_KEY")


def _profile_api_key(profile: dict[str, Any]) -> str | None:
    env_name = profile.get("api_key_env")
    if env_name:
        if not isinstance(env_name, str):
            raise ValueError("Provider 'api_key_env' must be a string")
        if value := _read_secret_env(env_name):
            return value
        raise ValueError(
            f"Provider '{profile.get('name', profile['provider'])}' requires environment variable {env_name}"
        )

    value = profile.get("api_key")
    if isinstance(value, str):
        match = _ENV_REFERENCE.fullmatch(value)
        if match:
            env_name = match.group(1)
            if env_value := _read_secret_env(env_name):
                return env_value
            raise ValueError(
                f"Provider '{profile.get('name', profile['provider'])}' requires environment variable {env_name}"
            )
        if value.startswith("env:"):
            env_name = value[4:]
            if env_value := _read_secret_env(env_name):
                return env_value
            raise ValueError(
                f"Provider '{profile.get('name', profile['provider'])}' requires environment variable {env_name}"
            )
        if value.strip():
            return value
    return _provider_api_key(profile["provider"])


def _litellm_model(provider: str, model: str) -> str:
    prefix = _LEGACY_PROVIDER_PREFIX.get(provider, provider)
    if model.startswith(f"{prefix}/"):
        return model
    return f"{prefix}/{model}"


def _legacy_profile() -> dict[str, Any]:
    provider = _LEGACY_PROVIDER_PREFIX.get(settings.llm_provider, settings.llm_provider)
    profile: dict[str, Any] = {
        "name": "legacy",
        "provider": provider,
        "models": [settings.llm_model],
        "voice_models": [],
    }
    if provider == "gemini":
        profile["api_key"] = settings.gemini_api_key or settings.google_api_key
    else:
        profile["api_key"] = _provider_api_key(provider)
    if provider == "openai" and settings.openai_base_url:
        profile["api_base"] = settings.openai_base_url
    elif provider == "ollama" and settings.ollama_base_url:
        profile["api_base"] = settings.ollama_base_url
    return profile


def _pool_entries(pool_key: str) -> list[dict[str, Any]]:
    config = provider_config()
    profiles = config["providers"] if config is not None else [_legacy_profile()]
    entries: list[dict[str, Any]] = []

    for profile in profiles:
        provider = profile["provider"]
        models = profile.get(pool_key, [])
        if not models:
            continue
        api_key = _profile_api_key(profile)
        for model in models:
            params = dict(profile.get("litellm_params", {}))
            params["model"] = _litellm_model(provider, model)
            if api_key:
                params["api_key"] = api_key
            api_base = profile.get("api_base")
            if api_base:
                params["api_base"] = api_base
            entries.append(
                {
                    "provider": provider,
                    "model": params["model"],
                    "params": params,
                    "profile": profile.get("name", provider),
                }
            )
    return entries


def general_models() -> list[str]:
    """Configured general model pool, in failover order."""
    models = [entry["model"] for entry in _pool_entries("models")]
    if not models:
        raise ValueError("LLM provider config must include at least one general model")
    return models


def voice_models() -> list[str]:
    """Configured native-audio pool, in failover order."""
    return [entry["model"] for entry in _pool_entries("voice_models")]


def live_model_entries() -> list[dict[str, str]]:
    """Gemini Live API deployments, in account failover order.

    Live API models use a stateful WebSocket protocol rather than LiteLLM's
    chat-completion route, so this pool exposes per-account keys to the
    realtime voice fallback adapter.
    """
    config = provider_config()
    if config is None:
        return []

    entries: list[dict[str, str]] = []
    for profile in config["providers"]:
        models = profile.get("live_models", [])
        if not models:
            continue
        api_key = _profile_api_key(profile)
        if not api_key:
            raise ValueError(
                f"Gemini Live profile '{profile.get('name', profile['provider'])}' "
                "requires an API key"
            )
        for model in models:
            entries.append(
                {
                    "model": model,
                    "api_key": api_key,
                    "profile": profile.get("name", profile["provider"]),
                }
            )
    return entries


def model_identity(*, voice: bool = False) -> tuple[str, str]:
    """Return the first configured model as (capability-provider, model-name)."""
    models = voice_models() if voice else general_models()
    if not models:
        raise ValueError("LLM_VOICE_MODELS has no configured native-audio model")
    provider, _, name = models[0].partition("/")
    return _CAPABILITY_PROVIDER.get(provider, provider), name


def vision_models() -> list[str]:
    """Models that can accept images, kept separate from text-only fallbacks.

    Provider profiles may declare ``vision_models`` explicitly. Existing
    profiles without that field are filtered by the capability registry; an
    explicit ``LLM_SUPPORTS_VISION=true`` opts the whole general pool in for
    custom OpenAI-compatible or locally hosted vision models.
    """
    config = provider_config()
    if config is not None and any(
        "vision_models" in profile for profile in config["providers"]
    ):
        return [entry["model"] for entry in _pool_entries("vision_models")]

    from app.core.llm_capabilities import resolve_capabilities

    entries = _pool_entries("models")
    if settings.llm_supports_vision is True:
        return [entry["model"] for entry in entries]
    return [
        entry["model"]
        for entry in entries
        if resolve_capabilities(
            _CAPABILITY_PROVIDER.get(entry["provider"], entry["provider"]),
            entry["model"].partition("/")[2],
        ).vision
    ]


def vision_model_identity() -> tuple[str, str]:
    """Return the first vision model as (capability-provider, model-name)."""
    models = vision_models()
    if not models:
        raise ValueError("LLM provider config has no vision-capable models")
    provider, _, name = models[0].partition("/")
    return _CAPABILITY_PROVIDER.get(provider, provider), name


def _config_defaults() -> dict[str, Any]:
    config = provider_config()
    return config.get("defaults", {}) if config else {}


def _deployment(entry: dict[str, Any], group: str) -> dict[str, Any]:
    return {"model_name": group, "litellm_params": dict(entry["params"])}


def _add_pool(
    model_list: list[dict[str, Any]],
    fallbacks: list[dict[str, Any]],
    pool_name: str,
    entries: list[dict[str, Any]],
) -> str:
    if not entries:
        raise ValueError(f"LLM provider config has no '{pool_name}' model entries")
    groups = [f"{pool_name}-{index}" for index in range(len(entries))]
    model_list.extend(
        _deployment(entry, group) for entry, group in zip(entries, groups)
    )
    if len(groups) > 1:
        fallbacks.append({groups[0]: groups[1:]})
    return groups[0]


@lru_cache(maxsize=1)
def get_router() -> Router:
    """Shared process-local LiteLLM Router; cooldown state is kept per worker."""
    model_list: list[dict[str, Any]] = []
    fallbacks: list[dict[str, list[str]]] = []
    _add_pool(model_list, fallbacks, "general", _pool_entries("models"))
    image_entries = vision_models()
    if image_entries:
        vision_pool = _pool_entries("vision_models")
        if not vision_pool:
            # Legacy profiles and provider configs without an explicit vision
            # list derive the pool from the already capability-filtered names.
            allowed = set(image_entries)
            vision_pool = [
                entry
                for entry in _pool_entries("models")
                if entry["model"] in allowed
            ]
        _add_pool(model_list, fallbacks, "vision", vision_pool)
    voice_entries = _pool_entries("voice_models")
    if voice_entries:
        _add_pool(model_list, fallbacks, "voice", voice_entries)

    defaults = _config_defaults()
    return Router(
        model_list=model_list,
        fallbacks=fallbacks,
        default_litellm_params={
            "drop_params": bool(defaults.get("drop_params", True))
        },
        num_retries=int(defaults.get("retries", settings.llm_router_retries)),
        allowed_fails=int(defaults.get("allowed_fails", 1)),
        cooldown_time=int(defaults.get("cooldown_seconds", 5)),
        max_fallbacks=max(5, len(model_list)),
    )


def _routed_model(group: str, **kwargs) -> BaseChatModel:
    # Let LiteLLM Router own retries instead of starting a second retry loop in
    # the LangChain wrapper.
    kwargs.setdefault("max_retries", 0)
    if "thinking_budget" in kwargs:
        model_kwargs = dict(kwargs.get("model_kwargs", {}))
        model_kwargs["thinking_budget"] = kwargs.pop("thinking_budget")
        kwargs["model_kwargs"] = model_kwargs
    defaults = _config_defaults()
    if group == "voice":
        kwargs.setdefault("max_tokens", int(defaults.get("voice_max_tokens", 256)))
    return ChatLiteLLMRouter(
        router=get_router(),
        model_name=f"{group}-0",
        temperature=float(defaults.get("temperature", settings.llm_temperature)),
        **kwargs,
    )


def get_chat_model(
    provider: str | None = None,
    model: str | None = None,
    **kwargs,
) -> BaseChatModel:
    """Build the general routed model, or a direct model for explicit overrides."""
    if provider is not None or model is not None:
        provider = provider or settings.llm_provider
        model = model or settings.llm_model
        prefix = _LEGACY_PROVIDER_PREFIX.get(provider, provider)
        params: dict[str, Any] = {
            "model": _litellm_model(prefix, model),
            "temperature": settings.llm_temperature,
        }
        if api_key := _provider_api_key(prefix):
            params["api_key"] = api_key
        if provider == "openai" and settings.openai_base_url:
            params["api_base"] = settings.openai_base_url
        if provider == "ollama" and settings.ollama_base_url:
            params["api_base"] = settings.ollama_base_url
        if "thinking_budget" in kwargs:
            model_kwargs = dict(kwargs.pop("model_kwargs", {}))
            model_kwargs["thinking_budget"] = kwargs.pop("thinking_budget")
            params["model_kwargs"] = model_kwargs
        params.update(kwargs)
        return ChatLiteLLM(**params)
    return _routed_model("general", **kwargs)


def get_voice_chat_model(**kwargs) -> BaseChatModel:
    """Build the separate native-audio model pool."""
    if not voice_models():
        raise RuntimeError("No native-audio models are configured in the provider JSON")
    return _routed_model("voice", **kwargs)


def get_media_chat_model(**kwargs) -> BaseChatModel:
    """Build the general model for image turns."""
    if not has_provider_config() and settings.llm_provider == "google":
        kwargs.setdefault("thinking_budget", 0)
    return get_chat_model(**kwargs)


def get_vision_chat_model(**kwargs) -> BaseChatModel:
    """Build the image-only routed pool, excluding text-only fallbacks."""
    if not vision_models():
        raise RuntimeError("No vision-capable models are configured")
    kwargs.setdefault("max_retries", 0)
    if "thinking_budget" in kwargs:
        model_kwargs = dict(kwargs.get("model_kwargs", {}))
        model_kwargs["thinking_budget"] = kwargs.pop("thinking_budget")
        kwargs["model_kwargs"] = model_kwargs
    elif not has_provider_config() and settings.llm_provider == "google":
        kwargs["thinking_budget"] = 0
    defaults = _config_defaults()
    return ChatLiteLLMRouter(
        router=get_router(),
        model_name="vision-0",
        temperature=float(defaults.get("temperature", settings.llm_temperature)),
        **kwargs,
    )
