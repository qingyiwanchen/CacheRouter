# -*- coding: utf-8 -*-
"""
Lorentz system solved by BDLI or BORIS or RK4 method.

Two ways of use
---------------
1. Call from another Python file::

       from Solve_Lorentz import solve_Lorentz, plot_result

       result = solve_Lorentz(np.pi / 10, 1933 * np.pi / 10, "BORIS")
       plot_result(result, variable_names=VARIABLE_NAMES)

2. Pass arguments through the terminal::

       python Solve_Lorentz.py --h 0.03 --T 300 --method BORIS
       python Solve_Lorentz.py --h 0.03 --T 300 --method BDLI
       python Solve_Lorentz.py --h 0.03 --T 300 --method RK4

State-vector order: [x, y, z, vx, vy, vz].
"""

import argparse
import time
from pathlib import Path


import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


# ----------------------------------------------------------------------
# Default parameters
SCRIPT_DIR = Path(__file__).resolve().parent
# When this file is placed in the project's coding_test directory,
# images are saved under the parent project's Data directory.
PROJECT_DIR = SCRIPT_DIR.parent
DEFAULT_OUTPUT_DIR = (
    PROJECT_DIR
    / "Data"
    / "energy_preserving_method"
    / "Lorentz"
)

DEFAULT_H = np.pi / 10
DEFAULT_T = 1933 * DEFAULT_H
# position + speed
DEFAULT_Y0 = np.array(
    [0.0, 1.0, 0.0, 0.1, 0.01, 0.0],
    dtype=float,
)
VARIABLE_NAMES = ["x", "y", "z", "vx", "vy", "vz"]

# Electric-field strength in E = ALPHA * (x, y, 0) / R^3.
ALPHA = 0.01

# Fixed-point iteration parameters used by BDLI.
BDLI_MAX_ITER = 100
BDLI_TOL = 1.0e-16

###############-- System --###############################  
def E(u):
    """Electric field E(x) = 0.01/R^3 * [x, y, 0]."""
    u = np.asarray(u, dtype=float).reshape(3)
    x, y = u[0], u[1]
    R=np.sqrt(x**2+y**2)
    return 0.01 / R**3 * np.array([x, y, 0.0])

def B(u):
    """Magnetic field B(x) = R * [0, 0, 1]."""
    x, y = u[0], u[1]
    R=np.sqrt(x**2+y**2)
    return np.array([0.0, 0.0, 1.0], dtype=float)

# Lorentz differential equation
def lorentz_rhs(state):
    """
    Right-hand side of the Lorentz system.
    dx/dt = v
    dv/dt = E(x) + v × B(x)
    """
    state = np.asarray(state, dtype=float).reshape(6)
    u = state[:3]
    v = state[3:]
    acceleration = E(u) + np.cross(v,B(u),)
    return np.concatenate((v, acceleration))


############-- Numerical methods --################
def BDLI(
    f,
    y0,
    h,
    maxnumber,
    max_iter=BDLI_MAX_ITER,
    tol=BDLI_TOL,
):
    """
    Five-node Boole discrete-line-integral method.
    The implicit equation is solved by fixed-point iteration.  The Boole
    quadrature weights are 7, 32, 12, 32 and 7.
    """
    y0 = np.asarray(y0, dtype=float).reshape(-1)
    y_values = [y0.copy()]

    for step in range(1, maxnumber):
        yn = y_values[-1]

        # Explicit-Euler value is used as the initial guess for y_(n+1).
        ym = yn + h * np.asarray(f(yn), dtype=float).reshape(-1)

        for iteration in range(1, max_iter + 1):
            y_new = yn + h / 90.0 * (
                7.0 * np.asarray(f(yn), dtype=float)
                + 32.0 * np.asarray(f((3.0 * yn + ym) / 4.0), dtype=float)
                + 12.0 * np.asarray(f((yn + ym) / 2.0), dtype=float)
                + 32.0 * np.asarray(f((yn + 3.0 * ym) / 4.0), dtype=float)
                + 7.0 * np.asarray(f(ym), dtype=float)
            )

            error = np.linalg.norm(y_new - ym)
            ym = y_new

            if error < tol:
                break
        else:
            raise RuntimeError(
                "BDLI fixed-point iteration did not converge at "
                f"step {step}. Last error={error:.3e}. "
                "Try reducing h or increasing max_iter."
            )

        y_values.append(ym.copy())
    return np.asarray(y_values)

def Boris(f, y0, h, maxnumber):
    """
    Boris-type charged-particle method used in the original code.
    Boris directly calls E() and B().
    """
    del f
    y0 = np.asarray(y0, dtype=float).reshape(6)
    y_values = [y0.copy()]

    for _ in range(1, maxnumber):
        yn = y_values[-1]
        u = yn[:3]
        v = yn[3:]

        Ea = E(u)
        Ba = B(u)
        b1, b2, b3 = Ba

        c1 = np.array([
                [1.0 / h, -b3 / 2.0, b2 / 2.0],
                [b3 / 2.0, 1.0 / h, -b1 / 2.0],
                [-b2 / 2.0, b1 / 2.0, 1.0 / h],
        ])

        c2 = np.array([
                [1.0 / h, b3 / 2.0, -b2 / 2.0],
                [-b3 / 2.0, 1.0 / h, b1 / 2.0],
                [b2 / 2.0, -b1 / 2.0, 1.0 / h],
        ])

        # Electric half step -> Ba rotation -> Ea half step.
        v_minus = v + 0.5 * h * Ea
        v_plus = np.linalg.solve(c1, c2 @ v_minus)
        va = v_plus + 0.5 * h * Ea
        ua = u + h * va

        y_values.append(np.concatenate((ua, va)))

    return np.asarray(y_values)

def RK4(f ,y0 ,h ,maxnumber):
    y0=np.asarray(y0,dtype=float).reshape(-1)
    y_values=[y0.copy()]

    for t in range(1,maxnumber):
        yn=y_values[-1]

        k1=np.asarray(f(yn),dtype=float).reshape(-1)
        k2=np.asarray(f(yn+1/2*h*k1),dtype=float).reshape(-1)
        k3=np.asarray(f(yn+1/2*h*k2),dtype=float).reshape(-1)
        k4=np.asarray(f(yn+h*k3),dtype=float).reshape(-1)

        y_next=yn+h/6*(k1 + 2*k2 + 2*k3 + k4)
        y_values.append(y_next)

    return np.asarray(y_values)

METHODS = {
    "BDLI": BDLI,
    "BORIS": Boris,
    "RK4":RK4
}

def get_method(method_name):
    normalized_name = str(method_name).strip().upper()

    if normalized_name not in METHODS:
        available_methods = ", ".join(METHODS.keys())
        raise ValueError(
            f"support method：{method_name}。"
            f"optional method：{available_methods}"
        )

    return METHODS[normalized_name]

########################################################
#  Conserved/approximately conserved physical quantities
def energy(state):
    """H = 1/2 |v|^2 + ALPHA/R."""
    state = np.asarray(state, dtype=float).reshape(6)
    R=np.sqrt(state[0]**2+state[1]**2)
    v = state[3:]
    return 0.5 * np.dot(v, v) + 0.01 / R

def magnetic_moment(state):
    """Magnetic moment mu = (vx^2 + vy^2)/(2R)."""
    state = np.asarray(state, dtype=float).reshape(6)
    R=np.sqrt(state[0]**2+state[1]**2)
    vx, vy = state[3], state[4]
    return (vx**2 + vy**2) / (2.0 * R)

def angular_momentum(state):
    """Generalized angular momentum P = x*vy - y*vx + R^3/3."""
    state = np.asarray(state, dtype=float).reshape(6)
    x, y = state[0], state[1]
    vx, vy = state[3], state[4]
    R=np.sqrt(state[0]**2+state[1]**2)
    return x * vy - y * vx + R**3 / 3.0


#################################################
# General solver and Lorentz interface
def solve_system(method, f, y0, h=DEFAULT_H, T=DEFAULT_T):
    """
    Solve from t=0 to t=T and calculate invariant errors.
    T/h must be an integer so that the last numerical point is exactly at T.
    """
    if h <= 0:
        raise ValueError("h must be greater than 0.")
    if T <= 0:
        raise ValueError("T must be greater than 0.")

    steps_float = T / h
    n_steps = int(round(steps_float))

    if not np.isclose(steps_float, n_steps, rtol=1e-13, atol=1e-13):
        raise ValueError(
            f"T/h must be an integer, but T/h={steps_float}. "
            "Please adjust h or T."
        )

    maxnumber = n_steps + 1
    t_values = np.arange(maxnumber, dtype=float) * h # 0,h,2h,...T

    y_num = method(
        f=f,
        y0=np.asarray(y0, dtype=float),
        h=h,
        maxnumber=maxnumber,
    )

    H_num = np.asarray([energy(state) for state in y_num], dtype=float)
    mu_num = np.asarray([magnetic_moment(state) for state in y_num], dtype=float)
    P_num = np.asarray([angular_momentum(state) for state in y_num], dtype=float)

    # The original programs plotted absolute changes from the initial values.
    error_H = np.abs(H_num - H_num[0])
    error_mu = np.abs(mu_num - mu_num[0])
    error_P = np.abs(P_num - P_num[0])

    return {
        "method": method,
        "method_name": method.__name__,
        "y_num": y_num,
        "H_num": H_num,
        "mu_num": mu_num,
        "P_num": P_num,
        "error_H": error_H,
        "error_mu": error_mu,
        "error_P": error_P,
        "h": h,
        "T": T,
        "t": t_values,
        "n_steps": n_steps,
        "maxnumber": maxnumber,
    }


def solve_Lorentz(
    h=DEFAULT_H,
    T=DEFAULT_T,
    method="BORIS",
    y0=None,
):
    """
    Solve the Lorentz charged-particle system.
    ----------
    h : float
        Time step.
    T : float
        Terminal time.
    method : str
        Numerical method: "BDLI" or "BORIS".
    y0 : array-like, optional
        Initial state [x, y, z, vx, vy, vz].

    Examples
    --------
    result = solve_Lorentz(np.pi / 10, 1933 * np.pi / 10, "BORIS")
    result = solve_Lorentz(h=0.1, T=100.0, method="BDLI")
    """
    method_key = str(method).upper()

    if method_key not in METHODS:
        raise ValueError(
            f"Unknown method: {method}. Available methods: {list(METHODS)}"
        )

    if y0 is None:
        y0 = DEFAULT_Y0.copy()

    y0 = np.asarray(y0, dtype=float).reshape(-1)
    if y0.size != 6:
        raise ValueError(
            "y0 must contain six values: [x, y, z, vx, vy, vz]."
        )

    return solve_system(
        method=get_method(method_key),
        f=lorentz_rhs,
        y0=y0,
        h=h,
        T=T,
    )


#############-- Plot --#######################################
def plot_result(
    result,
    phase=(0, 1),
    variable_names=None,
    output_dir=DEFAULT_OUTPUT_DIR,
    show=True,
):
    """
    Save the phase trajectory, energy and invariant-error figures.

    phase
        Two component indices used by the phase trajectory.  The default
        (0, 1) draws x-y.
    """
    y_num = result["y_num"]
    t_values = result["t"]
    i, j = phase

    if variable_names is None:
        variable_names = VARIABLE_NAMES

    if not (0 <= i < y_num.shape[1] and 0 <= j < y_num.shape[1]):
        raise ValueError(
            f"phase indices must be between 0 and {y_num.shape[1] - 1}."
        )

    method_name = result["method_name"]
    save_dir = Path(output_dir) / method_name
    save_dir.mkdir(parents=True, exist_ok=True)

    saved_paths = {}

    # x-y or user-selected phase trajectory.
    fig_phase, ax_phase = plt.subplots()
    ax_phase.plot(
        y_num[:, i],
        y_num[:, j],
        label=method_name,
    )
    ax_phase.set_xlabel(variable_names[i])
    ax_phase.set_ylabel(variable_names[j])
    ax_phase.set_title("Lorentz Particle Trajectory")
    ax_phase.grid(True)
    ax_phase.legend()
    ax_phase.set_aspect("equal", adjustable="box")

    phase_path = save_dir / f"{method_name}_Phase.png"
    fig_phase.savefig(phase_path, bbox_inches="tight", dpi=300)
    saved_paths["phase"] = phase_path

    # Energy.
    fig_energy, ax_energy = plt.subplots()
    ax_energy.plot(t_values, result["H_num"])
    ax_energy.set_xlabel("t")
    ax_energy.set_ylabel("H")
    ax_energy.set_title("Energy")
    ax_energy.grid(True)

    energy_path = save_dir / f"{method_name}_Energy.png"
    fig_energy.savefig(energy_path, bbox_inches="tight", dpi=300)
    saved_paths["energy"] = energy_path

    # Energy, Ba-moment and generalized-angular-momentum errors.
    sample_steps = np.arange(
        start=10, 
        stop=result["maxnumber"],
        step=10,
        dtype=int,
    )
    if sample_steps.size == 0:
        sample_steps = np.arange(1, result["maxnumber"], dtype=int)

    # Exact zero cannot be shown on a logarithmic axis.  Use NaN only in
    # the plotted copies; the errors stored in result remain unchanged.
    error_P_plot = result["error_P"][sample_steps].copy()
    error_mu_plot = result["error_mu"][sample_steps].copy()
    error_H_plot = result["error_H"][sample_steps].copy()
    error_P_plot[error_P_plot <= 0.0] = np.nan
    error_mu_plot[error_mu_plot <= 0.0] = np.nan
    error_H_plot[error_H_plot <= 0.0] = np.nan

    fig_error, ax_error = plt.subplots()
    ax_error.plot(
        sample_steps,
        error_P_plot,
        "r:",
        linewidth=2,
        label="angular momentum P",
    )
    ax_error.plot(
        sample_steps,
        error_mu_plot,
        "k.",
        markersize=4,
        linewidth=1,
        label="Ba moment mu",
    )
    ax_error.plot(
        sample_steps,
        error_H_plot,
        "b-",
        linewidth=2,
        label="energy H",
    )

    ax_error.set_xlabel("time")
    ax_error.set_ylabel("error")
    ax_error.set_title("Invariant Errors")
    ax_error.set_yscale("log")
    ax_error.legend()
    ax_error.set_xlim(0, result["n_steps"])

    error_path = save_dir / f"{method_name}_Error.png"
    fig_error.savefig(error_path, bbox_inches="tight", dpi=300)
    saved_paths["error"] = error_path

    if show:
        plt.show()
    else:
        plt.close(fig_phase)
        plt.close(fig_energy)
        plt.close(fig_error)

    return saved_paths


# ----------------------------------------------------------------------
# Command-line interface
def parse_args():
    """Read parameters passed from the terminal."""
    parser = argparse.ArgumentParser(
        description=(
            "Solve the Lorentz charged-particle system and save its "
            "trajectory, energy and invariant-error figures."
        )
    )

    parser.add_argument(
        "--method",
        type=lambda value: value.strip().upper(),
        choices=["BDLI", "BORIS", "RK4"],
        default="BORIS",
        help="Numerical method: BDLI or BORIS or RK4; default is BORIS.",
    )
    parser.add_argument(
        "--h",
        type=float,
        default=DEFAULT_H,
        help=f"Time step; default is pi/10 = {DEFAULT_H}.",
    )
    parser.add_argument(
        "--T",
        type=float,
        default=DEFAULT_T,
        help=f"Terminal time; default is {DEFAULT_T}.",
    )
    parser.add_argument(
        "--phase",
        type=int,
        nargs=2,
        metavar=("I", "J"),
        default=(0, 1),
        help=(
            "Two state-component indices used for the phase trajectory; "
            "default is 0 1, namely x-y."
        ),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Image output directory; default is {DEFAULT_OUTPUT_DIR}.",
    )
    parser.add_argument(
        "--show",
        action="store_true",
        help="Display figures after saving them.",
    )

    return parser.parse_args()


def main():
    args = parse_args()

    start_time = time.process_time()

    result = solve_Lorentz(
        h=args.h,
        T=args.T,
        method=args.method,
    )

    elapsed = time.process_time() - start_time

    print(f"Calculation time: {elapsed:.6f} seconds")
    print(
        f"method={result['method_name']}, h={result['h']}, "
        f"T={result['T']}, steps={result['n_steps']}, "
        f"points={result['maxnumber']}"
    )

    saved_paths = plot_result(
        result=result,
        phase=tuple(args.phase),
        variable_names=VARIABLE_NAMES,
        output_dir=args.output_dir,
        show=True,
    )

    print("Image saved:")
    for name, path in saved_paths.items():
        print(f"  {name}: {path}")


if __name__ == "__main__":
    main()