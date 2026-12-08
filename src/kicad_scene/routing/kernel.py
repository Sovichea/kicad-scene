"""Cross-platform loader for the bounded corridor kernel.

The compiled C++ kernel is preferred. When it is unavailable the loader builds
it from the packaged source in a user cache, or falls back to an equivalent
pure-Python search. A missing optional routing dependency must never break
unrelated kicad-scene commands.
"""
from __future__ import annotations

import ctypes
import heapq
import os
import platform
import shutil
import subprocess
import tempfile
from hashlib import sha256
from pathlib import Path

SOURCE = Path(__file__).with_name("corridor.cpp")
PACKAGE = Path(__file__).with_name("_native")
SUFFIXES = {
    "Windows": (".dll",),
    "Darwin": (".dylib", ".so"),
    "Linux": (".so",),
}


class RoutingUnavailable(RuntimeError):
    """Routing capability is missing or its dependencies are unavailable."""


def _platform_suffix() -> str:
    return SUFFIXES.get(platform.system(), (".so",))[0]


def _cache_path() -> Path:
    root = Path(
        os.environ.get("KICAD_SCENE_ROUTING_CACHE")
        or (Path(os.environ.get("LOCALAPPDATA", Path.home() / ".cache"))
            / "kicad-scene" / "routing")
    )
    digest = sha256(SOURCE.read_bytes()).hexdigest()[:16]
    return root / f"corridor-{digest}{_platform_suffix()}"


def _compiler_command(source: Path, output: Path) -> list[str] | None:
    system = platform.system()
    if system == "Windows":
        for compiler in ("g++", "clang++"):
            executable = shutil.which(compiler)
            if executable:
                return [executable, "-O3", "-shared", "-static",
                        "-static-libgcc", "-static-libstdc++",
                        str(source), "-o", str(output)]
        return None
    executable = shutil.which("c++") or shutil.which("g++") or shutil.which("clang++")
    if not executable:
        return None
    if system == "Darwin":
        return [executable, "-O3", "-dynamiclib", str(source), "-o", str(output)]
    return [executable, "-O3", "-shared", "-fPIC", str(source), "-o", str(output)]


def _build() -> tuple[Path | None, str]:
    if os.environ.get("KICAD_SCENE_DISABLE_ROUTING_BUILD"):
        return None, "source build disabled by KICAD_SCENE_DISABLE_ROUTING_BUILD"
    if not SOURCE.is_file():
        return None, f"packaged kernel source is missing: {SOURCE}"
    target = _cache_path()
    if target.is_file() and target.stat().st_size > 0:
        return target, ""
    target.unlink(missing_ok=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix="corridor-", suffix=target.suffix, dir=target.parent
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    command = _compiler_command(SOURCE, temporary)
    if command is None:
        temporary.unlink(missing_ok=True)
        return None, "no C++ compiler found for source build"
    try:
        run = subprocess.run(command, capture_output=True, text=True,
                             timeout=300, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        temporary.unlink(missing_ok=True)
        return None, f"kernel build failed: {error}"
    if run.returncode != 0 or not temporary.is_file() or temporary.stat().st_size == 0:
        temporary.unlink(missing_ok=True)
        return None, (
            "kernel build failed: "
            + (run.stderr or run.stdout).strip()[:1000]
        )
    temporary.replace(target)
    return target, ""


def _load_ctypes(path: Path, heading=False):
    try:
        import numpy as np
    except ImportError as error:  # pragma: no cover - exercised by capability tests
        raise RoutingUnavailable(
            "routing requires the optional dependency 'numpy'; "
            "install kicad-scene[routing]"
        ) from error
    library = ctypes.CDLL(str(path.resolve()))
    function = library.corridor_multi_heading if heading else library.corridor_multi
    function.argtypes = [
        np.ctypeslib.ndpointer(dtype=np.uint8, flags="C_CONTIGUOUS"),
        np.ctypeslib.ndpointer(dtype=np.uint8, flags="C_CONTIGUOUS"),
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, np.ctypeslib.ndpointer(dtype=np.int32, flags="C_CONTIGUOUS"),
        ctypes.c_int,
        np.ctypeslib.ndpointer(dtype=np.float32, flags="C_CONTIGUOUS"),
    ]
    if heading: function.argtypes += [ctypes.c_int]*3
    function.restype = ctypes.c_int
    return function


def _python_search(blocked, via, width, height, sx, sy, sl, tx, ty, tl,
                   allow, capacity, costs, sh=8, th=8, max_turn=2):
    """Equivalent bounded A* search used when no compiled kernel is available."""
    if not (0<=sh<=8 and 0<=th<=8 and 0<=max_turn<=2):return []
    if width <= 0 or height <= 0 or capacity <= 0 or not 0 <= allow <= 2:
        return []
    if sl < 0 or sl > allow or tl < 0 or tl > allow:
        return []
    if not (0 <= sx < width and 0 <= sy < height and 0 <= tx < width and 0 <= ty < height):
        return []
    if costs[0] <= 0 or costs[0] != costs[1] or costs[2] <= costs[0] or costs[3] <= 0:
        return []
    size = width * height
    if size > 2_000_000:
        return []
    flat = memoryview(blocked).cast("B").tolist()
    vias = memoryview(via).cast("B").tolist()
    start = sl * size + sy * width + sx
    target = tl * size + ty * width + tx
    if flat[start] or flat[target]:
        return []
    dx = (1, 1, 0, -1, -1, -1, 0, 1)
    dy = (0, 1, 1, 1, 0, -1, -1, -1)

    def neighbour(node, direction):
        layer = node // size
        remainder = node % size
        x, y = remainder % width, remainder // width
        nx, ny = x + dx[direction], y + dy[direction]
        if not (0 <= nx < width and 0 <= ny < height):
            return -1
        if direction & 1 and (
            flat[layer * size + y * width + nx] or flat[layer * size + ny * width + x]
        ):
            return -1
        candidate = layer * size + ny * width + nx
        return -1 if flat[candidate] else candidate

    def step(direction, layer):
        return (1.4142135623730951 if direction & 1 else 1.0) * costs[layer]

    def transition(first, second):
        return costs[3] + (costs[4] if 2 in (first, second) else 0.0)

    infinity = float("inf")
    field = [infinity] * (size * (allow + 1))
    field[target] = 0.0
    queue = [(0.0, target)]
    while queue:
        distance, node = heapq.heappop(queue)
        if distance > field[node]:
            continue
        layer = node // size
        for direction in range(8):
            candidate = neighbour(node, direction)
            if candidate < 0:
                continue
            value = distance + step(direction, layer)
            if value < field[candidate]:
                field[candidate] = value
                heapq.heappush(queue, (value, candidate))
        remainder = node % size
        if vias[remainder]:
            for other in range(allow + 1):
                if other == layer:
                    continue
                candidate = other * size + remainder
                if flat[candidate]:
                    continue
                value = distance + transition(layer, other)
                if value < field[candidate]:
                    field[candidate] = value
                    heapq.heappush(queue, (value, candidate))
    if field[start] == infinity:
        return []
    state_count = (size * (allow + 1)) * 9
    distance = [infinity] * state_count
    previous = [-1] * state_count
    initial = start * 9 + sh
    distance[initial] = 0.0
    queue = [(field[start], 0.0, initial)]
    goal = -1
    while queue:
        _, used, state = heapq.heappop(queue)
        if used > distance[state]:
            continue
        node, heading = state // 9, state % 9
        if node == target and (th==8 or heading!=8 and min(abs(heading-th),8-abs(heading-th))<=max_turn):
            goal = state
            break
        layer = node // size
        remainder = node % size
        for direction in range(8):
            candidate = neighbour(node, direction)
            if candidate < 0:
                continue
            turn = 0 if heading == 8 else min(abs(direction - heading), 8 - abs(direction - heading))
            if turn > max_turn:
                continue
            value = used + step(direction, layer)
            if turn:
                value += costs[5] + costs[6] * (turn - 1)
            next_state = candidate * 9 + direction
            if value < distance[next_state] and field[candidate] != infinity:
                distance[next_state] = value
                previous[next_state] = state
                heapq.heappush(queue, (value + field[candidate], value, next_state))
        if vias[remainder] and heading != 8 and not (node==start and sh!=8):
            for other in range(allow + 1):
                if other == layer:
                    continue
                candidate = other * size + remainder
                if flat[candidate]:
                    continue
                value = used + transition(layer, other)
                next_state = candidate * 9 + 8
                if value < distance[next_state] and field[candidate] != infinity:
                    distance[next_state] = value
                    previous[next_state] = state
                    heapq.heappush(queue, (value + field[candidate], value, next_state))
    if goal < 0:
        return []
    path = []
    state = goal
    while state >= 0:
        path.append(state // 9)
        state = previous[state]
    path.reverse()
    return path if len(path) <= capacity else []


class RoutingKernel:
    def __init__(self, backend: str, function=None, path: Path | None = None,
                 diagnostic: str = ""):
        self.backend = backend
        self._function = function
        self.path = path
        self.diagnostic = diagnostic
        self._heading_function = None
        if self.compiled and path is not None:
            try: self._heading_function = _load_ctypes(path, heading=True)
            except (OSError, AttributeError): pass

    @property
    def compiled(self) -> bool:
        return self.backend == "native"

    def corridor_multi(self, blocked, via, width, height, sx, sy, sl, tx, ty,
                       tl, allow, output, capacity, costs, *, sh=8, th=8, max_turn=2):
        if (sh,th,max_turn)!=(8,8,2) and self._heading_function is not None:
            return int(self._heading_function(blocked,via,width,height,sx,sy,sl,tx,ty,tl,allow,output,capacity,costs,sh,th,max_turn))
        if self.compiled and (sh,th,max_turn)==(8,8,2):
            return int(self._function(
                blocked, via, width, height, sx, sy, sl, tx, ty, tl,
                allow, output, capacity, costs,
            ))
        path = _python_search(
            blocked, via, width, height, sx, sy, sl, tx, ty, tl,
            allow, capacity, costs, sh, th, max_turn,
        )
        if not path:
            return 0
        output[:len(path)] = path
        return len(path)


def load_kernel(path: str | Path | None = None, *, prefer: str = "auto") -> RoutingKernel:
    """Load the native kernel, build it, or use the Python fallback.

    prefer: "auto", "native", or "python".
    """
    if prefer not in {"auto", "native", "python"}:
        raise ValueError("prefer must be auto, native or python")
    try:
        import numpy  # noqa: F401
    except ImportError as error:
        raise RoutingUnavailable(
            "routing requires the optional dependency 'numpy'; "
            "install kicad-scene[routing]"
        ) from error
    if prefer == "python":
        return RoutingKernel("python", diagnostic="Python fallback requested")
    candidates = []
    if path is not None:
        candidates.append(Path(path))
    environment = os.environ.get("KICAD_SCENE_ROUTING_KERNEL")
    if environment:
        candidates.append(Path(environment))
    if PACKAGE.is_dir():
        candidates.extend(sorted(PACKAGE.glob("corridor.*")))
    diagnostics = []
    for candidate in candidates:
        if not candidate.is_file():
            diagnostics.append(f"kernel not found: {candidate}")
            continue
        try:
            return RoutingKernel("native", _load_ctypes(candidate), candidate)
        except (OSError, AttributeError, RoutingUnavailable) as error:
            diagnostics.append(f"could not load {candidate}: {error}")
    built, build_diagnostic = _build()
    if built is not None:
        try:
            return RoutingKernel("native", _load_ctypes(built), built)
        except (OSError, AttributeError, RoutingUnavailable) as error:
            diagnostics.append(f"could not load built kernel {built}: {error}")
    elif build_diagnostic:
        diagnostics.append(build_diagnostic)
    if prefer == "native":
        raise RoutingUnavailable("; ".join(diagnostics) or "native routing kernel unavailable")
    return RoutingKernel(
        "python",
        diagnostic="; ".join(diagnostics) or "native routing kernel unavailable",
    )


def kernel_info(kernel: RoutingKernel | None = None, **kwargs) -> dict:
    try:
        resolved = kernel or load_kernel(**kwargs)
    except RoutingUnavailable as error:
        return {
            "status": "unavailable",
            "backend": None,
            "reason": str(error),
            "python_fallback": False,
        }
    try:
        import numpy

        numpy_version = numpy.__version__
    except ImportError:
        numpy_version = None
    return {
        "status": "available",
        "backend": resolved.backend,
        "compiled": resolved.compiled,
        "path": str(resolved.path) if resolved.path else None,
        "diagnostic": resolved.diagnostic,
        "python_fallback": not resolved.compiled,
        "numpy": numpy_version,
        "platform": platform.platform(),
    }
