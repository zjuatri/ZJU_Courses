"""在同一批二维线段上运行课堂基线和开放选题方法。"""

from dataclasses import asdict
from time import perf_counter

import SliceAlgo
from ContourGeometry import ContourResult, polygonize_segments
from GeomBase import Point3D
from Layer import Layer
from LinkSegs_spatial import link_segments_spatial
from Segment import Segment

def from_course_segments(segments):
    return [((segment.A.x, segment.A.y), (segment.B.x, segment.B.y)) for segment in segments]


def to_course_segments(edges, z=0):
    return [Segment(Point3D(*a, z), Point3D(*b, z)) for a, b in edges]


def paths(polylines):
    return [tuple((p.x, p.y) for p in chain.points) for chain in polylines]


def legacy_result(segments, method, z=0):
    layer = Layer(z)
    layer.segments = segments
    SliceAlgo.buildLayerContours(layer, method)
    return ContourResult(rings=paths(layer.contours), open_paths=paths(layer.openContours))


def result_payload(result, seconds):
    return {
        "seconds": seconds, "closed": len(result.rings), "open": len(result.open_paths),
        "geometry": result.rings, "openGeometry": result.open_paths,
        "invalidGeometry": result.invalid_paths, "repairs": result.repairs,
        "issues": [asdict(issue) for issue in result.issues],
        "duplicates": result.duplicates, "zeroLength": result.zero_length,
        "faces": result.faces,
    }


def comparison_payload(edges, tolerance, course_segments=None, z=0, include_brutal=False):
    if course_segments is None:
        course_segments = to_course_segments(edges, z)
    jobs = {
        "dorder": lambda: legacy_result(course_segments, "dorder", z),
        "dlook": lambda: legacy_result(course_segments, "dlook", z),
        "spatial": lambda: link_segments_spatial(edges, tolerance),
        "faces": lambda: polygonize_segments(edges),
    }
    if include_brutal:
        jobs = {"brutal": lambda: legacy_result(course_segments, "brutal", z), **jobs}
    output = {}
    for method, compute in jobs.items():
        start = perf_counter()
        result = compute()
        output[method] = result_payload(result, perf_counter() - start)
    return output
