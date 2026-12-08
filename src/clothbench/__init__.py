"""Cloth Solver Bench: a deterministic benchmark harness for cloth solvers.

The package simulates a regular-grid mass-spring cloth with implicit Euler and
solves the resulting symmetric positive-definite system each frame with
classic iterative solvers (Jacobi, Gauss-Seidel, SOR, CG, Jacobi-PCG).
"""

__version__ = "1.0.0"
__all__ = ["__version__"]
