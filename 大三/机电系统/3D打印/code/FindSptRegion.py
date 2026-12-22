"""第十章：竖直网格射线、支撑柱和逐层裁剪。"""
from bisect import bisect_left
from collections import defaultdict
import math

import numpy as np
from shapely import Polygon, box, union_all

from ClipperAdaptor import ClipperAdaptor


def model_vertices(model):
    return np.array([[(p.x, p.y, p.z) for p in (t.A, t.B, t.C)]
                     for t in model.triangles], dtype=float).reshape(-1, 3, 3)


def support_columns(triangles, grid, angle):
    if not len(triangles):
        return []
    if grid <= 0:
        raise ValueError("支撑网格必须大于零")
    min_xyz = triangles.min(axis=(0, 1))
    max_xyz = triangles.max(axis=(0, 1))
    pitch = np.prod(np.ceil((max_xyz[:2] - min_xyz[:2]) / grid) + 1)
    if pitch > 180_000:
        raise ValueError("支撑投影网格超过 18 万点，请增大采样间距")
    origin = min_xyz[:2] + grid * np.array([0.5, 0.513])
    vertices = triangles[:, :, :2]
    lower = np.ceil((vertices.min(axis=1) - origin) / grid - 1e-8).astype(int)
    upper = np.floor((vertices.max(axis=1) - origin) / grid + 1e-8).astype(int)
    sides = triangles[:, 1:] - triangles[:, :1]
    normals = np.cross(sides[:, 0], sides[:, 1])
    norms = np.linalg.norm(normals, axis=1)
    crossing = np.flatnonzero(np.all(lower <= upper, axis=1) & (abs(normals[:, 2]) > 1e-12))
    intersections = defaultdict(list)
    threshold = math.cos(math.radians(angle))
    for index in crossing:
        li, lj = lower[index]
        ui, uj = upper[index]
        if (ui - li + 1) * (uj - lj + 1) <= 4:
            cells = [(i, j) for i in range(li, ui + 1) for j in range(lj, uj + 1)]
            x, y = triangles[index, 0, :2]
            a, b = sides[index]
            nx, ny, nz = normals[index]
            for i, j in cells:
                dx, dy = origin[0] + i * grid - x, origin[1] + j * grid - y
                u, v = (dx * b[1] - dy * b[0]) / nz, (a[0] * dy - a[1] * dx) / nz
                if u >= -1e-8 and v >= -1e-8 and u + v <= 1 + 1e-8:
                    z = triangles[index, 0, 2] - (nx * dx + ny * dy) / nz
                    intersections[(i, j)].append((float(z), abs(nz) / norms[index] >= threshold))
            continue
        ii, jj = np.meshgrid(np.arange(li, ui + 1), np.arange(lj, uj + 1), indexing="ij")
        dx = origin[0] + ii * grid - triangles[index, 0, 0]
        dy = origin[1] + jj * grid - triangles[index, 0, 1]
        a, b = sides[index]
        nx, ny, nz = normals[index]
        u, v = (dx * b[1] - dy * b[0]) / nz, (a[0] * dy - a[1] * dx) / nz
        mask = (u >= -1e-8) & (v >= -1e-8) & (u + v <= 1 + 1e-8)
        heights = triangles[index, 0, 2] - (nx * dx + ny * dy) / nz
        needs = abs(nz) / norms[index] >= threshold
        for i, j, z in zip(ii[mask], jj[mask], heights[mask]):
            intersections[(int(i), int(j))].append((float(z), needs))
    columns = []
    for (i, j), hits in intersections.items():
        unique = []
        for z, needs in sorted(hits):
            if unique and z - unique[-1][0] <= 1e-6:
                unique[-1] = (unique[-1][0], needs or unique[-1][1])
            else:
                unique.append((z, needs))
        previous = min_xyz[2]
        for k in range(0, len(unique) - 1, 2):
            z, needs = unique[k]
            if needs and z - previous > 1e-6:
                columns.append((float(origin[0] + i * grid), float(origin[1] + j * grid),
                                float(previous), z))
            previous = unique[k + 1][0]
    return columns


def support_volume(columns, grid):
    return sum(high - low for _, _, low, high in columns) * grid ** 2


class FindSptRegion:
    def __init__(self, stlModel, layers, gridSize, crAngDeg=60, xyGap=0.25):
        self.triangles = model_vertices(stlModel)
        self.layers, self.gridSize = layers, gridSize
        self.crAngle, self.xyGap = crAngDeg, xyGap
        self.columns = support_columns(self.triangles, gridSize, crAngDeg)
        self.volume = support_volume(self.columns, gridSize)

    def regions(self, zs, model_regions, z_gap=0):
        buckets = [[] for _ in zs]
        radius = self.gridSize / 2
        for x, y, low, high in self.columns:
            start = bisect_left(zs, low + 1e-7)
            end = bisect_left(zs, high - z_gap - 1e-7)
            cell = box(x - radius, y - radius, x + radius, y + radius)
            for index in range(start, end):
                buckets[index].append(cell)
        clipper = ClipperAdaptor()
        for cells, model in zip(buckets, model_regions):
            raw = union_all(cells) if cells else Polygon()
            expanded = clipper.offset_region(model, self.xyGap, "round")
            yield raw, clipper.boolean(raw, expanded, "difference")


def overhang_triangles(triangles, angle):
    if not len(triangles):
        return triangles
    normal = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    # 统一整体朝向后筛选向下面片。网格支撑算法本身使用交点奇偶规则。
    center = triangles.mean(axis=(0, 1))
    signed = np.einsum("ij,ij->", triangles[:, 0] - center, normal)
    if signed < 0:
        normal = -normal
    lengths = np.linalg.norm(normal, axis=1)
    facing = normal[:, 2] < -lengths * math.cos(math.radians(angle))
    above = triangles[:, :, 2].max(axis=1) > triangles[:, :, 2].min() + 1e-6
    return triangles[facing & above]
