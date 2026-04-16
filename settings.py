"""
settings.py
------------------
Loads configuration from config.json.
"""

import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

CONFIG_PATH = Path(__file__).parent / "config.json"


def load_settings():
    if not CONFIG_PATH.exists():
        logger.warning("config.json not found, using defaults")
        return {}
    try:
        with open(CONFIG_PATH) as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        logger.error("Failed to parse config.json: %s", e)
        return {}
