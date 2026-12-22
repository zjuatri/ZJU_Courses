"""本地 HTTP 接口，后台执行切片任务并按层返回结果。"""
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from tempfile import TemporaryDirectory
from uuid import uuid4

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from StlModel import StlModel
from PrintPipeline import PrintPipeline, preview_mesh
from .comparisons import (clipper_demo, compare_direction, compare_links, compare_sections,
                          compare_support, support_preview)
from .config import CHOICES, ROOT, parse_params, samples
from .preview import read_preview
from ContourCases import CASES
from ContourCompare import comparison_payload
from LinkSegs_spatial import DEFAULT_TOLERANCE

app = FastAPI(title="3D 打印路径规划", docs_url=None, redoc_url=None)
temporary = TemporaryDirectory(prefix="course-cam-")
pool = ThreadPoolExecutor(max_workers=2)
lock = Lock()
jobs, uploads = {}, {}
catalog = samples()


def require_job(identifier, ready=False):
    with lock:
        job = jobs.get(identifier)
    if job is None:
        raise HTTPException(404, "切片任务不存在")
    if ready and job["state"] != "ready":
        raise HTTPException(409, "切片尚未完成")
    return job


def require_layer(job, index):
    if index < 0 or index >= len(job["plan"].zs):
        raise HTTPException(404, "层号超出范围")
    return job["plan"]


def _run(job, path, params):
    def report(message, progress):
        job.update({"message": message, "progress": progress})
    try:
        report("正在读取 STL 模型", 4)
        model = StlModel().readStlFile(path)
        plan = PrintPipeline(model, params, report)
        job.update({"plan": plan, "summary": plan.summary, "progress": 100,
                    "message": "路径已生成", "state": "ready"})
    except (OSError, ValueError, OverflowError) as error:
        job.update({"state": "error", "message": str(error)})
    except Exception:
        import traceback
        traceback.print_exc()
        job.update({"state": "error", "message": "计算失败，请尝试调整参数或检查 STL 网格"})


@app.get("/api/samples")
def list_samples():
    return [{k: v for k, v in sample.items() if k != "path"} for sample in catalog.values()]


@app.get("/api/preview")
def source_preview(source: str):
    with lock:
        entry = catalog.get(source) or uploads.get(source)
    if entry is None:
        raise HTTPException(404, "找不到 STL 模型")
    try:
        return read_preview(entry["path"])
    except (OSError, ValueError, OverflowError) as error:
        raise HTTPException(400, str(error)) from error


@app.post("/api/upload")
async def upload(file: UploadFile = File(...)):
    from pathlib import Path
    name = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    if not name.lower().endswith(".stl"):
        raise HTTPException(400, "请选择 STL 文件")
    identifier = uuid4().hex
    path = Path(temporary.name) / (identifier + ".stl")
    size = 0
    try:
        with path.open("wb") as stream:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > 80 * 1024 * 1024:
                    raise HTTPException(413, "STL 文件超过 80 MB")
                stream.write(chunk)
        if size == 0:
            raise HTTPException(400, "STL 文件为空")
    except Exception:
        path.unlink(missing_ok=True)
        raise
    with lock:
        uploads[identifier] = {"path": path, "name": name}
    return {"id": identifier, "name": name}


@app.post("/api/jobs", status_code=202)
def create_job(body: dict):
    try:
        params = parse_params(body.get("params", {}))
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    with lock:
        source_id = body.get("source")
        if not isinstance(source_id, str):
            raise HTTPException(400, "请选择模型")
        source = catalog.get(source_id) or uploads.get(source_id)
        if not source:
            raise HTTPException(404, "找不到 STL 模型")
        pending = sum(job["state"] == "running" for job in jobs.values())
        if pending >= 3:
            raise HTTPException(429, "计算任务较多，请等待当前任务完成")
        finished = [key for key, job in jobs.items() if job["state"] != "running"]
        while len(finished) >= 3:
            jobs.pop(finished.pop(0))
        identifier = uuid4().hex
        job = {"name": source["name"], "progress": 0, "state": "running", "message": "开始计算",
               "cache": {}, "lock": Lock()}
        jobs[identifier] = job
    pool.submit(_run, job, source["path"], params)
    return {"id": identifier}


@app.get("/api/jobs/{identifier}")
def progress(identifier: str):
    job = require_job(identifier)
    return {key: job[key] for key in ("name", "progress", "state", "message", "summary") if key in job}


def cached(job, key, compute):
    with job["lock"]:
        if key not in job["cache"]:
            value = compute()
            if len(job["cache"]) >= 18:
                job["cache"].pop(next(iter(job["cache"])))
            job["cache"][key] = value
        return job["cache"][key]


@app.get("/api/jobs/{identifier}/mesh")
def mesh(identifier: str):
    job = require_job(identifier, ready=True)
    return cached(job, "mesh", lambda: preview_mesh(job["plan"].triangles))


@app.get("/api/jobs/{identifier}/layers/{index}")
def layer(identifier: str, index: int):
    return require_layer(require_job(identifier, ready=True), index).layer_payload(index)


def check_link_tolerance(tolerance):
    if not 0 <= tolerance <= 10:
        raise HTTPException(400, "拼接容差必须在 0 至 10 毫米之间")


@app.get("/api/jobs/{identifier}/compare/{stage}")
def compare(identifier: str, stage: str, index: int = 0, tolerance: float = DEFAULT_TOLERANCE):
    job = require_job(identifier, ready=True)
    plan = require_layer(job, index)
    switch = {"section": lambda: compare_sections(plan, index),
              "join": lambda: compare_links(plan, index, tolerance),
              "direction": lambda: compare_direction(plan, index),
              "support": lambda: support_preview(plan),
              "optimize": lambda: compare_support(plan)}
    if stage not in switch:
        raise HTTPException(404, "找不到比较项目")
    key = (stage, index) if stage in ("section", "direction") else stage
    if stage == "join":
        check_link_tolerance(tolerance)
        key = stage, index, tolerance
    try:
        return cached(job, key, switch[stage])
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@app.get("/api/contour-cases/{name}")
def compare_contour_case(name: str, tolerance: float | None = None):
    if name not in CASES:
        raise HTTPException(404, "找不到轮廓样例")
    case = CASES[name]()
    tolerance = case.tolerance if tolerance is None else tolerance
    check_link_tolerance(tolerance)
    x, y = zip(*(point for edge in case.segments for point in edge))
    return {
        "label": case.label, "tolerance": tolerance, "bounds": [min(x), max(x), min(y), max(y), 0, 0],
        "expectedRings": len(case.truth), "segments": case.segments,
        **comparison_payload(case.segments, tolerance),
    }


@app.get("/api/clipper")
def clipper(operation: str = "intersection", join: str = "square"):
    if operation not in {"intersection", "union", "difference", "xor"} or join not in CHOICES["join"]:
        raise HTTPException(400, "布尔运算或接角选项不受支持")
    return clipper_demo(operation, join)


@app.get("/api/jobs/{identifier}/download")
def download(identifier: str):
    job = require_job(identifier, ready=True)
    return Response(job["plan"].code, media_type="text/plain",
                    headers={"Content-Disposition": 'attachment; filename="print-path.gcode"'})


@app.exception_handler(HTTPException)
async def feedback(request, error):
    return JSONResponse({"detail": error.detail}, status_code=error.status_code)


app.mount("/", StaticFiles(directory=ROOT / "frontend", html=True), name="frontend")
