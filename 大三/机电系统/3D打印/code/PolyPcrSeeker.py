"""第八章：轮廓的父子关系和深度。"""
from shapely import Polygon


class PolyPcrSeeker:
    def __init__(self, polys):
        self.polys = list(polys)
        self.parents = []
        self.depths = []
        self.seek()

    def seek(self):
        shapes = [Polygon([(p.x, p.y) for p in poly.points]) for poly in self.polys]
        self.parents = []
        for shape in shapes:
            matches = [(other.area, i) for i, other in enumerate(shapes)
                       if other.area > shape.area and other.covers(shape)]
            self.parents.append(min(matches)[1] if matches else None)
        self.depths = self.findPolyDepth()
        return self.parents

    def findPolyDepth(self, polys=None):
        if polys is not None:
            return PolyPcrSeeker(polys).depths
        depths = []
        for parent in self.parents:
            depth = 0
            while parent is not None:
                depth += 1
                parent = self.parents[parent]
            depths.append(depth)
        return depths


def seekPolyPcr(polys):
    return PolyPcrSeeker(polys)
