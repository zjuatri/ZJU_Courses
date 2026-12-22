"""二维线段、轮廓及诊断的共同表示。"""

from dataclasses import dataclass, field
from math import isfinite

from shapely import STRtree, get_parts, node, polygonize_full
from shapely.geometry import MultiLineString

Point = tuple[float, float]
Edge = tuple[Point, Point]
Path = tuple[Point, ...]


@dataclass(frozen=True)
class EndpointIssue:
    point: Point
    reason: str
    candidates: int = 0
    segment: int | None = None


@dataclass
class ContourResult:
    rings: list[Path] = field(default_factory=list)
    open_paths: list[Path] = field(default_factory=list)
    invalid_paths: list[Path] = field(default_factory=list)
    repairs: list[Edge] = field(default_factory=list)
    issues: list[EndpointIssue] = field(default_factory=list)
    duplicates: int = 0
    zero_length: int = 0
    candidate_count: int = 0
    faces: int | None = None


def clean_edges(segments, result, source_indices=None):
    edges = {}
    for number, segment in enumerate(segments, 1):
        if len(segment) != 2 or any(len(point) != 2 for point in segment):
            raise ValueError("每条线段需要两个二维端点")
        first, second = (tuple(float(value) for value in point) for point in segment)
        if not all(isfinite(value) for point in (first, second) for value in point):
            raise ValueError("线段端点坐标必须为有限实数")
        if first == second:
            result.zero_length += 1
            continue
        edge = (first, second) if first < second else (second, first)
        if edge in edges:
            result.duplicates += 1
        else:
            edges[edge] = number
    ordered = sorted(edges)
    if source_indices is not None:
        source_indices.extend(edges[edge] for edge in ordered)
    return ordered


def canonical_ring(points):
    ring = tuple(points[:-1])
    first = min(range(len(ring)), key=ring.__getitem__)
    forward = ring[first:] + ring[:first]
    backward = (forward[0],) + forward[:0:-1]
    ordered = min(forward, backward)
    return ordered + ordered[:1]


def intersecting_paths(boundaries, closed, repaired):
    """检测闭环边界相交。优先保留没有经过吸附的闭环。"""
    tree = STRtree(boundaries)
    rejected = set()
    for left, boundary in enumerate(boundaries):
        if not closed[left]:
            continue
        for right in tree.query(boundary, predicate="intersects"):
            if left == right or (closed[right] and right < left):
                continue
            if not closed[right]:
                if repaired[left]:
                    rejected.add(left)
            elif repaired[left] == repaired[right]:
                rejected.update((left, int(right)))
            else:
                rejected.add(left if repaired[left] else int(right))
    return rejected


def polygonize_segments(segments):
    """切分所有精确交点和共线重叠，再提取平面排列的有界面。"""
    result = ContourResult(faces=0)
    edges = clean_edges(segments, result)
    if not edges:
        return result

    split = node(MultiLineString(edges))
    polygons, cuts, dangles, invalid = polygonize_full(get_parts(split))
    rings = set()
    for polygon in polygons.geoms:
        result.faces += 1
        for boundary in (polygon.exterior, *polygon.interiors):
            rings.add(canonical_ring(tuple(boundary.coords)))

    result.rings = sorted(rings)
    result.open_paths = [tuple(line.coords) for line in (*cuts.geoms, *dangles.geoms)]
    result.invalid_paths = [tuple(line.coords) for line in invalid.geoms]
    return result
