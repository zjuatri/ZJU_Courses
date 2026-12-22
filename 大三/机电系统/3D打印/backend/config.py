"""样例目录，及从界面提交的打印参数校验。"""
from math import isfinite
from pathlib import Path

from GenNcCode import PrintParams

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_ROOT = ROOT / "stl"
SAMPLE_META = {
    "cube-10mm.stl": ("立方体 · 10 mm", "尺寸、路径与代码验证", 0.5, 2),
    "multiends.stl": ("多端面", "上下端面与疏密填充", 2, 3),
    "inclined cube.stl": ("斜方体", "悬垂支撑与摆放优化", 6, 8),
    "bunny.stl": ("斯坦福兔子", "算法对比与复杂外形", 1, 3),
    "baymax.stl": ("大白", "完整流程演示", 3, 5),
}
LIMITS = {"layer": (0.025, 20), "width": (0.08, 4), "shells": (1, 10),
          "solid_layers": (1, 30), "density": (0.02, 1), "angle": (-180, 180),
          "support_grid": (0.25, 40), "support_angle": (0, 85), "support_gap": (0, 10),
          "support_density": (0.02, 1)}
CHOICES = {"join": {"square", "round", "miter"}, "hatch": {"scan", "clip"},
           "slice_method": {"brutal", "sweep", "match", "topo"},
           "link_method": {"brutal", "dorder", "dlook"}, "support_style": {"cross", "parallel"}}


def samples():
    result = {}
    for path in sorted(SAMPLE_ROOT.rglob("*"), key=lambda p: p.name.casefold()):
        if path.suffix.casefold() != ".stl" or not path.is_file():
            continue
        key = path.name.casefold()
        title, note, thickness, grid = SAMPLE_META.get(key, (path.stem, "课程测试 STL", 2, 4))
        if key in result:
            key = path.relative_to(SAMPLE_ROOT).as_posix()
        result[key] = {"path": path, "label": title, "note": note, "layer": thickness,
                       "grid": grid, "id": key, "name": path.name}
    return dict(sorted(result.items(), key=lambda row: (
        list(SAMPLE_META).index(row[0]) if row[0] in SAMPLE_META else len(SAMPLE_META), row[0])))


def parse_params(data):
    if not isinstance(data, dict):
        raise ValueError("打印参数须为对象")
    parsed = {}
    for key, value in data.items():
        if key in LIMITS:
            lo, hi = LIMITS[key]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or not lo <= value <= hi:
                raise ValueError(f"参数 {key} 必须在 {lo} 至 {hi} 之间")
            if key in ("shells", "solid_layers"):
                if int(value) != value:
                    raise ValueError(f"参数 {key} 必须为整数")
                value = int(value)
        elif key in CHOICES:
            if not isinstance(value, str) or value not in CHOICES[key]:
                raise ValueError(f"参数 {key} 的选项不受支持")
        elif key == "support":
            if not isinstance(value, bool):
                raise ValueError("支撑开关必须是布尔值")
        else:
            raise ValueError(f"未知打印参数 {key}")
        parsed[key] = value
    return PrintParams(**parsed)
