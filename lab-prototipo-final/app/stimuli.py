"""Controlled stimulus selection; templates escape all inserted values."""

from .catalog import VARIANTS

TEMPLATES = {variant: f"stimuli/{variant}.html" for variant in VARIANTS}


def stimulus_template(variant: str) -> str:
    return TEMPLATES[variant]
