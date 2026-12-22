"""第九章：凹峰点分区、折返连接和方向优化。"""
import math

from shapely import LineString, box
from shapely.affinity import rotate

from ClipperAdaptor import polygons, rings
from GenHatch import clip_rows, rotate_points, rows_for, scan_rows


def concave_peaks(region):
    """处理尖点与水平凹峰平台，方向已统一为外逆内顺。"""
    heights = set()
    for ring in rings(region):
        vertices = ring[:-1]
        size = len(vertices)
        for i, (x, y) in enumerate(vertices):
            ax, ay = vertices[i - 1]
            bx, by = vertices[(i + 1) % size]
            cross = (x - ax) * (by - y) - (y - ay) * (bx - x)
            if cross >= -1e-9:
                continue
            left, right = i - 1, i + 1
            while left > i - size and abs(vertices[left % size][1] - y) <= 1e-9:
                left -= 1
            while right < i + size and abs(vertices[right % size][1] - y) <= 1e-9:
                right += 1
            if (vertices[left % size][1] - y) * (vertices[right % size][1] - y) > 1e-14:
                heights.add(round(y, 8))
    return sorted(heights)


def split_region(region):
    parts = []
    for component in polygons(region):
        left, bottom, right, top = component.bounds
        levels = [bottom, *(y for y in concave_peaks(component) if bottom + 1e-8 < y < top - 1e-8), top]
        for low, high in zip(levels, levels[1:]):
            parts.extend(polygons(component.intersection(box(left - 1, low, right + 1, high))))
    return parts


def _connected_rows(region, rows, spacing):
    paths, active = [], []
    check = region.buffer(2e-7)
    hatches = []
    for index, row in enumerate(rows):
        next_active, used = [], set()
        for a, b, y in row:
            points = [(a, y), (b, y)] if index % 2 == 0 else [(b, y), (a, y)]
            hatches.append(points)
            candidates = sorted((math.dist(paths[k][-1], points[0]), k) for k in active if k not in used)
            target = next((k for length, k in candidates if length <= spacing * 4 and
                           check.covers(LineString([paths[k][-1], points[0]]))), None)
            if target is None:
                target = len(paths)
                paths.append(points.copy())
            else:
                paths[target].extend(points)
                used.add(target)
            next_active.append(target)
        active = next_active
    return hatches, paths


def direction_paths(region, spacing, angle, method="scan", phase=0, partition=True):
    if region.is_empty:
        return [], [], []
    rotated = rotate(region, -angle, origin=(0, 0))
    parts = split_region(rotated) if partition else list(polygons(rotated))
    # 每条扫描线归属于一个半开高度区间，切分线上的填充线只输出一次。
    lines, paths = [], []
    for part in parts:
        heights = rows_for(part, spacing, phase)
        _, bottom, _, top = part.bounds
        shared = (bottom - phase) / spacing
        if abs(shared - round(shared)) < 1e-8 and bottom > rotated.bounds[1] + 1e-8:
            heights.insert(0, bottom + min(1e-6, (top - bottom) / 8))
        rows = clip_rows(part, heights) if method == "clip" else scan_rows(part, heights)
        batch, linked = _connected_rows(part, rows, spacing)
        lines.extend(rotate_points(points, angle) for points in batch)
        paths.extend(rotate_points(points, angle) for points in linked)
    return lines, paths, [rotate(part, angle, origin=(0, 0)) for part in parts]


def optimize_direction(region, spacing, angle, method="scan"):
    angles = set(range(0, 180, 10))
    angles.add(float(angle) % 180)
    # 试算顶点相邻边的临界方向与区间中点，比较实际折返路径的跳刀数。
    for ring in rings(region):
        step = max(1, (len(ring) - 1) // 100)
        for a, b in list(zip(ring, ring[1:]))[::step]:
            value = round(math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 180, 0)
            angles.add(value % 180)
    base = sorted(angles)
    angles.update(round((a + b) / 2, 2) % 180 for a, b in zip(base, base[1:] + [base[0] + 180]))
    before = len(direction_paths(region, spacing, angle, method)[1])
    # 保留规则角度、当前值与均匀抽取的临界方向，控制交互计算时间。
    ordered = sorted(angles)
    limit = 54 if sum(len(ring) for ring in rings(region)) < 120 else 32
    sample = {ordered[round(i * (len(ordered) - 1) / limit)] for i in range(limit + 1)} | {angle % 180}
    scores = [(a, max(0, len(direction_paths(region, spacing, a, method)[1]) - 1)) for a in sorted(sample)]
    best = min(scores, key=lambda item: (item[1], abs(item[0] - angle % 180), item[0]))
    return {"before": max(0, before - 1), "after": best[1], "angle": best[0], "scores": scores}
