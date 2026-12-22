"""第八章：用指定 STL 或 SLC 实验轮廓偏置、近邻连接和计时。"""
from argparse import ArgumentParser
from pathlib import Path

import SliceAlgo
from GenCpPath import GenCpPath
from StlModel import StlModel


def main():
    samples = Path(__file__).resolve().parents[1] / "stl"
    parser = ArgumentParser(description="课程轮廓路径实验")
    parser.add_argument("model", nargs="?", type=Path,
                        default=next(samples.rglob("cube-10mm.STL"), None))
    parser.add_argument("--layer", type=float, default=0.5)
    parser.add_argument("--interval", type=float, default=0.45)
    parser.add_argument("--shell", type=float, default=0.9)
    parser.add_argument("--save-slc", type=Path)
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    if args.model.suffix.lower() == ".slc":
        layers = SliceAlgo.readSlcFile(args.model)
    else:
        layers = SliceAlgo.slice_combine(StlModel().readStlFile(args.model), args.layer)
    if args.save_slc:
        SliceAlgo.writeSlcFile(layers, args.save_slc)
    if not layers:
        parser.error("模型没有切片，请检查层厚")
    layer = layers[len(layers) // 2]
    planner = GenCpPath(layer.contours, args.interval, args.shell)
    print(f"高度 {layer.z:g} mm，偏置环 {len(planner.offsets)}，"
          f"连接路径 {len(planner.paths)}，耗时 {planner.seconds * 1000:.2f} ms")
    if args.show:
        from ClipperAdaptor import ClipperAdaptor
        from VtkAdaptor import VtkAdaptor
        view, adapter = VtkAdaptor(), ClipperAdaptor()
        for path in planner.paths:
            polyline = adapter.toPoly(adapter.encode(path), layer.z, closed=False)
            actor = view.drawPolyline(polyline)
            actor.GetProperty().SetColor(0.1, 0.35, 0.85)
            actor.GetProperty().SetLineWidth(2)
        view.display()


if __name__ == "__main__":
    main()
