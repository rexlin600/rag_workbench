#!/usr/bin/env python
"""proto 编译脚本：model_gateway / doc_parsing 的 .proto → gen/ 产物（入仓）。

用法：``.venv/bin/python scripts/gen_protos.py``（需 grpcio-tools）

grpcio-tools 生成的 ``*_pb2_grpc.py`` 采用与 proto 文件同名的裸 import
（``import model_gateway_pb2``），在包内不可导入——脚本统一改写为
``from <pkg>.gen import ...`` 绝对导入。改产物入仓：运行环境（CI/档 B 部署）
无需安装 grpcio-tools，仅 grpcio 运行时即可。
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]

# (包名, proto 文件相对 backend 的路径)
TARGETS = [
    ("model_gateway", "model_gateway/proto/model_gateway.proto"),
    ("doc_parsing", "doc_parsing/proto/doc_parsing.proto"),
]


def fix_grpc_import(gen_dir: Path, pkg: str, proto_stem: str) -> None:
    grpc_file = gen_dir / f"{proto_stem}_pb2_grpc.py"
    source = grpc_file.read_text(encoding="utf-8")
    # `import model_gateway_pb2 as model__gateway__pb2` → 绝对包导入
    patched = source.replace(
        f"import {proto_stem}_pb2 as",
        f"from {pkg}.gen import {proto_stem}_pb2 as",
    )
    if patched != source:
        grpc_file.write_text(patched, encoding="utf-8")
        print(f"[gen] import 改写: {grpc_file.relative_to(BACKEND)}")


def main() -> int:
    for pkg, proto_rel in TARGETS:
        proto_path = BACKEND / proto_rel
        gen_dir = BACKEND / pkg / "gen"
        gen_dir.mkdir(parents=True, exist_ok=True)
        (gen_dir / "__init__.py").touch()
        cmd = [
            sys.executable,
            "-m",
            "grpc_tools.protoc",
            f"-I{proto_path.parent}",
            f"--python_out={gen_dir}",
            f"--grpc_python_out={gen_dir}",
            str(proto_path),
        ]
        print("[gen]", " ".join(cmd))
        subprocess.run(cmd, check=True, cwd=BACKEND)
        fix_grpc_import(gen_dir, pkg, proto_path.stem)
    print("[gen] 完成：产物已入仓（model_gateway/gen, doc_parsing/gen）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
