"""Routing kernel loading and fallback behavior."""
from __future__ import annotations

import numpy as np
import pytest

from kicad_scene.routing import RoutingUnavailable, kernel_info, load_kernel


def test_python_kernel_is_available_and_deterministic():
    kernel = load_kernel(prefer="python")
    info = kernel_info(kernel)
    assert info["status"] == "available"
    assert info["backend"] == "python"
    assert info["compiled"] is False
    blocked = np.zeros((1, 6, 7), dtype=np.uint8)
    via = np.zeros((6, 7), dtype=np.uint8)
    output = np.zeros(200, dtype=np.int32)
    costs = np.array([1.0, 1.0, 1.65, 28.0, 12.0, 5.0, 3.0], dtype=np.float32)
    first = kernel.corridor_multi(blocked, via, 7, 6, 0, 0, 0, 6, 5, 0, 0,
                                  output, len(output), costs)
    first_path = output[:first].tolist()
    second = kernel.corridor_multi(blocked, via, 7, 6, 0, 0, 0, 6, 5, 0, 0,
                                   output, len(output), costs)
    assert first == second > 1
    assert output[:second].tolist() == first_path


def test_native_kernel_reports_its_backend():
    try:
        kernel = load_kernel(prefer="native")
    except RoutingUnavailable as error:
        pytest.skip(f"native routing kernel unavailable: {error}")
    info = kernel_info(kernel)
    assert info["status"] == "available"
    assert info["compiled"] is True
    assert kernel.path is not None and kernel.path.is_file()


def test_kernel_blocks_without_path():
    kernel = load_kernel(prefer="python")
    blocked = np.ones((1, 4, 4), dtype=np.uint8)
    via = np.zeros((4, 4), dtype=np.uint8)
    output = np.zeros(20, dtype=np.int32)
    costs = np.array([1.0, 1.0, 1.65, 28.0, 12.0, 5.0, 3.0], dtype=np.float32)
    assert kernel.corridor_multi(blocked, via, 4, 4, 0, 0, 0, 3, 3, 0, 0,
                                 output, len(output), costs) == 0
