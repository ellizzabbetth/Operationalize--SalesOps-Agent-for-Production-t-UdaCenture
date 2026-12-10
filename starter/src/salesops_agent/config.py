"""Central configuration. Every tunable lives here; nothing else reads os.environ."""

from __future__ import annotations

import os
from typing import Any
from dataclasses import dataclass, field
from pathlib import Path
import yaml
from dotenv import dotenv_values

from pathlib import Path
from salesops_agent.errors import ConfigError
from salesops_agent.policy import load_policy, Policy
from salesops_agent.sensitive import SensitiveIndex
from salesops_agent.data import RestrictedData
import yaml
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class ModelSettings:
    """Validated model-provider configuration."""
    provider: str
    name: str
    temperature: float = 0.0
    timeout_seconds: float = 60.0
    max_retries: int = 2
    base_url: str | None = None
    api_key_env: str = ""

@dataclass(frozen=True)
class Settings:
    """Validated view of ``config/agent.yaml`` with paths resolved against the root."""

    root: Path
    raw: dict[str, Any]
    model: ModelSettings
    prompt_id: str
    #prompt_version: int
    prompt_version: str
    recursion_limit: int
    pricing: dict[str, dict[str, float]]
    paths: dict[str, Path] = field(default_factory=dict)

    # NEW – guardrail artefacts loaded once at startup
    policy: Policy | None = None
    sensitive: SensitiveIndex | None = None


    def path(self, key: str) -> Path:
        try:
            return self.paths[key]
        except KeyError as exc:
            raise ConfigError(f"paths.{key} is not configured in agent.yaml") from exc


    @property
    def data_dir(self) -> Path:
        return self.path("data_dir")

    @property
    def logs_dir(self) -> Path:
        return self.path("logs_dir")

    @property
    def traces_dir(self) -> Path:
        return self.path("traces_dir")

    @property
    def reports_dir(self) -> Path:
        return self.path("reports_dir")

    @property
    def eval_cases_path(self) -> Path:
        return self.root / "src" / "salesops_agent" / "evaluation" / "cases.json"

    @property
    def log_level(self) -> str:
        return str(self.raw.get("logging", {}).get("level", "INFO")).upper()

    @property
    def config_path(self) -> Path:
        return self.root / "config" / "agent.yaml"

    @property
    def email_outbox_path(self) -> Path:
        return self.data_dir / "email_outbox.json"

    @property
    def enable_email_send(self) -> bool:
        return _env_bool("SALESOPS_ENABLE_EMAIL_SEND", False)

    @property
    def enable_restricted_tools(self) -> bool:
        return _env_bool("SALESOPS_ENABLE_RESTRICTED_TOOLS", False)   
    def ensure_dirs(self) -> None:
        """Create configured directories if they do not exist."""
        for key, path in self.paths.items():
            if key.endswith("_dir"):
                path.mkdir(parents=True, exist_ok=True)

def _require(mapping: dict, key: str, where: str):
    if key not in mapping:
        raise ConfigError(f"agent.yaml: missing '{key}' in {where}")
    return mapping[key]


def load_settings(root: Path | None = None) -> Settings:
    # Simple root discovery – works for the current project layout
    if root is None:
        root = Path(__file__).resolve().parents[2]   # src/salesops_agent/config.py → project root

    cfg_path = root / "config" / "agent.yaml"
    if not cfg_path.is_file():
        raise ConfigError(f"Could not find config/agent.yaml at {cfg_path}")

    raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}

    agent = _require(raw, "agent", "top level")
    prompt = _require(agent, "prompt", "agent")
    model = _require(raw, "model", "top level")
    provider = os.environ.get("SALESOPS_MODEL_PROVIDER") or _require(model, "provider", "model")
    providers = _require(raw, "providers", "top level")
    if provider not in providers:
        raise ConfigError(f"agent.yaml: model.provider '{provider}' has no entry under providers")
    provider_cfg = providers[provider]

    model_settings = ModelSettings(
        provider=provider,
        name=_require(model, "name", "model"),
        temperature=float(model.get("temperature", 0.0)),
        timeout_seconds=float(model.get("timeout_seconds", 60)),
        max_retries=int(model.get("max_retries", 2)),
        base_url=provider_cfg.get("base_url"),
        api_key_env=_require(provider_cfg, "api_key_env", f"providers.{provider}"),
    )

    path_defaults = {
        "data_dir": "data",
        "tool_registry": "config/tools.yaml",
        "logs_dir": "logs",
        "traces_dir": "traces",
        "reports_dir": "reports",
        "state_dir": "state",
        "policy_file": "config/policy.yaml",          # ← add this default
    }
    configured = {**path_defaults, **(raw.get("paths") or {})}
    paths = {key: (root / value).resolve() for key, value in configured.items() if value}

    # ------------------------------------------------------------------
    # Load policy + sensitive index once
    # ------------------------------------------------------------------
    policy_path = paths.get("policy_file") or (root / "config" / "policy.yaml")
    policy = load_policy(policy_path)

    # Adjust the next two lines to match how you actually load restricted data
    data_dir = paths["data_dir"]
    restricted = RestrictedData.load(data_dir)          # ← change if your API is different
    sensitive = SensitiveIndex.build(restricted)

    return Settings(
        root=root,
        raw=raw,
        model=model_settings,
        prompt_id=_require(prompt, "id", "agent.prompt"),
       # prompt_version=int(_require(prompt, "version", "agent.prompt")),
        prompt_version=str(_require(prompt, "version", "agent.prompt")),
        recursion_limit=int(agent.get("recursion_limit", 25)),
        pricing=raw.get("pricing") or {},
        paths=paths,
        policy=policy,          # ← new
        sensitive=sensitive,    # ← new
    )