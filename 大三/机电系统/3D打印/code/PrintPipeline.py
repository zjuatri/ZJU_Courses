"""课程算法的可重复使用入口，按层保留演示数据。"""
from time import perf_counter

import numpy as np

import SliceAlgo
from ClipperAdaptor import ClipperAdaptor, region_from_contours, rings
from FindSptRegion import FindSptRegion, model_vertices
from GenCpPath import shell_paths
from GenDpPath import direction_paths
from GenNcCode import genNcCode
from GenSptPath import genSptPath
from IdEndLayers import idEndLayers
from NcVerification import verify_gcode
from PolyPcrSeeker import seekPolyPcr

SLICE_METHODS = {"brutal": SliceAlgo.intersectStl_brutal, "sweep": SliceAlgo.intersectStl_sweep,
                 "match": SliceAlgo.intersectStl_match, "topo": SliceAlgo.slice_topo}


class PrintPipeline:
    def __init__(self, model, params, report=lambda *args: None):
        self.model, self.params = model, params
        self.bounds = model.getBounds()
        self.triangles = model_vertices(model)
        if not len(self.triangles):
            raise ValueError("STL 中没有三角面片")
        projected_layers = (self.bounds[5] - self.bounds[4]) / params.layer
        if projected_layers > 1601:
            raise ValueError("预计切片超过 1600 层，请增大层厚")
        if len(self.triangles) * projected_layers > 55_000_000 and params.slice_method == "brutal":
            raise ValueError("暴力法预计遍历超过 5500 万次，请增大层厚或切换截交算法")
        if len(self.triangles) > 350_000 and params.slice_method == "topo":
            raise ValueError("该模型超过 35 万面片，请用扫描平面或层高匹配执行整模型切片")
        start = perf_counter()
        report("正在计算截交和轮廓", 12)
        self.layers = SLICE_METHODS[params.slice_method](model, params.layer)
        self.timings = {"slice": perf_counter() - start}
        if not self.layers:
            raise ValueError("没有内部切片层，请减小层厚")
        start = perf_counter()
        if params.slice_method != "topo":
            for layer in self.layers:
                SliceAlgo.buildLayerContours(layer, params.link_method)
        self.timings["link"] = perf_counter() - start
        self.zs = [layer.z for layer in self.layers]
        model_regions = [region_from_contours(layer.contours) for layer in self.layers]
        report("正在识别端面和疏密区域", 36)
        start = perf_counter()
        self.regions = idEndLayers(model_regions, params.width * params.shells, params.solid_layers,
                                   overlap=params.width * 0.25)
        self.timings["end"] = perf_counter() - start
        report("正在计算悬垂支撑", 47)
        start = perf_counter()
        self.support = (FindSptRegion(model, self.layers, params.support_grid,
                                      params.support_angle, params.support_gap) if params.support else None)
        support_regions = (self.support.regions(self.zs, model_regions, params.layer)
                           if self.support else [(None, None) for _ in self.zs])
        self.timings["support"] = perf_counter() - start
        report("正在生成五类路径", 58)
        self.details, self.paths = [], []
        start = perf_counter()
        for index, (z, model_region, split, support) in enumerate(
                zip(self.zs, model_regions, self.regions, support_regions)):
            raw, clipped = support
            shell_start = perf_counter()
            offsets, shell = shell_paths(model_region, params.width, params.shells, params.join)
            shell_seconds = perf_counter() - shell_start
            angle = params.angle + (index % 2) * 90
            solid_rows, solid, solid_parts = self._fill(split["solid"], params.width, angle)
            sparse_rows, sparse, sparse_parts = self._fill(split["sparse"], params.width / params.density, angle)
            support_shell, support_fill = genSptPath(
                clipped, index, params.width / params.support_density, params.angle,
                params.support_style, params.width) if clipped is not None else ([], [])
            self.paths.append({"shell": shell, "solid": solid, "sparse": sparse,
                               "support_shell": support_shell, "support_fill": support_fill})
            self.details.append({"offset": offsets, "hatch": solid_rows + sparse_rows,
                                 "partition": [ring for p in solid_parts + sparse_parts for ring in rings(p)],
                                 "support_raw": list(rings(raw)) if raw is not None else [],
                                 "support_region": list(rings(clipped)) if clipped is not None else []})
            self.details[-1]["shell_seconds"] = shell_seconds
            if index % max(1, len(self.zs) // 15) == 0:
                report("正在生成五类路径", 58 + round(30 * index / len(self.zs)))
        self.timings["paths"] = perf_counter() - start
        report("正在导出并独立回读 G-code", 92)
        start = perf_counter()
        self.code, shift = genNcCode(self.zs, self.paths, params, self.bounds)
        pad = params.support_grid + 0.05
        checks = (self.bounds[0] - pad, self.bounds[1] + pad, self.bounds[2] - pad, self.bounds[3] + pad)
        self.verification = verify_gcode(self.code, shift, self.zs, checks)
        self.code_lines = self.code.splitlines()
        self.timings["verify"] = perf_counter() - start
        self.summary = self._summary()

    def _fill(self, region, spacing, angle):
        result = direction_paths(region, spacing, angle, self.params.hatch, phase=spacing * 0.5)
        if not result[1] and not region.is_empty:
            result = direction_paths(region, spacing, angle, self.params.hatch)
        return result

    def _summary(self):
        return {"bounds": self.bounds, "facets": len(self.triangles), "zs": self.zs,
                "segments": sum(len(layer.segments) for layer in self.layers),
                "contours": sum(len(layer.contours) for layer in self.layers),
                "open": sum(len(layer.openContours) for layer in self.layers),
                "supportVolume": self.support.volume if self.support else 0,
                "paths": {name: sum(len(layer[name]) for layer in self.paths) for name in self.paths[0]},
                "timings": self.timings,
                "verification": {k: v for k, v in self.verification.items() if k != "layers"}}

    def layer_payload(self, index):
        layer = self.layers[index]
        verification = self.verification["layers"][index]
        code_slice = self.code_lines[verification["start"] - 1:verification["end"]]
        split = self.regions[index]
        detail = self.details[index]
        geom = {**{k: v for k, v in detail.items() if k != "shell_seconds"}, **self.paths[index],
                **{name: list(rings(split[name])) for name in ("inner", "top", "bottom")},
                "solidArea": list(rings(split["solid"])), "sparseArea": list(rings(split["sparse"])),
                "segments": [[(s.A.x, s.A.y), (s.B.x, s.B.y)] for s in layer.segments],
                "contours": [[(p.x, p.y) for p in c.points] for c in layer.contours],
                "open": [[(p.x, p.y) for p in c.points] for c in layer.openContours]}
        points = []
        if self.support:
            points = [[x, y] for x, y, lo, hi in self.support.columns if lo < layer.z < hi - self.params.layer]
        nesting = seekPolyPcr(layer.contours)
        return {"z": layer.z, "index": index, "geometry": geom, "supportPoints": points,
                "nesting": {"parents": nesting.parents, "depths": nesting.depths},
                "shellSeconds": detail["shell_seconds"],
                "moves": verification["moves"], "areas": {name: shape.area for name, shape in split.items()},
                "code": "\n".join(code_slice[:180]), "codeMore": max(0, len(code_slice) - 180)}


def preview_mesh(triangles, limit=16000):
    """抽取显示网格，计算始终使用完整 STL。"""
    if len(triangles) > limit:
        indices = np.linspace(0, len(triangles) - 1, limit, dtype=int)
        triangles = triangles[indices]
    return np.round(triangles, 5).tolist()
