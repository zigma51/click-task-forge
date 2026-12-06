"""Negative control: a deliberately broken solution (one mutated line of the reference patch) must NOT score 1.0."""
import json, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from taskforge import gates
from taskforge.repo import checkout, run_verifier

repo, py = Path(sys.argv[1]), sys.argv[2]
tasks = Path("runs/main/tasks").resolve()
out = {}
for pkg in sorted(tasks.iterdir()):
    base = (pkg / "tests/base_commit.txt").read_text().strip()
    root = checkout(repo, base, f"/tmp/neg-{pkg.name}")
    subprocess.run(["git", "apply", str(pkg / "solution/solution.patch")], cwd=root, check=True)
    patch = (pkg / "solution/solution.patch").read_text()
    m = [x for x in gates.generate_mutants(root, patch, limit=100, seed=1) if x.operator in ("if-negate", "if-unnegate", "eq->ne", "and->or")][0]
    p = root / m.file
    lines = p.read_text().splitlines(keepends=True)
    indent = lines[m.line - 1][: len(lines[m.line - 1]) - len(lines[m.line - 1].lstrip())]
    lines[m.line - 1] = indent + m.mutated + "\n"
    p.write_text("".join(lines))
    reward, rep = run_verifier(root, pkg, py)
    out[pkg.name] = {"mutation": f"{m.file}:{m.line} [{m.operator}] {m.original} -> {m.mutated}", "reward": reward,
                     "f2p_passed": rep.get("fail_to_pass_passed"), "f2p_total": rep.get("fail_to_pass_total"), "regressions": rep.get("n_regressions")}
    print(pkg.name, out[pkg.name], flush=True)
Path("runs/main/negative_control.json").write_text(json.dumps(out, indent=2))
