"""在保持相邻面片连接的情况下简化显示网格。"""
import numpy as np
from vtkmodules.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray, vtk_to_numpy
from vtkmodules.vtkCommonCore import vtkPoints
from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkPolyData
from vtkmodules.vtkFiltersCore import vtkCleanPolyData, vtkQuadricDecimation


def simplify_mesh(triangles, limit):
    if len(triangles) <= limit:
        return triangles
    points = vtkPoints()
    coordinates = np.ascontiguousarray(triangles.reshape(-1, 3))
    points.SetData(numpy_to_vtk(coordinates))
    cells = vtkCellArray()
    connectivity = np.arange(len(coordinates), dtype=np.int64)
    cells.SetData(3, numpy_to_vtkIdTypeArray(connectivity))
    model = vtkPolyData()
    model.SetPoints(points)
    model.SetPolys(cells)

    weld = vtkCleanPolyData()
    weld.SetInputData(model)
    reducer = vtkQuadricDecimation()
    reducer.SetInputConnection(weld.GetOutputPort())
    reducer.SetTargetReduction(1 - limit / len(triangles))
    reducer.Update()
    output = reducer.GetOutput()
    if not output.GetNumberOfPolys():
        return triangles
    indices = vtk_to_numpy(output.GetPolys().GetConnectivityArray()).reshape(-1, 3)
    return vtk_to_numpy(output.GetPoints().GetData())[indices]
