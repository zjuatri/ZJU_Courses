"""第八章：整数坐标适配、布尔运算和偏置。"""

import pyclipper as pc
from shapely import Polygon, make_valid, union_all
from shapely.geometry.polygon import orient

from Polyline import Polyline

JOINS = {"round": pc.JT_ROUND, "square": pc.JT_SQUARE, "miter": pc.JT_MITER}
OPS = {"intersection": pc.CT_INTERSECTION, "union": pc.CT_UNION,
       "difference": pc.CT_DIFFERENCE, "xor": pc.CT_XOR}


def polygons(geometry):
    if geometry.is_empty:
        return
    if geometry.geom_type == "Polygon":
        yield orient(geometry, sign=1.0)
    elif hasattr(geometry, "geoms"):
        for part in geometry.geoms:
            yield from polygons(part)


def rings(geometry):
    for polygon in polygons(geometry):
        yield list(polygon.exterior.coords)
        yield from (list(hole.coords) for hole in polygon.interiors)


def region_from_rings(boundaries):
    """按嵌套深度构造区域，保留孔洞与岛。"""
    candidates = [Polygon(ring) for ring in boundaries if len(ring) >= 3]
    result = Polygon()
    for candidate in sorted(candidates, key=lambda item: item.area, reverse=True):
        if not candidate.is_empty:
            result = result.symmetric_difference(make_valid(candidate))
    return union_all(list(polygons(result)))


def region_from_contours(contours):
    return region_from_rings([[(p.x, p.y) for p in poly.points] for poly in contours])


class ClipperAdaptor:
    def __init__(self, digites=7):
        self.scale = 10 ** digites

    def encode(self, points):
        path = [(round(x * self.scale), round(y * self.scale)) for x, y in points]
        return [p for i, p in enumerate(path) if i == 0 or p != path[i - 1]]

    def decode(self, path):
        return [(x / self.scale, y / self.scale) for x, y in path]

    def closed_paths(self, region):
        """丢弃整数化后坍缩为点或线的亚精度碎片。"""
        paths = []
        for ring in rings(region):
            path = self.encode(ring)
            if len(path) > 1 and path[0] == path[-1]:
                path.pop()
            if len(set(path)) < 3:
                continue
            twice_area = sum(a[0] * b[1] - a[1] * b[0]
                             for a, b in zip(path, path[1:] + path[:1]))
            if twice_area:
                paths.append(path)
        return paths

    def toPath(self, poly):
        return self.encode((p.x, p.y) for p in poly.points)

    def toPoly(self, path, z=0, closed=True):
        coordinates = self.decode(path)
        poly = Polyline()
        if closed and coordinates and coordinates[0] != coordinates[-1]:
            coordinates.append(coordinates[0])
        for x, y in coordinates:
            poly.addTuple((x, y, z))
        return poly

    def toPaths(self, polys):
        return [self.toPath(poly) for poly in polys]

    def toPolys(self, paths, z=0, closed=True):
        return [self.toPoly(path, z, closed) for path in paths]

    def boolean(self, subject, clip, operation):
        source_paths, clip_paths = self.closed_paths(subject), self.closed_paths(clip)
        if not source_paths or not clip_paths:
            if operation == "intersection":
                return Polygon()
            if operation == "difference":
                return subject if source_paths else Polygon()
            return subject if source_paths else clip if clip_paths else Polygon()
        engine = pc.Pyclipper()
        engine.AddPaths(source_paths, pc.PT_SUBJECT, True)
        engine.AddPaths(clip_paths, pc.PT_CLIP, True)
        paths = engine.Execute(OPS[operation], pc.PFT_NONZERO, pc.PFT_NONZERO)
        return region_from_rings([self.decode(path) for path in paths])

    def offset_region(self, region, delta, join="square"):
        if region.is_empty or delta == 0:
            return region
        paths = self.closed_paths(region)
        if not paths:
            return Polygon()
        engine = pc.PyclipperOffset(2.0, self.scale * 0.015)
        style = JOINS[join] if isinstance(join, str) else join
        engine.AddPaths(paths, style, pc.ET_CLOSEDPOLYGON)
        return region_from_rings([self.decode(path) for path in engine.Execute(delta * self.scale)])

    def offset(self, polys, delta, jt=pc.JT_SQUARE):
        polys = list(polys)
        z = polys[0].startPoint().z if polys else 0
        shape = self.offset_region(region_from_contours(polys), delta, jt)
        return self.toPolys([self.encode(ring) for ring in rings(shape)], z)
