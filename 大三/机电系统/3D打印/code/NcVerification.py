"""独立回读导出的 NC 文件，按实际运动生成软件回放数据。"""
import math
import re

WORD = re.compile(r"([A-Z])([-+]?(?:\d+\.?\d*|\.\d+))")


def verify_gcode(code, shift=(0, 0, 0), expected_zs=None, bounds=None):
    layers, errors = [], []
    position = [0.0, 0.0, 0.0]
    absolute, relative_e, mm = True, False, False
    e_value = 0.0
    category = ""
    total = travel = deposited = 0
    extrusion = 0.0
    for line_number, raw in enumerate(code.splitlines(), 1):
        if raw.startswith(";LAYER:"):
            index = int(raw.split(":", 1)[1])
            if index != len(layers):
                errors.append(f"第 {line_number} 行的层号不连续")
            layers.append({"z": None, "moves": [], "start": line_number, "end": line_number})
            continue
        if raw.startswith(";TYPE:"):
            category = raw.split(":", 1)[1]
            continue
        line = raw.split(";", 1)[0].strip().upper()
        words = WORD.findall(line)
        if not line:
            continue
        if not words:
            errors.append(f"第 {line_number} 行无法解析")
            continue
        command = "".join(words[0])
        values = {axis: float(value) for axis, value in words[1:]}
        if not all(math.isfinite(value) for value in values.values()):
            errors.append(f"第 {line_number} 行有无效数值")
            continue
        if command == "G21":
            mm = True
        elif command in ("G90", "G91"):
            absolute = command == "G90"
        elif command in ("M82", "M83"):
            relative_e = command == "M83"
        elif command == "G92":
            position = [values.get(axis, old) for axis, old in zip("XYZ", position)]
            e_value = values.get("E", e_value)
        elif command in ("G0", "G1"):
            next_position = [values.get(axis, old) if absolute else old + values.get(axis, 0)
                             for axis, old in zip("XYZ", position)]
            delta_e = 0.0
            if "E" in values:
                delta_e = values["E"] if relative_e else values["E"] - e_value
                e_value += delta_e
            if not layers:
                errors.append(f"第 {line_number} 行移动尚未进入切片层")
                position = next_position
                continue
            layer = layers[-1]
            layer["end"] = line_number
            if "Z" in values and layer["z"] is None:
                layer["z"] = next_position[2] - shift[2]
            if math.dist(position, next_position) > 1e-8:
                total += 1
                extruding = command == "G1" and delta_e > 0
                deposited += int(extruding)
                travel += int(not extruding)
                extrusion += delta_e if extruding else 0
                converted = [[v - off for v, off in zip(p, shift)] for p in (position, next_position)]
                layer["moves"].append([converted[0], converted[1], category if extruding else "travel"])
                if next_position[2] < -1e-6:
                    errors.append(f"第 {line_number} 行的 Z 值低于平台")
                if extruding and (layer["z"] is None or abs(converted[1][2] - layer["z"]) > 2e-5):
                    errors.append(f"第 {line_number} 行挤出高度不等于当前层高")
                if extruding and bounds:
                    x, y = converted[1][:2]
                    if not (bounds[0] <= x <= bounds[1] and bounds[2] <= y <= bounds[3]):
                        errors.append(f"第 {line_number} 行挤出超出计算范围")
            if delta_e > 0 and (command != "G1" or math.dist(position, next_position) <= 1e-8):
                errors.append(f"第 {line_number} 行挤出与运动不匹配")
            position = next_position
        elif command != "M400":
            errors.append(f"第 {line_number} 行有未知指令 {command}")
    if not mm:
        errors.append("缺少毫米单位指令")
    layer_zs = [layer["z"] for layer in layers]
    if any(z is None for z in layer_zs) or any(a is not None and b is not None and a >= b
                                             for a, b in zip(layer_zs, layer_zs[1:])):
        errors.append("切片高度须完整且严格递增")
    if expected_zs is not None and (len(layers) != len(expected_zs) or any(
            a is None or abs(a - b) > 2e-5 for a, b in zip(layer_zs, expected_zs))):
        errors.append("回读高度和计划层高不一致")
    if deposited == 0:
        errors.append("未发现有效挤出路径")
    return {"ok": not errors, "errors": errors[:25], "error_count": len(errors),
            "total": total, "travel": travel, "deposited": deposited, "filament": extrusion,
            "layers": layers, "unit": "mm"}
