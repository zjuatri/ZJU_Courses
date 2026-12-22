"""第九章：半开区间扫描线与 Clipper 开放线裁剪。"""
import math

import pyclipper as pc
from shapely.affinity import rotate

from ClipperAdaptor import ClipperAdaptor, rings


def rows_for(region, spacing, phase=0):
    if spacing <= 0:
        raise ValueError("填充间距必须为正")
    if region.is_empty:
        return []
    _, bottom, _, top = region.bounds
    start = math.ceil((bottom + 1e-8 - phase) / spacing)
    stop = math.ceil((top - 1e-8 - phase) / spacing)
    return [i * spacing + phase for i in range(start, stop)]


def scan_rows(region, rows):
    edges = [(a, b) for ring in rings(region) for a, b in zip(ring, ring[1:])]
    for y in rows:
        crossings = sorted(a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
                           for a, b in edges if (a[1] > y) != (b[1] > y))
        yield [(x0, x1, y) for x0, x1 in zip(crossings[::2], crossings[1::2])
               if x1 - x0 > 1e-8]


def clip_rows(region, rows):
    if not rows or region.is_empty:
        return []
    adapter, engine = ClipperAdaptor(), pc.Pyclipper()
    left, _, right, _ = region.bounds
    paths = adapter.closed_paths(region)
    if not paths:
        return [[] for _ in rows]
    engine.AddPaths(paths, pc.PT_CLIP, True)
    engine.AddPaths([adapter.encode([(left - 1, y), (right + 1, y)]) for y in rows],
                    pc.PT_SUBJECT, False)
    result = engine.Execute2(pc.CT_INTERSECTION, pc.PFT_NONZERO, pc.PFT_NONZERO)
    items = {}
    for path in pc.OpenPathsFromPolyTree(result):
        points = adapter.decode(path)
        xs = [x for x, _ in points]
        if max(xs) - min(xs) > 1e-8:
            items.setdefault(round(points[0][1] * adapter.scale), []).append((min(xs), max(xs)))
    return [[(a, b, y) for a, b in sorted(items.get(round(y * adapter.scale), []))] for y in rows]


def rotate_points(points, angle):
    a = math.radians(angle)
    c, s = math.cos(a), math.sin(a)
    return [(x * c - y * s, x * s + y * c) for x, y in points]


def hatches(region, spacing, angle, method="scan", phase=0):
    rotated = rotate(region, -angle, origin=(0, 0))
    rows = rows_for(rotated, spacing, phase)
    batches = clip_rows(rotated, rows) if method == "clip" else scan_rows(rotated, rows)
    return [rotate_points([(a, z), (b, z)], angle) for row in batches for a, b, z in row]
