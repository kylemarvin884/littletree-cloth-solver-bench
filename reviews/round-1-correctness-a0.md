# Review round 1, attempt 0: Correctness and engineering quality

- Verdict: **PASS**
- Lens: `correctness`
- Model: `opencode-go/deepseek-v4.1-flash`
- Date: 2026-12-08T07:43:03.594Z
- Policy OK: yes

## Summary

121 项 pytest 全绿，clothbench validate 5/5 通过；默认 120 帧 hanging 场景约 14–20 秒完成，五个求解器均为 120/120 收敛并生成 metrics.csv、timing.csv、summary.json、report.html，同一命令两次运行的 metrics.csv 与 report.html 字节一致，提交的 site/docs 快照也与新运行一致。独立重建 A_ff 后，matrix-free apply 与稠密矩阵最大差 1.8e-12、对称差 0、最小特征值 224.3，手写 Cholesky 与 numpy.linalg.solve 差 5.0e-16，CG 与稠密解差 4.6e-14；120 帧 pin drift 为 0，drape 能量对五个求解器均单调下降，20×20 上 Jacobi 迭代 259–300 而 CG 为 20–23；干净副本 pytest 121 通过，wheel 含三个 TOML，venv 安装后运行与 validate 均成功。计划中的功能、CLI、报告、Policy 插拔点与验收标准均已实现，未发现阻塞性缺陷；剩余为非阻塞的边界与文档问题，已在 non_blocking 中列明。

## Tests

- `python -m pytest -q` — **pass**
  
  ```
  121 passed in 24.36s
  ```
- `python -m clothbench validate` — **pass**
  
  ```
  all 5 checks passed
  ```
- `clothbench run --scene hanging --frames 120 --out out_review/a` — **pass**
  
  ```
  exit 0; 14.1s; jacobi/gs/sor/cg/pcg all 120/120 converged; metrics.csv, timing.csv, summary.json, report.html written
  ```
- `clothbench run --scene hanging --frames 120 --out out_review/b; cmp out_review/a/metrics.csv out_review/b/metrics.csv; cmp out_review/a/report.html out_review/b/report.html` — **pass**
  
  ```
  metrics.csv and report.html byte-identical; both also match committed site/index.html and docs/report-hanging.html
  ```
- `cd out_review/cleanrepo && python -m pytest -q` — **pass**
  
  ```
  121 passed in 23.19s from a clean source-only copy
  ```
- `PIP_NO_INDEX=1 out_review/venv/Scripts/python -m pip install --no-build-isolation -e . && clothbench run --scene hanging --frames 5 --out q && clothbench validate` — **pass**
  
  ```
  install succeeded offline; four output files written; all 5 validation checks passed
  ```
- `clothbench run --scene hanging --frames 2 --solvers cg --tol 1e-30 --max-iter 1 --dense-limit 0 --out out_review/nonconv` — **pass**
  
  ```
  exit 0; warning on stderr; summary converged=false, frames_converged=0; metrics converged=false
  ```
- `clothbench run --scene hanging --frames 2 --solvers cg --max-iter 2 --policy adaptive --dense-limit 0 --out out_review/adapt` — **pass**
  
  ```
  exit 0; iterations=2 per frame; summary run.max_iterations=2
  ```
- `clothbench run --scene-file out_review/bad.toml --out out_review/badout` — **pass**
  
  ```
  exit 2; clean error: scene file is not valid UTF-8
  ```
- `python out_review/check.py` — **pass**
  
  ```
  apply vs dense 1.8e-12; symmetry 0; min eig 224.26; dense_solve vs numpy 5.0e-16; CG vs numpy 4.6e-14; 120-frame hanging all solvers 120/120 at 1e-8; drape energy monotone all five; 20x20 jacobi [259,285,300] vs cg [20,22,23]
  ```
- `python out_review/hard.py` — **pass**
  
  ```
  drape CG dense error max 4.77e-09 at tol 1e-8; recurrence-vs-true residual gap 3.6e-16; stress scenes finite or explicitly marked non-converged
  ```

## Blocking findings

- none

## Non-blocking findings

- src/clothbench/bench.py, src/clothbench/metrics.py, src/clothbench/report.py: SolveResult.finite is never consumed by the harness. A custom solver returning NaN produces a summary with nulls and converged=false, but the report's mesh chart contains literal 'nan' SVG coordinates (confirmed with a custom NaNSolver); the documented finite flag therefore does not protect the primary HTML output. Fix: record finite per frame, mark or skip non-finite variants, and filter/annotate non-finite mesh coordinates.
- src/clothbench/report.py: The configuration table displays the requested fixed-policy count rather than the effective one: with --policy fixed --policy-iterations 1000 --max-iter 5, the run performs 5 iterations but report.html says 'fixed (1000 iterations)' (summary.json likewise stores policy_iterations=1000). Fix: display min(policy_iterations, max_iterations), or label the value as requested.
- src/clothbench/cli.py: --report-name only rejects path separators; --report-name metrics.csv is accepted and overwrites the deterministic metrics.csv with HTML (confirmed). Fix: reject the reserved metrics.csv, timing.csv and summary.json names, ideally case-insensitively on Windows.
- src/clothbench/bench.py, src/clothbench/cli.py: --solvers cg,cg is accepted and creates duplicate variants and duplicate report series, while build_summary collapses both into one summary key ('cg:cold'). Fix: reject or deduplicate solver names before running.
- src/clothbench/scene.py: --scene with a non-existent path (for example no/such/file.toml) reports 'unknown built-in scene' instead of a file-not-found error because resolve_scene falls through to load_builtin. The available built-in list is still shown, but the message is misleading. Fix: report a missing scene path explicitly.
- BUILD.md, README.md: BUILD.md reports a 115,330-byte report and a 5.92 s quickstart; the current code and committed snapshot produce 115,466 bytes and 14–20 s on this same machine, so the log is stale. BUILD.md also verifies the offline install with --no-build-isolation, while README.md's install command uses default build isolation, which fails with PIP_NO_INDEX=1 because setuptools>=68 cannot be fetched (confirmed). Document the offline workaround or align the README command.
- README.md: The Features bullet reads as if metrics.csv, summary.json and report.html are all byte-deterministic, but summary.json contains wall-clock timing statistics and is not byte-identical across runs. Later sections clarify that only metrics.csv is deterministic and times are machine-specific; the bullet could be read the wrong way.
- src/clothbench/solvers.py: The _ColouredRelaxation docstring still says 'red-black (4-colour)' although the implementation and all other documentation use five colour classes. Fix the stale docstring.
- tests/test_report.py, tests/test_stepper.py: test_report_escapes_scene_names uses an 'or' alternative that could pass on some partial escaping bugs, and test_warm_start_produces_a_finite_trajectory asserts largely trivial properties (iterations >= 0, zero pin drift). The implementation is correct and other tests cover the behavior, but these are weaker than the rest of the suite.

## Checked

- Read all source modules (mesh, scene, operators, solvers, stepper, policy, bench, metrics, report, cli, __init__, __main__), all 9 test files, pyproject, CI workflow, three TOML scenes, README, BUILD, CHANGELOG, FIXES, CONTRIBUTING, SECURITY, PLAN, PROJECT.json, site and docs snapshots.
- Ran python -m pytest -q (121 passed), clothbench validate (5/5), the 120-frame hanging quickstart (14.1 s, all five 120/120, four outputs), a second run plus cmp (metrics.csv and report.html byte-identical, matching committed snapshots).
- Ran a clean source-only copy with pytest (121 passed), built a wheel and verified scenes/*.toml are packaged, created a venv with numpy/pytest available and installed with PIP_NO_INDEX=1 --no-build-isolation (offline install and run succeeded).
- Independently assembled A_ff and compared it with system.apply: max abs 1.8e-12, symmetry 0, min eigenvalue 224.26; dense_solve vs numpy.linalg.solve 5.0e-16; CG vs numpy 4.6e-14; true vs recurrence residual gap 3.6e-16.
- Ran 120-frame hanging with all five solvers at tol 1e-8 (all converged, pin drift exactly 0, pinned positions equal rest), and drape 120-frame energy checks for all five solvers at tol 1e-6 and 1e-8 (energy strictly decreasing; Jacobi at 1e-8 is correctly flagged non-converged).
- Verified 20x20 hanging CG vs Jacobi measured iterations [20,22,23] vs [259,285,300]; tested 2x2/2x3/3x2/4x4 grids against numpy.linalg.solve, a no-pin scene, high-stiffness/small-dt and soft/large-dt stress scenes.
- Verified non-converged frames are marked converged=false with a CLI warning and exit 0, adaptive policy respects --max-iter, non-UTF-8 scene files return exit 2 with a clean error, and --report-name traversal is rejected.
- Checked report self-containment (no script/link/iframe, only the SVG namespace URL), SVG well-formedness and escaping, LF endings, no absolute local paths in committed files, no network imports, and no timestamps in deterministic outputs.
- Checked CLI option table, scene format, PIN/SPD handling, solve_ms exclusivity (test and code), summary schema, CSV columns, and the plan's feature/acceptance-criterion mapping; identified the non-blocking edge cases listed above.

## Raw review output

```text
<<<LITTLETREE_REVIEW>>>
{
  "verdict": "pass",
  "summary": "121 项 pytest 全绿，clothbench validate 5/5 通过；默认 120 帧 hanging 场景约 14–20 秒完成，五个求解器均为 120/120 收敛并生成 metrics.csv、timing.csv、summary.json、report.html，同一命令两次运行的 metrics.csv 与 report.html 字节一致，提交的 site/docs 快照也与新运行一致。独立重建 A_ff 后，matrix-free apply 与稠密矩阵最大差 1.8e-12、对称差 0、最小特征值 224.3，手写 Cholesky 与 numpy.linalg.solve 差 5.0e-16，CG 与稠密解差 4.6e-14；120 帧 pin drift 为 0，drape 能量对五个求解器均单调下降，20×20 上 Jacobi 迭代 259–300 而 CG 为 20–23；干净副本 pytest 121 通过，wheel 含三个 TOML，venv 安装后运行与 validate 均成功。计划中的功能、CLI、报告、Policy 插拔点与验收标准均已实现，未发现阻塞性缺陷；剩余为非阻塞的边界与文档问题，已在 non_blocking 中列明。",
  "tests": [
    {
      "command": "python -m pytest -q",
      "status": "pass",
      "output": "121 passed in 24.36s"
    },
    {
      "command": "python -m clothbench validate",
      "status": "pass",
      "output": "all 5 checks passed"
    },
    {
      "command": "clothbench run --scene hanging --frames 120 --out out_review/a",
      "status": "pass",
      "output": "exit 0; 14.1s; jacobi/gs/sor/cg/pcg all 120/120 converged; metrics.csv, timing.csv, summary.json, report.html written"
    },
    {
      "command": "clothbench run --scene hanging --frames 120 --out out_review/b; cmp out_review/a/metrics.csv out_review/b/metrics.csv; cmp out_review/a/report.html out_review/b/report.html",
      "status": "pass",
      "output": "metrics.csv and report.html byte-identical; both also match committed site/index.html and docs/report-hanging.html"
    },
    {
      "command": "cd out_review/cleanrepo && python -m pytest -q",
      "status": "pass",
      "output": "121 passed in 23.19s from a clean source-only copy"
    },
    {
      "command": "PIP_NO_INDEX=1 out_review/venv/Scripts/python -m pip install --no-build-isolation -e . && clothbench run --scene hanging --frames 5 --out q && clothbench validate",
      "status": "pass",
      "output": "install succeeded offline; four output files written; all 5 validation checks passed"
    },
    {
      "command": "clothbench run --scene hanging --frames 2 --solvers cg --tol 1e-30 --max-iter 1 --dense-limit 0 --out out_review/nonconv",
      "status": "pass",
      "output": "exit 0; warning on stderr; summary converged=false, frames_converged=0; metrics converged=false"
    },
    {
      "command": "clothbench run --scene hanging --frames 2 --solvers cg --max-iter 2 --policy adaptive --dense-limit 0 --out out_review/adapt",
      "status": "pass",
      "output": "exit 0; iterations=2 per frame; summary run.max_iterations=2"
    },
    {
      "command": "clothbench run --scene-file out_review/bad.toml --out out_review/badout",
      "status": "pass",
      "output": "exit 2; clean error: scene file is not valid UTF-8"
    },
    {
      "command": "python out_review/check.py",
      "status": "pass",
      "output": "apply vs dense 1.8e-12; symmetry 0; min eig 224.26; dense_solve vs numpy 5.0e-16; CG vs numpy 4.6e-14; 120-frame hanging all solvers 120/120 at 1e-8; drape energy monotone all five; 20x20 jacobi [259,285,300] vs cg [20,22,23]"
    },
    {
      "command": "python out_review/hard.py",
      "status": "pass",
      "output": "drape CG dense error max 4.77e-09 at tol 1e-8; recurrence-vs-true residual gap 3.6e-16; stress scenes finite or explicitly marked non-converged"
    }
  ],
  "blocking": [],
  "non_blocking": [
    {
      "file": "src/clothbench/bench.py, src/clothbench/metrics.py, src/clothbench/report.py",
      "issue": "SolveResult.finite is never consumed by the harness. A custom solver returning NaN produces a summary with nulls and converged=false, but the report's mesh chart contains literal 'nan' SVG coordinates (confirmed with a custom NaNSolver); the documented finite flag therefore does not protect the primary HTML output. Fix: record finite per frame, mark or skip non-finite variants, and filter/annotate non-finite mesh coordinates."
    },
    {
      "file": "src/clothbench/report.py",
      "issue": "The configuration table displays the requested fixed-policy count rather than the effective one: with --policy fixed --policy-iterations 1000 --max-iter 5, the run performs 5 iterations but report.html says 'fixed (1000 iterations)' (summary.json likewise stores policy_iterations=1000). Fix: display min(policy_iterations, max_iterations), or label the value as requested."
    },
    {
      "file": "src/clothbench/cli.py",
      "issue": "--report-name only rejects path separators; --report-name metrics.csv is accepted and overwrites the deterministic metrics.csv with HTML (confirmed). Fix: reject the reserved metrics.csv, timing.csv and summary.json names, ideally case-insensitively on Windows."
    },
    {
      "file": "src/clothbench/bench.py, src/clothbench/cli.py",
      "issue": "--solvers cg,cg is accepted and creates duplicate variants and duplicate report series, while build_summary collapses both into one summary key ('cg:cold'). Fix: reject or deduplicate solver names before running."
    },
    {
      "file": "src/clothbench/scene.py",
      "issue": "--scene with a non-existent path (for example no/such/file.toml) reports 'unknown built-in scene' instead of a file-not-found error because resolve_scene falls through to load_builtin. The available built-in list is still shown, but the message is misleading. Fix: report a missing scene path explicitly."
    },
    {
      "file": "BUILD.md, README.md",
      "issue": "BUILD.md reports a 115,330-byte report and a 5.92 s quickstart; the current code and committed snapshot produce 115,466 bytes and 14–20 s on this same machine, so the log is stale. BUILD.md also verifies the offline install with --no-build-isolation, while README.md's install command uses default build isolation, which fails with PIP_NO_INDEX=1 because setuptools>=68 cannot be fetched (confirmed). Document the offline workaround or align the README command."
    },
    {
      "file": "README.md",
      "issue": "The Features bullet reads as if metrics.csv, summary.json and report.html are all byte-deterministic, but summary.json contains wall-clock timing statistics and is not byte-identical across runs. Later sections clarify that only metrics.csv is deterministic and times are machine-specific; the bullet could be read the wrong way."
    },
    {
      "file": "src/clothbench/solvers.py",
      "issue": "The _ColouredRelaxation docstring still says 'red-black (4-colour)' although the implementation and all other documentation use five colour classes. Fix the stale docstring."
    },
    {
      "file": "tests/test_report.py, tests/test_stepper.py",
      "issue": "test_report_escapes_scene_names uses an 'or' alternative that could pass on some partial escaping bugs, and test_warm_start_produces_a_finite_trajectory asserts largely trivial properties (iterations >= 0, zero pin drift). The implementation is correct and other tests cover the behavior, but these are weaker than the rest of the suite."
    }
  ],
  "checked": [
    "Read all source modules (mesh, scene, operators, solvers, stepper, policy, bench, metrics, report, cli, __init__, __main__), all 9 test files, pyproject, CI workflow, three TOML scenes, README, BUILD, CHANGELOG, FIXES, CONTRIBUTING, SECURITY, PLAN, PROJECT.json, site and docs snapshots.",
    "Ran python -m pytest -q (121 passed), clothbench validate (5/5), the 120-frame hanging quickstart (14.1 s, all five 120/120, four outputs), a second run plus cmp (metrics.csv and report.html byte-identical, matching committed snapshots).",
    "Ran a clean source-only copy with pytest (121 passed), built a wheel and verified scenes/*.toml are packaged, created a venv with numpy/pytest available and installed with PIP_NO_INDEX=1 --no-build-isolation (offline install and run succeeded).",
    "Independently assembled A_ff and compared it with system.apply: max abs 1.8e-12, symmetry 0, min eigenvalue 224.26; dense_solve vs numpy.linalg.solve 5.0e-16; CG vs numpy 4.6e-14; true vs recurrence residual gap 3.6e-16.",
    "Ran 120-frame hanging with all five solvers at tol 1e-8 (all converged, pin drift exactly 0, pinned positions equal rest), and drape 120-frame energy checks for all five solvers at tol 1e-6 and 1e-8 (energy strictly decreasing; Jacobi at 1e-8 is correctly flagged non-converged).",
    "Verified 20x20 hanging CG vs Jacobi measured iterations [20,22,23] vs [259,285,300]; tested 2x2/2x3/3x2/4x4 grids against numpy.linalg.solve, a no-pin scene, high-stiffness/small-dt and soft/large-dt stress scenes.",
    "Verified non-converged frames are marked converged=false with a CLI warning and exit 0, adaptive policy respects --max-iter, non-UTF-8 scene files return exit 2 with a clean error, and --report-name traversal is rejected.",
    "Checked report self-containment (no script/link/iframe, only the SVG namespace URL), SVG well-formedness and escaping, LF endings, no absolute local paths in committed files, no network imports, and no timestamps in deterministic outputs.",
    "Checked CLI option table, scene format, PIN/SPD handling, solve_ms exclusivity (test and code), summary schema, CSV columns, and the plan's feature/acceptance-criterion mapping; identified the non-blocking edge cases listed above."
  ],
  "policy_ok": true
}
<<<END_LITTLETREE_REVIEW>>>

```
