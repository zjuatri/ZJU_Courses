"""课程几何算例、仓库模型和本地接口的回归验证。"""
from pathlib import Path
import sys
from time import monotonic, sleep
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "code")]

from fastapi.testclient import TestClient
from shapely import LineString, Polygon, box

from backend.server import app
from ClipperAdaptor import ClipperAdaptor, rings
from FindSptRegion import model_vertices
from GenCpPath import shell_paths
from GenDpPath import direction_paths, optimize_direction
from GenNcCode import PrintParams
from IdEndLayers import idEndLayers
from NcVerification import verify_gcode
from PrintPipeline import PrintPipeline
from StlModel import StlModel
from SupportOptimize import optimize_placement


def example(name):
    return StlModel().readStlFile(next((ROOT / "stl").rglob(name)))


class GeometryTests(unittest.TestCase):
    def test_boolean_areas_and_hole_offset(self):
        ca = ClipperAdaptor()
        a, b = box(0, 0, 8, 6), box(4, 2, 12, 8)
        for name, area in (("intersection", 16), ("union", 80), ("difference", 32), ("xor", 64)):
            self.assertAlmostEqual(ca.boolean(a, b, name).area, area)
        frame = a.difference(box(3, 2, 5, 4))
        for style in ("round", "square", "miter"):
            region = ca.offset_region(frame, -.4, style)
            self.assertEqual(len(list(rings(region))), 2)
            self.assertLess(region.area, frame.area)
        offsets, paths = shell_paths(frame, .3, 3)
        self.assertGreater(len(offsets), len(paths))
        self.assertTrue(all(frame.buffer(1e-6).covers(LineString(path)) for path in paths))

    def test_two_hatch_algorithms_and_safe_links(self):
        model = box(0, 0, 20, 16).difference(box(6, 5, 12, 11))
        totals = []
        for method in ("scan", "clip"):
            lines, paths, parts = direction_paths(model, 1.1, 22, method, phase=.17)
            self.assertGreater(len(parts), 1)
            self.assertTrue(all(model.buffer(1e-5).covers(LineString(path)) for path in paths))
            totals.append(sum(LineString(line).length for line in lines))
        self.assertAlmostEqual(*totals, places=4)
        opt = optimize_direction(model, 2.5, 0)
        self.assertLessEqual(opt["after"], opt["before"])

    def test_continuous_fill_propagates_but_never_crosses_void(self):
        a, b = box(0, 0, 10, 10), box(3, 0, 10, 10)
        split = idEndLayers([a, a, a, b, b, b, Polygon(), a, a, a], .5, 2)
        self.assertGreater(split[2]["top"].area, 0)
        self.assertGreater(split[1]["solid"].area, 0)
        self.assertLess(split[2]["solid"].intersection(split[2]["sparse"]).area, 1e-6)
        self.assertTrue(split[6]["solid"].is_empty and split[6]["sparse"].is_empty)


class ModelTests(unittest.TestCase):
    def test_cube_geometry_and_round_trip(self):
        plan = PrintPipeline(example("cube-10mm.STL"), PrintParams(layer=.5))
        self.assertEqual(len(plan.zs), 19)
        self.assertAlmostEqual(plan.layers[9].contours[0].getArea(), 100)
        self.assertTrue(plan.verification["ok"])
        self.assertEqual(plan.summary["supportVolume"], 0)
        layer = plan.layer_payload(9)
        self.assertTrue(layer["geometry"]["sparse"] and layer["geometry"]["sparseArea"])
        self.assertNotEqual(layer["geometry"]["sparse"], layer["geometry"]["sparseArea"])
        altered = plan.code.replace("G0 Z0.50000", "G0 Z80.50000", 1)
        self.assertFalse(verify_gcode(altered, expected_zs=plan.zs)["ok"])

    def test_multi_end_caps_and_support(self):
        plan = PrintPipeline(example("multiEnds.STL"), PrintParams(layer=2))
        self.assertEqual(len(plan.zs), 29)
        self.assertTrue(any(not r["top"].is_empty and not r["sparse"].is_empty for r in plan.regions))
        self.assertTrue(all(plan.summary["paths"].values()))
        self.assertTrue(plan.verification["ok"])

    def test_support_optimization_on_inclined_cube(self):
        model = example("inclined cube.STL")
        params = PrintParams(layer=6, support_grid=8, hatch="clip")
        plan = PrintPipeline(model, params)
        self.assertGreater(plan.summary["supportVolume"], 0)
        self.assertTrue(any(layer["support_shell"] for layer in plan.paths))
        self.assertTrue(plan.verification["ok"])
        result = optimize_placement(model_vertices(model), 8, 60)
        self.assertGreater(result["before"], 0)
        self.assertLess(result["after"], result["before"])
        self.assertEqual(result["curve"], sorted(result["curve"], reverse=True))


class APITest(unittest.TestCase):
    def test_upload_compare_layers_and_download(self):
        with TestClient(app) as client:
            self.assertEqual(client.get("/").status_code, 200)
            samples = client.get("/api/samples").json()
            self.assertTrue(any(sample["id"] == "bunny.stl" for sample in samples))
            path = next((ROOT / "stl").rglob("cube-10mm.STL"))
            upload = client.post("/api/upload", files={"file": ("测试.stl", path.read_bytes())})
            self.assertEqual(upload.status_code, 200)
            bad = client.post("/api/jobs", json={"source": upload.json()["id"], "params": {"layer": 0}})
            self.assertEqual(bad.status_code, 400)
            job = client.post("/api/jobs", json={"source": upload.json()["id"], "params": {"layer": 1}}).json()["id"]
            prefix = "/api/jobs/" + job
            deadline = monotonic() + 8
            while monotonic() < deadline:
                state = client.get(prefix).json()
                if state["state"] != "running":
                    break
                sleep(.05)
            self.assertEqual(state["state"], "ready", state)
            self.assertTrue(client.get(prefix + "/compare/section?index=4").json()["equal"])
            joined = client.get(prefix + "/compare/join?index=4").json()
            for method in ("brutal", "dorder", "dlook", "topo"):
                self.assertEqual(joined[method]["closed"], 1)
            self.assertTrue(client.get(prefix + "/layers/4").json()["moves"])
            self.assertEqual(client.get(prefix + "/layers/999").status_code, 404)
            exported = client.get(prefix + "/download").text
            self.assertTrue(verify_gcode(exported)["ok"])
            self.assertEqual(client.get("/api/clipper?operation=xor").json()["area"], 64)


if __name__ == "__main__":
    unittest.main()
