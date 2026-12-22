"""第十一章：识别上下端面，沿连续实体传播密实区。"""
from shapely import Polygon

from ClipperAdaptor import ClipperAdaptor


def _faces(current, neighbor, inner, shell_width, overlap, clipper):
    unsupported = clipper.boolean(inner, neighbor, "difference")
    if unsupported.is_empty:
        return Polygon()
    exposed = clipper.boolean(current, neighbor, "difference")
    expanded = clipper.offset_region(exposed, shell_width + overlap, "round")
    return clipper.boolean(inner, expanded, "intersection")


def idEndLayers(regions, shell_width, solid_count, overlap=0):
    adapter, empty = ClipperAdaptor(), Polygon()
    interiors = [adapter.offset_region(region, -shell_width) for region in regions]
    bottom, top = [], []
    for i, region in enumerate(regions):
        previous = regions[i - 1] if i > 0 else empty
        following = regions[i + 1] if i + 1 < len(regions) else empty
        bottom.append(_faces(region, previous, interiors[i], shell_width, overlap, adapter))
        top.append(_faces(region, following, interiors[i], shell_width, overlap, adapter))
    layers = []
    for i, interior in enumerate(interiors):
        solid = empty
        for direction, surfaces in ((1, top), (-1, bottom)):
            continuous = interior
            for distance in range(solid_count):
                j = i + direction * distance
                if j < 0 or j >= len(regions) or continuous.is_empty:
                    break
                continuous = adapter.boolean(continuous, regions[j], "intersection")
                part = adapter.boolean(continuous, surfaces[j], "intersection")
                solid = adapter.boolean(solid, part, "union")
        sparse = adapter.boolean(interior, solid, "difference")
        layers.append({"inner": interior, "top": top[i], "bottom": bottom[i],
                       "solid": solid, "sparse": sparse})
    return layers
