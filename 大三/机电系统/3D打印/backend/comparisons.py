"""对比评分项按需计算，不阻塞日常查看当前层。"""
from time import perf_counter

from shapely import Polygon, box

from ClipperAdaptor import ClipperAdaptor, rings
from ContourCompare import comparison_payload, from_course_segments, paths, result_payload
from ContourGeometry import ContourResult
from FindSptRegion import overhang_triangles
from GenDpPath import direction_paths, optimize_direction
from GeomAlgo import intersectTriangleZPlane
from LinkSegs_spatial import DEFAULT_TOLERANCE
from PrintPipeline import preview_mesh
from SupportOptimize import optimize_placement
from TopoSlicer import TModel, TopoSlicer

MESH_LIMIT = 18000


def compare_sections(plan, index):
    z = plan.zs[index]
    match_results, payload = {}, {}
    # 在同一层计时，三种筛选都包括为这一请求建立的索引。
    source = plan.model.triangles
    jobs = {
        "brutal": lambda: source,
        "sweep": lambda: [t for t in sorted(source, key=lambda t: t.zMinPnt().z)
                          if t.zMinPnt().z <= z + 1e-7 and t.zMaxPnt().z >= z - 1e-7],
        "match": lambda: _match_candidates(source, plan.zs, index),
    }
    for name, select in jobs.items():
        start = perf_counter()
        chosen = select()
        lines = [segment for t in chosen if (segment := intersectTriangleZPlane(t, z)) is not None]
        seconds = perf_counter() - start
        ends = [[(s.A.x, s.A.y), (s.B.x, s.B.y)] for s in lines]
        payload[name] = {"seconds": seconds, "count": len(lines), "geometry": ends}
        match_results[name] = sorted(tuple(sorted((round(x, 7), round(y, 7)) for x, y in path))
                                     for path in ends)
    return {"methods": payload, "equal": all(x == match_results["brutal"] for x in match_results.values())}


def _match_candidates(triangles, heights, index):
    from bisect import bisect_left, bisect_right
    return [t for t in triangles if bisect_left(heights, t.zMinPnt().z - 1e-7) <= index <
            bisect_right(heights, t.zMaxPnt().z + 1e-7)]


def compare_links(plan, index, tolerance=DEFAULT_TOLERANCE):
    source = plan.layers[index]
    segments = source.segments
    if plan.params.slice_method == "topo":
        segments = [segment for t in plan.model.triangles
                    if (segment := intersectTriangleZPlane(t, source.z)) is not None]
    edges = from_course_segments(segments)
    output = comparison_payload(edges, tolerance, segments, source.z, include_brutal=True)

    start = perf_counter()
    # 拓扑法使用原始三角面片，因此单独显示其耗时。
    faces = [t for t in plan.model.triangles
             if t.zMinPnt().z <= source.z + 1e-7 <= t.zMaxPnt().z + 2e-7]
    proxy = type("SectionMesh", (), {"triangles": faces})()
    slicer = TopoSlicer.__new__(TopoSlicer)
    layer = slicer.createLayerContours(source.z, TModel(proxy).faces)
    seconds = perf_counter() - start
    output["topo"] = result_payload(ContourResult(rings=paths(layer.contours),
                                                   open_paths=paths(layer.openContours)), seconds)
    output["segments"] = edges
    return output


def clipper_demo(operation, join):
    adapter = ClipperAdaptor()
    a, b = box(0, 0, 8, 6), box(4, 2, 12, 8)
    base = Polygon([(0, 0), (12, 0), (12, 10), (0, 10)],
                   [[(4, 3), (4, 7), (8, 7), (8, 3)]])
    result = adapter.boolean(a, b, operation)
    inner, outer = (adapter.offset_region(base, d, join) for d in (-0.75, 0.75))
    return {"a": list(rings(a)), "b": list(rings(b)), "result": list(rings(result)),
            "area": result.area, "base": list(rings(base)), "inset": list(rings(inner)),
            "outset": list(rings(outer))}


def compare_direction(plan, index):
    p = plan.params
    region = plan.regions[index]["inner"]
    spacing = p.width / p.density
    angle = p.angle + (index % 2) * 90
    if region.is_empty:
        return {"empty": True, "angle": p.angle, "before": 0, "after": 0, "scores": []}
    result = optimize_direction(region, spacing, angle, p.hatch)
    for name, method in (("scan", "scan"), ("clip", "clip"), ("optimized", p.hatch)):
        start = perf_counter()
        a = result["angle"] if name == "optimized" else angle
        lines, paths, parts = direction_paths(region, spacing, a, method)
        result[name] = {"geometry": paths, "hatch": lines, "seconds": perf_counter() - start,
                        "jumps": max(0, len(paths) - 1),
                        "parts": [ring for part in parts for ring in rings(part)]}
    return result


def compare_support(plan):
    p = plan.params
    result = optimize_placement(plan.triangles, p.support_grid, p.support_angle)
    result["surface"] = preview_mesh(result["surface"], MESH_LIMIT)
    result["columns"] = result["columns"][::max(1, len(result["columns"]) // 2500)]
    result["before_columns"] = result["before_columns"][::max(1, len(result["before_columns"]) // 2500)]
    return result


def support_preview(plan):
    columns = plan.support.columns if plan.support else []
    return {"columns": columns[::max(1, len(columns) // 2600)],
            "overhang": preview_mesh(overhang_triangles(plan.triangles, plan.params.support_angle), 5000)}
