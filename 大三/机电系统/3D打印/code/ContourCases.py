"""可复现的线段样例及轮廓真值，供网页和实验共用。"""

from dataclasses import dataclass
from math import cos, pi, sin
from random import Random

from ContourGeometry import Edge, Path


@dataclass
class ContourCase:
    label: str
    segments: list[Edge]
    truth: list[Path]
    tolerance: float
    true_repairs: list[Edge]


def ring(*points):
    return tuple(points) + points[:1]


def edges_of(path):
    return list(zip(path, path[1:]))


def shuffled(edges, seed):
    rng = Random(seed)
    mixed = [(b, a) if rng.random() < 0.5 else (a, b) for a, b in edges]
    rng.shuffle(mixed)
    return mixed


def _course():
    # 按课件示意图描出三个轮廓，共 6 + 5 + 5 条边。
    truth = [
        ring((0, 6), (3, 9), (8, 7.4), (7.6, 1), (3, 1), (3.3, 3.3)),
        ring((9.7, 6.5), (10.2, 8.7), (16.3, 8.3), (13.9, 5.2), (12.1, 6.5)),
        ring((9.4, 4.2), (14.9, 4.5), (16.6, 3.3), (15.5, 1.1), (10.7, 1.4)),
    ]
    return ContourCase("课件的三个轮廓", shuffled(
        [edge for path in truth for edge in edges_of(path)], 16,
    ), truth, 0, [])


def _neighbor(spacing, label, gap_width=0.12, noise=None):
    gaps = [((-gap_width / 2, y), (gap_width / 2, y)) for y in (0, spacing)]
    lower = ring((0, 0), (-1, 0), (-1, -0.8), (1, -0.8), (1, 0))
    upper = ring((0, spacing), (-1, spacing), (-1, spacing + 0.8),
                 (1, spacing + 0.8), (1, spacing))
    truth = [lower, upper]
    edges = []
    if noise is not None:
        gaps = [tuple((x + noise.uniform(-0.004, 0.004), y + noise.uniform(-0.004, 0.004))
                      for x, y in pair) for pair in gaps]
    for path, (left, right) in zip(truth, gaps):
        edges.extend(edges_of((left, *path[1:-1], right)))
    return ContourCase(label, shuffled(edges, 3), truth, 0.2, gaps)


def _noisy_hole():
    outer = ring((0, 0), (6, 0), (6, 4), (0, 4))
    # 内孔距外边界很近，且包含一个尖角。
    inner = ring((0.19, 1), (1.8, 1.2), (0.22, 2.8))
    truth = [outer, inner]
    segments = [edge for path in truth for edge in edges_of(path)]
    first = ((0.020, 0.005), (6, 0))
    second = ((0, 4), (-0.020, -0.005))
    corner = ((0.205, 1.003), (1.8, 1.2))
    segments[0], segments[3], segments[4] = first, second, corner
    segments.extend([first[::-1], ((3, 2), (3, 2))])
    return ContourCase("带噪声的窄间距内孔", shuffled(segments, 23), truth, 0.08,
                       [(first[0], second[1]), (corner[0], inner[0])])


def _crossing():
    frame = ring((0, 0), (2, 0), (2, 2), (0, 2))
    segments = edges_of(frame) + [((0, 0), (2, 2)), ((0, 1), (-0.5, 1))]
    return ContourCase("方框、对角线与 T 形支线", shuffled(segments, 5), [frame], 0, [])


CASES = {
    "course": _course,
    "near": lambda: _neighbor(0.105, "紧邻双环的小缝"),
    "ambiguous": lambda: _neighbor(0.060, "证据不足的紧邻双环"),
    "hole": _noisy_hole,
    "crossing": _crossing,
}


def circles(count, points_per_ring, seed=721):
    truth = [ring(*((5 * n + cos(2 * pi * i / points_per_ring),
                    sin(2 * pi * i / points_per_ring)) for i in range(points_per_ring)))
             for n in range(count)]
    segments = [edge for path in truth for edge in edges_of(path)]
    return ContourCase("圆环规模实验", shuffled(segments, seed), truth, 0, [])


def dense_endpoints(count=256):
    segments = [((i / (count * 10), 0), (i, 2)) for i in range(count)]
    return ContourCase("密集端点的候选上限", shuffled(segments, 82), [], 0.2, [])


def neighbor_trials(count=24, seed=20261222):
    rng = Random(seed)
    for index in range(count):
        spacing = rng.uniform(0.025, 0.18)
        gap_width = rng.uniform(0.08, 0.17)
        yield _neighbor(spacing, f"紧邻随机试验 {index + 1:02d}", gap_width, rng)
