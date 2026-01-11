"""
Module Loader - Active Services Only
LegalIndia.AI

Active Services:
1. case_discussion - Legal case discussion and analysis
2. factual_research - Factual legal research engine
3. property_opinion_3 - Property title opinion generation
"""
import os
import sys
import logging
import importlib.util

logger = logging.getLogger(__name__)

_loaded_modules = {}


class _ModuleProxy:
    """Lazy-loading proxy for modules."""

    def __init__(self, name):
        self._name = name
        self._module = None

    def _load(self):
        if self._module is None:
            if self._name in _loaded_modules:
                self._module = _loaded_modules[self._name]
            else:
                try:
                    self._module = importlib.import_module(f".{self._name}", package="modules")
                    _loaded_modules[self._name] = self._module
                    logger.info(f"Loaded module: {self._name}")
                except ImportError as e:
                    logger.error(f"Failed to load {self._name}: {e}")
                    return None
        return self._module

    def __getattr__(self, attr):
        module = self._load()
        if module is None:
            raise ImportError(f"Module {self._name} not available.")
        return getattr(module, attr)


# Active modules - only 3 services
case_discussion = _ModuleProxy("case_discussion")
factual_research = _ModuleProxy("factual_research")
property_opinion_3 = _ModuleProxy("property_opinion_3")


# Module registry for admin panel
ACTIVE_MODULES = {
    "case_discussion": {
        "name": "Case Discussion",
        "description": "Legal case discussion and analysis module",
        "proxy": case_discussion,
    },
    "factual_research": {
        "name": "Factual Research",
        "description": "Factual legal research engine",
        "proxy": factual_research,
    },
    "property_opinion_3": {
        "name": "Property Opinion",
        "description": "Property title opinion generation",
        "proxy": property_opinion_3,
    },
}


def get_module(name: str):
    """Get module by name."""
    if name in ACTIVE_MODULES:
        return ACTIVE_MODULES[name]["proxy"]
    return None


def list_modules():
    """List all active modules."""
    return [
        {"id": k, "name": v["name"], "description": v["description"]}
        for k, v in ACTIVE_MODULES.items()
    ]
