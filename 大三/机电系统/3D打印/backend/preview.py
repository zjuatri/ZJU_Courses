"""在完整切片任务之外生成结构连续的显示网格。"""
from functools import lru_cache
import struct

import numpy as np

from MeshSimplify import simplify_mesh
from StlModel import StlModel


PREVIEW_LIMIT = 12_000
FACET_RECORD = np.dtype({"names": ["vertices"], "formats": [("<f4", (3, 3))],
                         "offsets": [12], "itemsize": 50})


def read_preview(path):
    file = path.stat()
    return _read_cached_preview(path, file.st_mtime_ns, file.st_size)


@lru_cache(maxsize=8)
def _read_cached_preview(path, modified, size):
    with path.open("rb") as stream:
        header = stream.read(84)
        count = struct.unpack_from("<I", header, 80)[0] if len(header) == 84 else 0
        if len(header) == 84 and size == 84 + 50 * count:
            if not count:
                raise ValueError("STL 中没有三角面片")
            # 批量读取坐标，避免为预览创建整模的 Python 几何对象。
            records = np.fromfile(stream, dtype=FACET_RECORD, count=count)
            if len(records) != count:
                raise ValueError("二进制 STL 文件已截断")
            triangles = records["vertices"]
        else:
            # 文本记录不等长，沿用课程解析器；预览仍独立于路径计算。
            model = StlModel().readStlFile(path)
            count = len(model.triangles)
            if not count:
                raise ValueError("STL 中没有三角面片")
            triangles = np.array([[(p.x, p.y, p.z) for p in (t.A, t.B, t.C)]
                                  for t in model.triangles])

    if not np.isfinite(triangles).all():
        raise ValueError("预览面片包含非有限坐标")
    low = triangles.min(axis=(0, 1))
    high = triangles.max(axis=(0, 1))
    surface = simplify_mesh(triangles, PREVIEW_LIMIT)
    return {"mesh": np.round(surface.astype(float), 5).tolist(), "facets": count,
            "bounds": np.column_stack((low, high)).ravel().tolist(),
            "sampled": count > len(surface)}
