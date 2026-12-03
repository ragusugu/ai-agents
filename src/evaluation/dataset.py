"""Fifty fixed synthetic tasks; expected outcomes never enter live prompts."""
from copy import deepcopy
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]


def load():return json.loads((ROOT/'challenges/challenge13/dataset.json').read_text(encoding='utf-8'))['tasks']
