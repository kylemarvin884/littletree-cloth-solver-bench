# Cloth Solver Bench：布料仿真迭代求解器基准台 v1.0.0

一个离线、确定性的 Python 开发者工具，用同一套质量-弹簧布料场景与隐式欧拉推进，对 Jacobi、Gauss-Seidel、SOR、CG、PCG 五类迭代求解器做逐帧基准：记录迭代次数、相对残差、与稠密直接解的真实误差、耗时、钉住点漂移与机械能，并输出 CSV、JSON 汇总和自包含 SVG 报告。它同时提供 Policy 插拔点，让自研或学习型求解器能与经典基线在同一标尺下比较，但不训练模型、不复现论文指标。

## Highlights

- 可配置的质量-弹簧布料场景（结构/剪切/弯曲弹簧、钉住点、重力、阻尼、时间步），用 TOML 声明且确定性生成
- 五个统一接口的迭代求解器（Jacobi、GS、SOR、CG、PCG-Jacobi），支持冷启动与热启动、容差与最大迭代数
- 逐帧基准度量：迭代数、相对残差、对稠密直接解的真实误差、耗时、钉住点漂移、机械能
- 一条命令生成 metrics.csv、summary.json 与自包含 SVG 的 HTML 报告（收敛曲线、每帧迭代数、能量曲线、末帧网格）
- Policy 插拔点，让自研或学习型求解器与经典基线在同一场景、同一容差下逐帧比较

## Quality gates

- `python -m pytest -q -p no:cacheprovider`: **pass**
- Round 1 `correctness`: **fail**
- Round 1 `correctness`: **fail**
- Round 1 `correctness`: **pass**
- Round 2 `security-product`: **pass**
- Round 3 `release-gate`: **pass**

- Full report: [REPORT.md](REPORT.md)
- Live site: https://kylemarvin884.github.io/littletree-cloth-solver-bench/

## Notes

This release was planned, built, and reviewed by LittleTree using a single locked model. The project is provided as-is under the repository license. See REPORT.md for sources, limitations, and the review trail.
