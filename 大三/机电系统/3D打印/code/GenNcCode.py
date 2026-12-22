"""第十一章：组织五类路径并生成供软件验证的 G-code。"""
from dataclasses import dataclass
import math

PATH_TYPES = ("shell", "solid", "sparse", "support_shell", "support_fill")


@dataclass(frozen=True)
class PrintParams:
    layer: float = 1.0
    width: float = 0.45
    shells: int = 2
    solid_layers: int = 3
    density: float = 0.22
    angle: float = 45
    join: str = "square"
    hatch: str = "scan"
    slice_method: str = "sweep"
    link_method: str = "dlook"
    support: bool = True
    support_grid: float = 3
    support_angle: float = 60
    support_gap: float = 0.4
    support_density: float = 0.2
    support_style: str = "cross"
    filament: float = 1.75
    travel_speed: int = 3600
    print_speed: int = 1500


def pathToCode(points, z, params, shift):
    x0, y0, z0 = shift
    def quantized(point):
        return round(point[0] + x0, 5), round(point[1] + y0, 5)
    x, y = quantized(points[0])
    yield f"G0 X{x:.5f} Y{y:.5f} Z{z + z0:.5f} F{params.travel_speed}"
    ratio = params.layer * params.width / (math.pi * (params.filament / 2) ** 2)
    previous = (x, y)
    for point in points[1:]:
        endpoint = quantized(point)
        length = math.dist(previous, endpoint)
        if length <= 1e-6:
            continue
        x, y = endpoint
        extrusion = max(1e-9, length * ratio)
        yield f"G1 X{x:.5f} Y{y:.5f} E{extrusion:.9f} F{params.print_speed}"
        previous = endpoint


def genNcCode(zs, layers, params, bounds):
    x_min, _, y_min, _, z_min, _ = bounds
    shift = (5 - x_min, 5 - y_min, -z_min)
    code = ["; CAM path planning - software verification", "G21", "G90", "M83"]
    for index, (z, categories) in enumerate(zip(zs, layers)):
        code.append(f";LAYER:{index}")
        code.append(f"G0 Z{z + shift[2]:.5f} F{params.travel_speed}")
        for category in PATH_TYPES:
            code.append(f";TYPE:{category}")
            for points in categories.get(category, []):
                if len(points) >= 2:
                    code.extend(pathToCode(points, z, params, shift))
    code.extend(["M400", ";END"])
    return "\n".join(code) + "\n", shift
