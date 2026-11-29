
import sys
from pathlib import Path

# Add demo_project to Python's import path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from broken_app import calculate_total


def test_calculate_total():
    assert calculate_total(100, 3) == 300


def test_zero_quantity():
    assert calculate_total(100, 0) == 0


def test_decimal_price():
    assert calculate_total(12.5, 2) == 25.0
