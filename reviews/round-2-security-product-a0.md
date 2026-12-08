# Review round 2, attempt 0: Security, privacy, and product quality

- Verdict: **PASS**
- Lens: `security-product`
- Model: `opencode-go/deepseek-v4.1-flash`
- Date: 2026-12-08T07:53:19.031Z
- Policy OK: yes

## Summary

独立复核后未发现任何阻塞级安全、隐私或产品缺陷。全仓库扫描未发现硬编码密钥、令牌、私钥、cookie、个人数据、外连 URL、subprocess/urllib/pickle/eval 等危险调用；唯一运行时依赖是 NumPy（BSD 兼容），项目为完整 MIT 许可。生成的 report.html/site/docs 快照只含 SVG 命名空间 URL（不会发起请求），无 <script>/<link>/<iframe>、无追踪器、无时间戳；我用带 `<img onerror=...>` 的自定义求解器名做端到端渲染，报告仅出现转义后的 `&lt;img`，且 5 个内置 solver 颜色/虚线属性均来自固定常量，场景名又被 `[A-Za-z0-9][A-Za-z0-9_.-]{0,63}` 正则限制，XSS 面已闭合。场景 TOML 解析对 grid≤64×64/4096 顶点、frames≤100000、有限数值、未知键、越界/重复钉点全部校验；`--report-name` 拒绝 `/`、`\`、`..`、盘符与绝对路径（测试参数化覆盖）。README/BUILD/FIXES/CHANGELOG 与实现逐条比对：121 个 pytest 全部通过（实测 121 passed），`clothbench validate` 5/5 通过，默认 120 帧 hanging 运行 21.1s（<30s 验收线）且 5 个求解器 120/120 收敛，两次运行的 metrics.csv 与 report.html 字节一致，新生成的 report.html 与提交的 site/index.html、docs/report-hanging.html 完全字节相同，说明快照数字不是编造的；drape 场景下五个求解器的机械能均单调不增。站点为语义化单列布局，含 skip link、aria-labelledby、表格 caption/scope、SVG role=img+title/desc、640px 媒体查询与横向滚动表格，键盘与移动端可用，对比度（#047857/#b91c1c/#475569 等）均满足 AA。仅余若干非阻塞改进项：生成产物会写入用户指定的绝对场景路径、BUILD.md 中 report.html 字节数与实际不符、一处内部 docstring 仍写 4 色、`--report-name` 在完整基准跑完后才校验、报告均值列未注明含未收敛帧、窄屏图表刻度字号偏小。

## Tests

- `python -m pytest -q` — **pass**
  
  ```
  121 passed in 24.36s
  ```
- `python -m clothbench validate` — **pass**
  
  ```
  all 5 checks passed (SPD 294 DOFs; CG-dense 1.366e-14; pin drift 0.0e+00; metrics.csv byte-identical 945 bytes)
  ```
- `python -m clothbench run --scene hanging --frames 120 --out out-review` — **pass**
  
  ```
  5 solvers 120/120 converged; wrote metrics.csv, timing.csv, summary.json, report.html; real 21.1s
  ```
- `cmp out-review/report.html site/index.html` — **pass**
  
  ```
  identical (fresh run matches committed snapshot)
  ```
- `cmp out-review/metrics.csv out-review2/metrics.csv && cmp out-review/report.html out-review2/report.html` — **pass**
  
  ```
  METRICS_DETERMINISTIC / REPORT_DETERMINISTIC
  ```
- `python -c "<inject solver name '<img src=x onerror=alert(1)>' and render_report>"` — **pass**
  
  ```
  raw_img_in_report: False; escaped_present: True; script_tag: False
  ```
- `python -c "<drape 120 frames energy monotonicity for jacobi,gs,sor,cg,pcg>"` — **pass**
  
  ```
  all monotone=True; jacobi reported converged False at tol=1e-8 but energy still never increased
  ```
- `python -c "<render report/summary for a scene loaded from a temp path>"` — **pass**
  
  ```
  absolute temp path appears in report.html Configuration row and summary scene.source (non-blocking privacy note)
  ```

## Blocking findings

- none

## Non-blocking findings

- src/clothbench/report.py: 配置表显示 `scene.name (scene.source)`，对 `--scene-file` 用户会写入完整绝对路径（含用户名/临时目录）；summary.json 的 scene.source 同样如此。报告本身被设计为可分享产物，会无意泄露本机路径。
- BUILD.md: 第 86 行称 report.html 为 115,330 字节，实际（且与提交快照一致的）大小是 115,466 字节，属过时的可复核事实。
- src/clothbench/solvers.py: `_ColouredRelaxation` 的 docstring 写 "red-black (4-colour) GS/SOR"，而实现、README、报告均为 5 色独立集，内部文档自相矛盾。
- src/clothbench/cli.py: `--report-name` 的合法性校验发生在 run_benchmark 之后（cmd_run 第 170–177 行置后），非法名字会先白跑完整基准再报错，长场景上浪费数分钟。
- src/clothbench/report.py: 汇总表 "Iterations mean" 对全部帧求均值（含未收敛帧），而 summary.json 同时提供 mean_converged；表头/说明未点明这一差别，读者可能把预算耗尽帧计入平均。
- src/clothbench/report.py: 图表 SVG 在 360px 宽屏幕上按 760 宽 viewBox 整体缩放，12px 刻度文字实际约 5–6px，移动端可读性偏弱（数据表仍可横向滚动，功能不受影响）。

## Checked

- 全仓库（排除 .littletree/reviews/build 缓存）机密与敏感信息正则扫描：无密钥/令牌/私钥/cookie/个人数据命中
- src/clothbench 与 tests 的网络、子进程、反序列化、eval/exec 调用扫描：无 requests/urllib/socket/subprocess/pickle/yaml
- report.py 全部转义路径（_esc 用于标题、图例、刻度、SVG title、表格、配置 dl、页脚）与 site/docs 的外部资源扫描（仅 SVG xmlns，无 script/link/iframe）
- XSS 端到端验证：注册名为 `<img src=x onerror=alert(1)>` 的自定义求解器并渲染报告
- 路径穿越：cli._report_path 拒绝 ../、子目录、绝对路径与盘符；测试参数化覆盖；--scene 仅读取用户指定文件
- 场景 TOML 校验边界：4096 顶点、100000 帧、有限数值、未知/缺失键、越界与重复钉点、非 UTF-8 文件
- pyproject 依赖（numpy>=1.24,<3；pytest 仅 dev）与 LICENSE/SECURITY/CHANGELOG 许可证一致性
- README 与实现逐条比对：CLI 选项表、默认值、度量定义、5 色 GS/SOR、warm start、dense reference、121 测试数、site 快照镜像
- 确定性：同一命令两次运行 metrics.csv/report.html 字节一致；新报告与提交快照 cmp 相同；源码中无 random/uuid/datetime 进入确定性产物
- 数值冒烟：120 帧 hanging 运行 21.1s 且 5 个求解器全部收敛；validate 5/5；drape 五求解器机械能单调
- 站点可访问性复审：skip link、aria-labelledby 引用存在、table caption/th scope、SVG role=img+title/desc、lang=en、viewport、640px 媒体查询、色彩对比度

## Raw review output

```text
<<<LITTLETREE_REVIEW>>>
{
  "verdict": "pass",
  "summary": "独立复核后未发现任何阻塞级安全、隐私或产品缺陷。全仓库扫描未发现硬编码密钥、令牌、私钥、cookie、个人数据、外连 URL、subprocess/urllib/pickle/eval 等危险调用；唯一运行时依赖是 NumPy（BSD 兼容），项目为完整 MIT 许可。生成的 report.html/site/docs 快照只含 SVG 命名空间 URL（不会发起请求），无 <script>/<link>/<iframe>、无追踪器、无时间戳；我用带 `<img onerror=...>` 的自定义求解器名做端到端渲染，报告仅出现转义后的 `&lt;img`，且 5 个内置 solver 颜色/虚线属性均来自固定常量，场景名又被 `[A-Za-z0-9][A-Za-z0-9_.-]{0,63}` 正则限制，XSS 面已闭合。场景 TOML 解析对 grid≤64×64/4096 顶点、frames≤100000、有限数值、未知键、越界/重复钉点全部校验；`--report-name` 拒绝 `/`、`\\`、`..`、盘符与绝对路径（测试参数化覆盖）。README/BUILD/FIXES/CHANGELOG 与实现逐条比对：121 个 pytest 全部通过（实测 121 passed），`clothbench validate` 5/5 通过，默认 120 帧 hanging 运行 21.1s（<30s 验收线）且 5 个求解器 120/120 收敛，两次运行的 metrics.csv 与 report.html 字节一致，新生成的 report.html 与提交的 site/index.html、docs/report-hanging.html 完全字节相同，说明快照数字不是编造的；drape 场景下五个求解器的机械能均单调不增。站点为语义化单列布局，含 skip link、aria-labelledby、表格 caption/scope、SVG role=img+title/desc、640px 媒体查询与横向滚动表格，键盘与移动端可用，对比度（#047857/#b91c1c/#475569 等）均满足 AA。仅余若干非阻塞改进项：生成产物会写入用户指定的绝对场景路径、BUILD.md 中 report.html 字节数与实际不符、一处内部 docstring 仍写 4 色、`--report-name` 在完整基准跑完后才校验、报告均值列未注明含未收敛帧、窄屏图表刻度字号偏小。",
  "tests": [
    {"command": "python -m pytest -q", "status": "pass", "output": "121 passed in 24.36s"},
    {"command": "python -m clothbench validate", "status": "pass", "output": "all 5 checks passed (SPD 294 DOFs; CG-dense 1.366e-14; pin drift 0.0e+00; metrics.csv byte-identical 945 bytes)"},
    {"command": "python -m clothbench run --scene hanging --frames 120 --out out-review", "status": "pass", "output": "5 solvers 120/120 converged; wrote metrics.csv, timing.csv, summary.json, report.html; real 21.1s"},
    {"command": "cmp out-review/report.html site/index.html", "status": "pass", "output": "identical (fresh run matches committed snapshot)"},
    {"command": "cmp out-review/metrics.csv out-review2/metrics.csv && cmp out-review/report.html out-review2/report.html", "status": "pass", "output": "METRICS_DETERMINISTIC / REPORT_DETERMINISTIC"},
    {"command": "python -c \"<inject solver name '<img src=x onerror=alert(1)>' and render_report>\"", "status": "pass", "output": "raw_img_in_report: False; escaped_present: True; script_tag: False"},
    {"command": "python -c \"<drape 120 frames energy monotonicity for jacobi,gs,sor,cg,pcg>\"", "status": "pass", "output": "all monotone=True; jacobi reported converged False at tol=1e-8 but energy still never increased"},
    {"command": "python -c \"<render report/summary for a scene loaded from a temp path>\"", "status": "pass", "output": "absolute temp path appears in report.html Configuration row and summary scene.source (non-blocking privacy note)"}
  ],
  "blocking": [],
  "non_blocking": [
    {"file": "src/clothbench/report.py", "issue": "配置表显示 `scene.name (scene.source)`，对 `--scene-file` 用户会写入完整绝对路径（含用户名/临时目录）；summary.json 的 scene.source 同样如此。报告本身被设计为可分享产物，会无意泄露本机路径。", "fix": "配置表只显示文件名（Path(source).name）或对非内置场景显示 `file` 而不显示路径，并在 README 说明；summary 中保留可机器读取字段时注明可能含本地路径。"},
    {"file": "BUILD.md", "issue": "第 86 行称 report.html 为 115,330 字节，实际（且与提交快照一致的）大小是 115,466 字节，属过时的可复核事实。", "fix": "更新为 115,466 字节，或改为不记录具体字节数。"},
    {"file": "src/clothbench/solvers.py", "issue": "`_ColouredRelaxation` 的 docstring 写 \"red-black (4-colour) GS/SOR\"，而实现、README、报告均为 5 色独立集，内部文档自相矛盾。", "fix": "把 docstring 改为 five-colour sweep，与 mesh.py/README 一致。"},
    {"file": "src/clothbench/cli.py", "issue": "`--report-name` 的合法性校验发生在 run_benchmark 之后（cmd_run 第 170–177 行置后），非法名字会先白跑完整基准再报错，长场景上浪费数分钟。", "fix": "在调用 run_benchmark 前先校验 report_name 并解析出 report_path。"},
    {"file": "src/clothbench/report.py", "issue": "汇总表 \"Iterations mean\" 对全部帧求均值（含未收敛帧），而 summary.json 同时提供 mean_converged；表头/说明未点明这一差别，读者可能把预算耗尽帧计入平均。", "fix": "在 caption 中注明“mean includes every frame”，或增加 mean_converged 列。"},
    {"file": "src/clothbench/report.py", "issue": "图表 SVG 在 360px 宽屏幕上按 760 宽 viewBox 整体缩放，12px 刻度文字实际约 5–6px，移动端可读性偏弱（数据表仍可横向滚动，功能不受影响）。", "fix": "窄屏时提高 SVG 字号/减少刻度数量，或为图表提供可展开的数值表。"}
  ],
  "checked": [
    "全仓库（排除 .littletree/reviews/build 缓存）机密与敏感信息正则扫描：无密钥/令牌/私钥/cookie/个人数据命中",
    "src/clothbench 与 tests 的网络、子进程、反序列化、eval/exec 调用扫描：无 requests/urllib/socket/subprocess/pickle/yaml",
    "report.py 全部转义路径（_esc 用于标题、图例、刻度、SVG title、表格、配置 dl、页脚）与 site/docs 的外部资源扫描（仅 SVG xmlns，无 script/link/iframe）",
    "XSS 端到端验证：注册名为 `<img src=x onerror=alert(1)>` 的自定义求解器并渲染报告",
    "路径穿越：cli._report_path 拒绝 ../、子目录、绝对路径与盘符；测试参数化覆盖；--scene 仅读取用户指定文件",
    "场景 TOML 校验边界：4096 顶点、100000 帧、有限数值、未知/缺失键、越界与重复钉点、非 UTF-8 文件",
    "pyproject 依赖（numpy>=1.24,<3；pytest 仅 dev）与 LICENSE/SECURITY/CHANGELOG 许可证一致性",
    "README 与实现逐条比对：CLI 选项表、默认值、度量定义、5 色 GS/SOR、warm start、dense reference、121 测试数、site 快照镜像",
    "确定性：同一命令两次运行 metrics.csv/report.html 字节一致；新报告与提交快照 cmp 相同；源码中无 random/uuid/datetime 进入确定性产物",
    "数值冒烟：120 帧 hanging 运行 21.1s 且 5 个求解器全部收敛；validate 5/5；drape 五求解器机械能单调",
    "站点可访问性复审：skip link、aria-labelledby 引用存在、table caption/th scope、SVG role=img+title/desc、lang=en、viewport、640px 媒体查询、色彩对比度"
  ],
  "policy_ok": true
}
<<<END_LITTLETREE_REVIEW>>>

```
