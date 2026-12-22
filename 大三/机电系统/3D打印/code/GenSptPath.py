"""第十章：全局相位对齐的同向和交替支撑路径。"""
from enum import Enum

from ClipperAdaptor import ClipperAdaptor, rings
from GenDpPath import direction_paths


class SptFillType(str, Enum):
    parallel = "parallel"
    cross = "cross"


def genSptPath(region, index, spacing, angle=0, fill_type=SptFillType.cross, width=0.4):
    if fill_type == SptFillType.cross:
        angle += (index % 2) * 90
    adapter = ClipperAdaptor()
    boundary = adapter.offset_region(region, -width / 2)
    interior = adapter.offset_region(region, -width)
    _, paths, _ = direction_paths(interior, spacing, angle, phase=0, partition=False)
    if not paths and not interior.is_empty:
        _, paths, _ = direction_paths(interior, spacing, angle, phase=spacing / 2, partition=False)
    return list(rings(boundary)), paths
