"""Install each freshly built distribution into its own disposable environment."""

import json
import os
import subprocess
import tempfile
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def smoke(artifact):
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        venv.create(work / "env", with_pip=True)
        windows = os.name == "nt"
        scripts = work / "env" / ("Scripts" if windows else "bin")
        py = scripts / ("python.exe" if windows else "python")
        cli = scripts / ("grainwitness.exe" if windows else "grainwitness")
        env = os.environ.copy()
        env.pop("PYTHONPATH", None)

        def run(*args, expected=0):
            proc = subprocess.run(args, cwd=work, env=env, timeout=180, check=False)
            if proc.returncode != expected:
                raise RuntimeError(
                    f"{artifact.name}: expected exit {expected}, got {proc.returncode}"
                )

        run(py, "-I", "-m", "pip", "install", "--no-deps", artifact)
        run(py, "-I", "-c", "from grainwitness import check, load")
        run(cli, ROOT / "orders.json", "--seed", "17", "--out", "result", expected=1)
        evidence = json.loads(
            (work / "result/evidence.json").read_text(encoding="utf8")
        )
        if evidence["rows"] != 3 or evidence["actual"] != [
            [2 * evidence["expected"][0][0]]
        ]:
            raise RuntimeError("incorrect installed CLI result")
        run(cli, ROOT / "orders.json", "--max-rows", "2", "--out", "bounded")
        trace = scripts / (
            "grainwitness-trace.exe" if windows else "grainwitness-trace"
        )
        run(trace, ROOT / "orders.json", ROOT / "event.json", expected=1)
        run(
            py,
            "-I",
            "-c",
            "from gw_studio import server, PAGE; app=server(); app.server_close(); assert 'Run comparison' in PAGE",
        )
        print("Verified", artifact.name, flush=True)


if __name__ == "__main__":
    for pattern in ("*.whl", "*.tar.gz"):
        artifacts = list((ROOT / "dist").glob(pattern))
        if len(artifacts) != 1:
            raise SystemExit(f"Expected one {pattern} in dist/ — use a clean build")
        smoke(artifacts[0])
