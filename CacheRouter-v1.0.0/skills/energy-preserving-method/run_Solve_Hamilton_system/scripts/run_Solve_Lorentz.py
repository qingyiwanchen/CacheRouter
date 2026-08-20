#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Dedicated MCP tool for executing the existing Lorentz-system solver.

Use this tool when the user asks to solve, simulate, calculate, or plot the
Lorentz charged-particle system using BDLI, Boris, or RK4.
中文：当用户说“调用 run_Solve_Lorentz 工具”或“使用 RK4、BDLI、Boris
求解 Lorentz/洛伦兹带电粒子系统”时，必须调用本工具。

This tool executes the existing coding_test/Solve_Lorentz.py implementation.
Do not recreate the numerical algorithm in new code.

When the user specifies one numerical method, execute only that method.
Do not additionally run RK4 or another comparison method unless the user
explicitly requests a comparison.
"""
import argparse
import json
import traceback
import sys
from pathlib import Path
PROJECT_ROOT = Path(__file__).resolve().parents[4]
CODING_TEST = PROJECT_ROOT / "coding_test"

sys.path.insert(0, str(CODING_TEST))

from Solve_Lorentz import solve_Lorentz, plot_result


def run_Solve_Lorentz(method='BORIS', h=0.3141592653589793, T=607.2698599389071):
    """
    Execute the existing Lorentz solver by directly calling
    solve_Lorentz() and plot_result() from coding_test/Solve_Lorentz.py.

    Do not recreate the numerical algorithm.

    Parameters
    ----------
    method : str, default "BORIS"
        Numerical method: "BDLI", "BORIS", or "RK4".
    h : str, default "0.3141592653589793"
        Time step (π/10).
    T : str, default "607.2698599389071"
        Terminal time (1933·π/10).

    """
    try:
        result = solve_Lorentz(
            h=h,
            T=T,
            method=method
        )

        plot_result(
            result=result,
            phase=(0,1),
            variable_names=("x", "y", "z", "vx", "vy", "vz"),
            show=False,
        )

        return (
            f"✅ Lorentz system solved successfully using the {method} method.\n\n"

            f"## Results Summary\n\n"
            f"| Parameter | Value |\n"
            f"|---|---|\n"
            f"| System | Lorentz (Hamiltonian) |\n"
            f"| Method | {method} |\n"
            f"| Time step (h) | {h} |\n"
            f"| Terminal time (T) | {T} |\n"
        )

    except Exception as e:
        return (
            f"❌ Lorentz solver failed:\n"
            f"{type(e).__name__}: {e}"
        )

def main():
    parser = argparse.ArgumentParser(
        description=(
            "Dedicated tool for executing the existing Lorentz-system solver "
            "coding_test/Solve_Lorentz.py. Use this tool whenever the user asks "
            "to solve, simulate, calculate, or plot the Lorentz charged-particle "
            "system with BDLI, Boris, or RK4. Do not recreate or reimplement the "
            "algorithm in new code. When the user requests one method, call this "
            "tool exactly once with that method. Do not additionally run another "
            "method unless the user explicitly requests a comparison."
        ))
    parser.add_argument(
        "--method", 
        type=str, 
        choices=["BDLI", "BORIS", "RK4"],
        default="BORIS", 
        help=(
            "The single numerical method to execute. "
            "Use BDLI when the user requests BDLI, BORIS when the user requests "
            "RK4 only when the user requests RK4. Do not add a second "
            "method unless the user explicitly asks for a comparison."
        ))
    parser.add_argument(
        "--h", 
        type=float, 
        default=0.3141592653589793, 
        help=(
            "Time-step size h. Use the value specified by the user; otherwise "
            "use the default 0.3141592653589793."
        ))
    parser.add_argument(
        "--T", 
        type=float, 
        default=607.2698599389071, 
        help=(
            "Terminal integration time T. Use the value specified by the user; "
            "otherwise use the default 607.2698599389071."
        ))
    args = parser.parse_args()

    params = {
        "method": args.method,
        "h": args.h,
        "T": args.T
    }

    try:
        result = run_Solve_Lorentz(**params)
        print(json.dumps({"status": "success", "result": result}, ensure_ascii=False, indent=2))
    except Exception as e:
        error_msg = traceback.format_exc().split("\n")[-2] or str(e)
        print(json.dumps(
            {"status": "error", "message": error_msg}, 
            ensure_ascii=False))

if __name__ == "__main__":
    main()