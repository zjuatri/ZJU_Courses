"""用空间邻域、一对一配对和闭环几何检查拼接线段。"""

from math import isfinite

import numpy as np
from scipy.spatial import cKDTree
from shapely import LineString, Polygon

from ContourGeometry import (
    ContourResult, EndpointIssue, canonical_ring, clean_edges, intersecting_paths,
)

DEFAULT_TOLERANCE = 0.05
DEFAULT_DIRECTION_WEIGHT = 0.65
DEFAULT_MARGIN = 0.20
NEIGHBOR_LIMIT = 16
QUERY_BATCH = 4096


def _exact_pairs(points):
    count = len(points)
    tree = cKDTree(points)
    pairs = np.full(count, -1, dtype=int)
    branches = np.zeros(count, dtype=bool)
    for start in range(0, count, QUERY_BATCH):
        stop = min(start + QUERY_BATCH, count)
        _, near = tree.query(points[start:stop], k=min(3, count))
        same = (points[near] == points[start:stop, None]).all(axis=2)
        multiplicity = same.sum(axis=1)
        rows = np.arange(start, stop)
        branches[rows] = multiplicity >= 3
        exact = multiplicity == 2
        partners = np.where(near[:, 0] == rows, near[:, 1], near[:, 0])
        pairs[rows[exact]] = partners[exact]
    return pairs, branches


def _rank_candidates(points, available, tolerance, direction_weight):
    targets = points[available]
    outside = targets - points[available ^ 1]
    outside /= np.hypot(outside[:, 0], outside[:, 1])[:, None]
    tree = cKDTree(targets)
    best = np.full(len(targets), -1, dtype=int)
    gap = np.full(len(targets), np.inf)
    counts = np.zeros(len(targets), dtype=int)
    width = NEIGHBOR_LIMIT + 3
    for start in range(0, len(targets), QUERY_BATCH):
        stop = min(start + QUERY_BATCH, len(targets))
        distances, near = tree.query(
            targets[start:stop], k=width, distance_upper_bound=np.nextafter(tolerance, np.inf),
        )
        for row, index in enumerate(range(start, stop)):
            valid = (distances[row] <= tolerance) & (near[row] < len(targets))
            neighbors = near[row, valid]
            other_edge = available[neighbors] // 2 != available[index] // 2
            neighbors = neighbors[other_edge]
            counts[index] = len(neighbors)
            if not 0 < len(neighbors) <= NEIGHBOR_LIMIT:
                continue

            distance = distances[row, valid][other_edge]
            # 缝隙两端的出射方向都应大致朝向对端。转角只参与评分。
            bridge = targets[neighbors] - targets[index]
            norm = np.hypot(bridge[:, 0], bridge[:, 1])
            unit = bridge / norm[:, None]
            alignment = ((outside[index] * unit).sum(axis=1)
                         - (outside[neighbors] * unit).sum(axis=1))
            cost = distance / tolerance + direction_weight * (2 - alignment) / 4
            order = np.lexsort((neighbors, cost))
            best[index] = neighbors[order[0]]
            if len(order) >= 2:
                gap[index] = cost[order[1]] - cost[order[0]]
    return best, gap, counts


def _repair_pairs(points, pairs, branches, issue, tolerance, direction_weight, margin):
    available = np.flatnonzero((pairs < 0) & ~branches)
    for index in np.flatnonzero(branches):
        issue(index, "分叉")
    if tolerance == 0 or len(available) < 2:
        for index in available:
            issue(index, "开口")
        return 0

    best, gap, counts = _rank_candidates(points, available, tolerance, direction_weight)
    # 超密区域只报告已枚举的候选下界。
    for index, target in enumerate(best):
        left = available[index]
        if target >= 0 and best[target] == index and min(gap[index], gap[target]) >= margin:
            pairs[left] = available[target]
            continue
        count = int(counts[index])
        reason = "候选过密" if count > NEIGHBOR_LIMIT else ("连接歧义" if count else "开口")
        issue(left, reason, count)
    return int(counts.sum())


def _trace(points, pairs):
    """交替走原线段和配对边。每条原线段只访问一次。"""
    coordinates = points.copy()
    paired = np.flatnonzero(pairs >= 0)
    changed = paired[(points[paired] != points[pairs[paired]]).any(axis=1)]
    moved_ends = np.zeros(len(points), dtype=bool)
    moved_ends[changed] = True
    coordinates[changed] = points[changed] * 0.5 + points[pairs[changed]] * 0.5
    remaining = np.ones(len(points) // 2, dtype=bool)
    starts = np.concatenate((np.flatnonzero(pairs < 0), np.arange(0, len(points), 2)))
    for start in starts:
        if not remaining[start // 2]:
            continue
        path = [tuple(coordinates[start])]
        moved = []
        enter = start
        while True:
            remaining[enter // 2] = False
            exit_end = enter ^ 1
            path.append(tuple(coordinates[exit_end]))
            next_enter = pairs[exit_end]
            if next_enter < 0:
                break
            if moved_ends[exit_end]:
                moved.append(int(min(exit_end, next_enter)))
            if next_enter == start:
                break
            enter = next_enter
        yield tuple(path), next_enter == start, moved, start


def _reject_paths(trails):
    invalid, boundaries, candidates = set(), [], []
    for index, (path, closed, moved, _) in enumerate(trails):
        if any(a == b for a, b in zip(path, path[1:])):
            invalid.add(index)
            continue
        if closed:
            polygon = Polygon(path) if len(path) >= 4 else None
            if polygon is None or not polygon.is_valid or not polygon.area > 0:
                invalid.add(index)
                continue
        boundary = LineString(path)
        if moved and not boundary.is_simple:
            invalid.add(index)
            continue
        boundaries.append(boundary)
        candidates.append(index)
    closed_flags = [trails[i][1] for i in candidates]
    repaired_flags = [bool(trails[i][2]) for i in candidates]
    invalid.update(candidates[i] for i in intersecting_paths(boundaries, closed_flags, repaired_flags))
    return invalid


def link_segments_spatial(segments, tolerance=DEFAULT_TOLERANCE,
                          direction_weight=DEFAULT_DIRECTION_WEIGHT, margin=DEFAULT_MARGIN):
    """返回闭环、开链、实际修补及歧义位置。坐标和容差用相同单位。"""
    if not all(isfinite(value) and value >= 0 for value in (tolerance, direction_weight, margin)):
        raise ValueError("容差、方向权重和歧义阈值必须是非负有限数")

    result = ContourResult()
    sources = []
    edges = clean_edges(segments, result, sources)
    if not edges:
        return result

    points = np.asarray(edges).reshape(-1, 2)

    def issue(endpoint, reason, candidates=0):
        result.issues.append(EndpointIssue(tuple(points[endpoint]), reason, candidates,
                                           sources[endpoint // 2]))

    pairs, branches = _exact_pairs(points)
    result.candidate_count = _repair_pairs(points, pairs, branches, issue,
                                           tolerance, direction_weight, margin)
    trails = list(_trace(points, pairs))
    rejected = _reject_paths(trails)
    for index in rejected:
        _, _, moved, _ = trails[index]
        for left in moved:
            right = pairs[left]
            pairs[left] = pairs[right] = -1
            issue(left, "修补未通过几何检查")
            issue(right, "修补未通过几何检查")

    if any(trails[index][2] for index in rejected):
        # 撤销被拒绝分量的吸附后，重建原始开链。
        trails = list(_trace(points, pairs))
        rejected = _reject_paths(trails)
    for index, (path, closed, moved, first_end) in enumerate(trails):
        if index in rejected:
            result.invalid_paths.append(path)
            issue(first_end, "几何无效")
            continue
        if closed:
            result.rings.append(canonical_ring(path))
        else:
            result.open_paths.append(path)
        result.repairs.extend((tuple(points[left]), tuple(points[pairs[left]])) for left in moved)

    result.rings.sort()
    result.issues.sort(key=lambda issue: (issue.point, issue.reason))
    return result
