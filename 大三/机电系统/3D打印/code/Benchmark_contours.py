"""可复现实验。计时包括算法内部清理和索引，排除读盘、求交、绘图与评分。"""

from argparse import ArgumentParser
import csv
from functools import partial
from pathlib import Path
import platform
from statistics import median
from time import perf_counter
import tracemalloc

import numpy
import scipy
import shapely
from shapely import Polygon

from ContourCases import CASES, ContourCase, circles, dense_endpoints, neighbor_trials, shuffled
from ContourCompare import from_course_segments, legacy_result, to_course_segments
from ContourGeometry import canonical_ring, polygonize_segments
from GeomAlgo import intersectTriangleZPlane
from LinkSegs_spatial import link_segments_spatial
from StlModel import StlModel

PROJECT = Path(__file__).resolve().parents[1]
METHOD_NAMES = {
    "dorder": "字典排序", "dlook": "字典查询", "spatial": "约束端点配对", "faces": "平面成面",
    "distance": "仅距离", "direction": "距离与方向",
}


def known_quality(result, truth, tolerance):
    reference = [Polygon(ring) for ring in truth]
    reference_vertices = [numpy.asarray(canonical_ring(ring)) for ring in truth]
    available = set(range(len(reference)))
    matched = unmatched = 0
    boundary_errors, area_errors = [], []
    for path in result.rings:
        actual = Polygon(path)
        if not actual.is_valid:
            unmatched += 1
            continue
        candidates = []
        vertices = numpy.asarray(canonical_ring(path))
        for index in sorted(available):
            expected = reference[index]
            if not actual.intersects(expected):
                continue
            overlap = actual.intersection(expected).area
            union = actual.area + expected.area - overlap
            if union > 0 and overlap / union >= 0.8:
                target = reference_vertices[index]
                error = float("inf")
                if vertices.shape == target.shape:
                    delta = vertices - target
                    error = float(numpy.hypot(delta[:, 0], delta[:, 1]).max())
                if error > max(1e-6, tolerance):
                    error = actual.boundary.hausdorff_distance(expected.boundary)
                if error <= max(1e-6, tolerance):
                    candidates.append((-overlap / union, error, index))
        if not candidates:
            unmatched += 1
            continue
        _, error, winner = min(candidates)
        available.remove(winner)
        matched += 1
        area_errors.append(abs(actual.area - reference[winner].area))
        boundary_errors.append(error)
    return {
        "真值环": len(truth), "正确闭环": matched, "未匹配闭环": unmatched,
        "最大边界偏差毫米": round(max(boundary_errors), 8) if boundary_errors else None,
        "最大面积偏差平方毫米": round(max(area_errors), 8) if area_errors else None,
    }


def stl_case(name, ratio):
    file = next(p for p in (PROJECT / "stl").rglob("*") if p.name.casefold() == name.casefold())
    model = StlModel().readStlFile(file)
    z = model.zMin + ratio * (model.zMax - model.zMin)
    segments = [edge for triangle in model.triangles
                if (edge := intersectTriangleZPlane(triangle, z)) is not None]
    return ContourCase(f"{name} 高度比例 {ratio:.3f}", shuffled(from_course_segments(segments), 721),
                       [], 0.05, [])


def operations(case):
    input_edges, tolerance = case.segments, case.tolerance
    course = to_course_segments(input_edges)
    return {
        "dorder": partial(legacy_result, course, "dorder"),
        "dlook": partial(legacy_result, course, "dlook"),
        "spatial": partial(link_segments_spatial, input_edges, tolerance),
        "faces": partial(polygonize_segments, input_edges),
        "distance": partial(link_segments_spatial, input_edges, tolerance, 0, 0),
        "direction": partial(link_segments_spatial, input_edges, tolerance, 0.65, 0),
    }


def measure(compute, repeats, memory):
    result = compute()  # 预热并保留一次结果供评分。
    durations = []
    for _ in range(repeats):
        start = perf_counter()
        compute()
        durations.append(perf_counter() - start)
    peak = None
    if memory:
        tracemalloc.start()
        try:
            compute()
            peak = round(tracemalloc.get_traced_memory()[1] / (1024 * 1024), 4)
        finally:
            tracemalloc.stop()
    return result, round(median(durations) * 1000, 5), peak


def row(case, method, result, milliseconds, peak):
    measured_repairs = {tuple(sorted(edge)) for edge in result.repairs}
    true_repairs = {tuple(sorted(edge)) for edge in case.true_repairs}
    moves = [((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5 / 2
             for a, b in result.repairs]
    truth = known_quality(result, case.truth, case.tolerance) if case.truth else {}
    return {
        "样例": case.label, "线段数": len(case.segments), "容差毫米": case.tolerance,
        "方法": METHOD_NAMES[method], "中位耗时毫秒": milliseconds, "跟踪峰值MiB": peak,
        "闭环数": len(result.rings), "开链数": len(result.open_paths),
        "无效链数": len(result.invalid_paths), "有界面数": result.faces,
        "修补数": len(result.repairs),
        "错误修补数": len(measured_repairs - true_repairs) if case.truth else None,
        "异常端点数": len(result.issues), "已枚举有向候选数": result.candidate_count,
        "最大单端位移毫米": round(max(moves, default=0), 8),
        **{key: truth.get(key) for key in ("真值环", "正确闭环", "未匹配闭环",
                                         "最大边界偏差毫米", "最大面积偏差平方毫米")},
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--输出", type=Path, required=True, metavar="CSV")
    parser.add_argument("--重复", type=int, default=5, metavar="次数")
    parser.add_argument("--快速", action="store_true", help="省略规模实验和真实 STL")
    args = parser.parse_args()
    if args.重复 < 1:
        parser.error("重复次数至少为 1")

    suites = [(build(), ("dorder", "dlook", "spatial", "faces", "distance", "direction")
               if key in {"near", "ambiguous", "hole"} else ("dorder", "dlook", "spatial", "faces"))
              for key, build in CASES.items()]
    if not args.快速:
        suite_methods = ("dorder", "dlook", "spatial", "faces")
        suites.extend((case, ("distance", "direction", "spatial")) for case in neighbor_trials())
        suites.extend((circles(10, count), suite_methods) for count in (100, 1000, 5000))
        suites.append((dense_endpoints(), ("spatial",)))
        suites.extend((stl_case(name, ratio), suite_methods) for name, ratio in (
            ("cube-10mm.STL", 0.537), ("multiEnds.STL", 0.473), ("baymax.stl", 0.514),
        ))
    rows = []
    print(f"环境 {platform.platform()} · Python {platform.python_version()} · "
          f"NumPy {numpy.__version__} · SciPy {scipy.__version__} · Shapely {shapely.__version__}")
    for case, methods in suites:
        run = operations(case)
        for method in methods:
            tested = measure(run[method], args.重复, memory=len(case.segments) >= 256 or not case.truth)
            rows.append(row(case, method, *tested))
            print(f"{case.label} · {len(case.segments):,} 条 · {METHOD_NAMES[method]} · {tested[1]:.3f} ms",
                  flush=True)

    args.输出.parent.mkdir(parents=True, exist_ok=True)
    with args.输出.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(f"已保存 {len(rows)} 行到 {args.输出}")


if __name__ == "__main__":
    main()
