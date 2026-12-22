"""第十章：使用支撑网格体积的无速度粒子群摆放优化。"""
import math

import numpy as np

from FindSptRegion import support_columns, support_volume


def rotate_model(triangles, angles):
    a, b = np.radians(angles)
    ca, sa, cb, sb = math.cos(a), math.sin(a), math.cos(b), math.sin(b)
    x = np.array([[1, 0, 0], [0, ca, -sa], [0, sa, ca]])
    y = np.array([[cb, 0, sb], [0, 1, 0], [-sb, 0, cb]])
    center = (triangles.min(axis=(0, 1)) + triangles.max(axis=(0, 1))) / 2
    placed = (triangles - center) @ (y @ x).T + center
    placed[:, :, 2] += triangles[:, :, 2].min() - placed[:, :, 2].min()
    return placed


def _coarse_mesh(triangles):
    if len(triangles) <= 10000:
        return triangles
    try:
        import vtk
        from vtk.util.numpy_support import numpy_to_vtk, vtk_to_numpy
    except ImportError:
        return triangles
    points = vtk.vtkPoints()
    points.SetData(numpy_to_vtk(triangles.reshape(-1, 3), deep=True))
    cells = vtk.vtkCellArray()
    cells.SetData(3, numpy_to_vtk(np.arange(len(triangles) * 3, dtype=np.int64), deep=True))
    model = vtk.vtkPolyData()
    model.SetPoints(points)
    model.SetPolys(cells)
    weld = vtk.vtkCleanPolyData()
    weld.SetInputData(model)
    reduce = vtk.vtkQuadricDecimation()
    reduce.SetInputConnection(weld.GetOutputPort())
    reduce.SetTargetReduction(1 - 10000 / len(triangles))
    reduce.Update()
    output = reduce.GetOutput()
    if output.GetNumberOfPolys() == 0:
        return triangles
    indices = vtk_to_numpy(output.GetPolys().GetConnectivityArray()).reshape(-1, 3)
    return vtk_to_numpy(output.GetPoints().GetData())[indices]


def optimize_placement(triangles, grid, angle, iterations=8, count=10):
    fitness_model = _coarse_mesh(triangles)
    size = np.linalg.norm(np.ptp(triangles.reshape(-1, 3), axis=0))
    grid = max(grid, float(size) / 34)
    rng = np.random.default_rng(2026)
    positions = rng.uniform(0, 360, size=(count, 2))
    seeds = [[0, 0], [90, 0], [0, 90], [180, 0], [270, 0], [0, 270]]
    positions[:min(len(seeds), count)] = seeds[:count]
    local, local_scores = positions.copy(), np.full(count, np.inf)
    history = []
    best = positions[0].copy()
    best_score = math.inf

    def score(mesh, position):
        placed = rotate_model(mesh, position)
        return support_volume(support_columns(placed, grid, angle), grid)

    for step in range(iterations + 1):
        for i, position in enumerate(positions):
            value = score(fitness_model, position)
            if value < local_scores[i]:
                local[i], local_scores[i] = position, value
            if value < best_score:
                best, best_score = position.copy(), value
        history.append(float(best_score))
        if step == iterations:
            break
        for i in range(count):
            weights = rng.random(3) * np.array([1, 1.3, 1.7])
            weights /= weights.sum()
            if rng.random() < 0.16:
                # 变异离开三个参考位置的包围矩形，恢复搜索多样性。
                references = np.array([positions[i], local[i], best])
                lo, hi = references.min(axis=0), references.max(axis=0)
                for _ in range(16):
                    mutation = rng.uniform(0, 360, size=2)
                    if np.any((mutation < lo) | (mutation > hi)):
                        positions[i] = mutation
                        break
            else:
                positions[i] = weights @ np.array([positions[i], local[i], best])
    before_columns = support_columns(triangles, grid, angle)
    before = support_volume(before_columns, grid)
    candidates = [best, *local[np.argsort(local_scores)[:3]], np.zeros(2)]
    measured = [(score(triangles, candidate), candidate) for candidate in candidates]
    after, selected = min(measured, key=lambda result: result[0])
    placed = rotate_model(triangles, selected)
    return {"angles": selected.tolist(), "before": before, "after": after,
            "curve": history, "grid": grid, "surface": placed,
            "before_columns": before_columns,
            "columns": support_columns(placed, grid, angle),
            "coarse": len(fitness_model) != len(triangles)}
