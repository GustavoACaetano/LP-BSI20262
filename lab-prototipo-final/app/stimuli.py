"""Controlled stimulus selection; templates escape all inserted values."""

from .catalog import VARIANTS

TEMPLATES = {variant: f"stimuli/{variant}.html" for variant in VARIANTS}


def stimulus_template(variant: str) -> str:
    return TEMPLATES[variant]


def docs_stimulus_template(variant: str, prefix: str) -> str:
    if prefix == "docs-v2" and variant != "control":
        return f"docs_v2_stimuli/{variant}.html"
    return "docs_" + TEMPLATES[variant]
