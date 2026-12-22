"""从任何工作目录启动课程演示。"""
from argparse import ArgumentParser
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "code"))


def main():
    import uvicorn
    parser = ArgumentParser(description="本地 3D 打印路径规划演示")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    from backend.server import app
    uvicorn.run(app, host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
