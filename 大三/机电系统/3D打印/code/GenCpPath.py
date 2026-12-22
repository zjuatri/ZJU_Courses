"""第八章：连续偏置与最近点连接。"""
import math
from time import perf_counter

from shapely import LineString, Point
from shapely.ops import nearest_points

from ClipperAdaptor import ClipperAdaptor, region_from_contours, rings


def _opened_at(ring, point):
    line = LineString(ring)
    target = (point.x, point.y)
    for i, (a, b) in enumerate(zip(ring, ring[1:])):
        if LineString([a, b]).distance(point) <= 1e-8:
            chain = [target, *ring[i + 1:-1], *ring[:i + 1], target]
            return [p for j, p in enumerate(chain) if j == 0 or p != chain[j - 1]]
    return [*ring[:-1], ring[0]] if line.length else []


def _open_existing_path(path, point):
    target = (point.x, point.y)
    for index, (a, b) in enumerate(zip(path, path[1:])):
        if LineString([a, b]).distance(point) <= 1e-8:
            left = path[:index + 1]
            if left[-1] != target:
                left.append(target)
            right = path[index + 1:]
            if right and right[0] == target:
                right = right[1:]
            return left, right
    return path, []


def shell_paths(region, spacing, count, join="square", link=True):
    if spacing <= 0 or count < 0:
        raise ValueError("轮廓间距须为正数，圈数不能为负")
    adapter = ClipperAdaptor()
    offsets, paths, levels = [], [], []
    for index in range(count):
        current = adapter.offset_region(region, -(index + 0.5) * spacing, join)
        if current.is_empty:
            break
        current_rings = list(rings(current))
        active = []
        for ring in current_rings:
            offsets.append(ring)
            line = LineString(ring)
            chosen = min(levels, key=lambda item: item[0].distance(line), default=None)
            attached = None
            if link and chosen:
                parent_line, parent_id = chosen
                p, q = nearest_points(parent_line, line)
                connector = LineString([p, q])
                if connector.length <= spacing * 3 and region.buffer(1e-7).covers(connector):
                    left, right = _open_existing_path(paths[parent_id], p)
                    paths[parent_id] = left + _opened_at(ring, q) + [(p.x, p.y)] + right
                    attached = parent_id
            if attached is None:
                attached = len(paths)
                paths.append(ring)
            active.append((line, attached))
        levels = active
    return offsets, paths


class GenCpPath:
    def __init__(self, boundaries, interval, shellThk):
        self.boundaries = list(boundaries)
        self.interval, self.shellThk = interval, shellThk
        self.region = region_from_contours(self.boundaries)
        self.offset()

    def offset(self):
        start = perf_counter()
        count = math.ceil(self.shellThk / self.interval) if self.interval > 0 else -1
        self.offsets, self.paths = shell_paths(self.region, self.interval, count)
        self.seconds = perf_counter() - start
        return self.offsets

    def linkLocalOffsets(self):
        return self.paths

    def linkToParent(self, child):
        line = LineString(child)
        return min(self.paths, key=lambda path: LineString(path).distance(line), default=None)


def genCpPath(boundaries, interval, shellThk):
    engine = GenCpPath(boundaries, interval, shellThk)
    adapter = ClipperAdaptor()
    z = engine.boundaries[0].startPoint().z if engine.boundaries else 0
    return [adapter.toPoly(adapter.encode(path), z, closed=False) for path in engine.paths]
