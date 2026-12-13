#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Dedicated MCP tool for executing the existing Hénon–Heiles-system solver.

Use this tool when the user asks to solve, simulate, calculate, or plot the
Hénon–Heiles or Henon Heiles system using AVF or RK4.

This tool executes the existing coding_test/Solve_HH.py implementation.
Do not recreate the numerical algorithm in new code.

When the user specifies one numerical method, execute only that method.
Do not run another comparison method unless the user explicitly requests it.
"""
import argparse
import json
import traceback
import sys
from pathlib import Path
PROJECT_ROOT = Path(__file__).resolve().parents[4]
CODING_TEST = PROJECT_ROOT / "coding_test"

sys.path.insert(0, str(CODING_TEST))

from Solve_HH import solve_HH, plot_result

def run_Solve_HH(method='AVF', h=0.16, T=800):
    """
    Execute the existing Hénon–Heiles-system solver.

    Calls solve_HH() and plot_result() from
    coding_test/Solve_HH.py directly.

    Supported methods: AVF, RK4.

    Parameters
    ----------
    method : str
        Numerical method, "AVF" or "RK4". Default "AVF".
    h : float
        Time step size. Default 0.16.
    T : float
        Terminal time. Default 800.
     """
    try:
        result = solve_HH(
            h=h,
            T=T,
            method=method
        )

        plot_result(
            result,
            phase=(0, 2),
            variable_names=("q1", "q2", "p1", "p2"),
            show=False
        )

        return (
            f"✅ Hénon-Heiles system solved successfully using the {method} method.\n\n"

            f"## Results Summary\n\n"
            f"| Parameter | Value |\n"
            f"|---|---|\n"
            f"| System | Hénon-Heiles (Hamiltonian) |\n"
            f"| Method | {method} |\n"
            f"| Time step (h) | {h} |\n"
            f"| Terminal time (T) | {T} |\n"
        )

    except Exception as e:
        return (
            f"❌ Henon-Heiles solver failed:\n"
            f"{type(e).__name__}: {e}"
        )



def main():
    parser = argparse.ArgumentParser(
        description=(
            "Dedicated tool for executing the existing Hénon–Heiles-system "
            "solver coding_test/Solve_HH.py. Use this tool whenever the user "
            "asks to solve, simulate, calculate, or plot the Hénon–Heiles "
            "Hamiltonian system with AVF or RK4. Do not recreate or reimplement "
            "the algorithm in new code. When the user requests one method, call "
            "this tool exactly once with that method. Do not additionally run "
            "another method unless the user explicitly requests a comparison."
        )
    )

    parser.add_argument(
        "--method",
        type=str,
        choices=["AVF", "RK4"],
        default="AVF",
        help=(
            "The single numerical method to execute. "
            "Use AVF when the user requests AVF and RK4 only when the user "
            "requests RK4. Do not add a comparison method unless explicitly asked."
        ),
    )

    parser.add_argument(
        "--h",
        type=float,
        default=0.16,
        help=(
            "Time-step size h. Use the value specified by the user; "
            "otherwise use the default 0.16."
        ),
    )

    parser.add_argument(
        "--T",
        type=float,
        default=800.0,
        help=(
            "Terminal integration time T. Use the value specified by the user; "
            "otherwise use the default 800."
        ),
    )

    args = parser.parse_args()

    params = {
        "method": args.method,
        "h": args.h,
        "T": args.T,
    }

    try:
        result = run_Solve_HH(**params)
        print(json.dumps(
            {"status": "success", "result": result},
            ensure_ascii=False,
            indent=2,
        ))
    except Exception as e:
        error_msg = traceback.format_exc().split("\n")[-2] or str(e)
        print(json.dumps(
            {"status": "error", "message": error_msg},
            ensure_ascii=False,
        ))

if __name__ == "__main__":
    main()