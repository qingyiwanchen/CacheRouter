"""
Two ways of use：

1. Calling in other Python files：
       from Solve_HH_h_T_method import solve_HH, plot_result

       result = solve_HH(0.16, 800.0, "AVF")
       plot_result(result, variable_names=VARIABLE_NAMES)

2. Pass arguments via the terminal：
       python Solve_HH.py --h 0.16 --T 800 --method AVF
       python Solve_HH.py --h 0.16 --T 800 --method RK4
"""
import argparse
import numpy as np

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

import time
from pathlib import Path

# coding_test folder
SCRIPT_DIR = Path(__file__).parent
# harness-0725-1-english folder
PROJECT_DIR = SCRIPT_DIR.parent

DEFAULT_OUTPUT_DIR = (
    PROJECT_DIR
    / "Data"
    / "energy_preserving_method"
    / "HH"
)

DEFAULT_H = 0.16
DEFAULT_T = 800.0
DEFAULT_Y0 = np.array([0.1, -0.5, 0.0, 0.0], dtype=float)
VARIABLE_NAMES = ["q1", "q2", "p1", "p2"]

#####################-- function --##########
# ----------------RK4--------------------------------------------------
def RK4(f,y0,h,maxnumber):
    y0=np.asarray(y0,dtype=float).reshape(-1)
    y_values=[y0.copy()]

    for t in range(1,maxnumber):
        yn=y_values[-1]

        k1=np.asarray(f(yn),dtype=float).reshape(-1)
        k2=np.asarray(f(yn+0.5*h*k1),dtype=float).reshape(-1)
        k3=np.asarray(f(yn+0.5*h*k2),dtype=float).reshape(-1)
        k4=np.asarray(f(yn+h*k3),dtype=float).reshape(-1)

        y_next=yn+h/6.0*(k1 + 2.0*k2 + 2.0*k3 + k4)
        y_values.append(y_next)

    return np.asarray(y_values)

# ----------------AVF-------------------------------------------------
# AVF method using Simpson's quadrature for integral approximation
def AVF(f,y0,h,maxnumber,max_iter=100, tol=1e-15):
    y0=np.asarray(y0,dtype=float).reshape(-1)
    y_values=[y0.copy()]

    for _ in range(1,maxnumber):
        yn=y_values[-1]
        ym=yn+h * np.asarray(f(yn), dtype=float).reshape(-1)
        for _ in range(max_iter):
            ymid=(ym+yn)*0.5
            integral = (
                np.asarray(f(yn), dtype=float)
                + 4.0 * np.asarray(f(ymid), dtype=float)
                + np.asarray(f(ym), dtype=float)
            ) / 6.0
            ynew=yn+h*integral

            maxerror=np.linalg.norm(ynew-ym,ord=np.inf)
            ym=ynew
            if maxerror<tol:
                break
            
        y_values.append(ym.copy())

    return np.asarray(y_values)



##############-- Henon Heiles --##########
def hh(z):
    q1, q2, p1, p2 = z
    return np.array([p1, p2, -q1 - 2 * q1 * q2, -q2 - q1**2 + q2**2],
                    dtype=float)

def Hhh(z):
    q1, q2, p1, p2 = z
    return 0.5*(q1**2+q2**2+p1**2+p2**2)+q1**2*q2-q2**3/3.0

METHODS = {
    "RK4": RK4,
    "AVF": AVF,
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

#######################################################
#-------------------General Solve function--------------------
def solve_system(method, f, H, y0, h=DEFAULT_H, T=DEFAULT_T):
    """
    Solve the system from t=0 to t=T.

    T/h must be an integer so that the last numerical point is exactly at T.
    """
    if h <= 0:
        raise ValueError("h must be greater than 0.")
    if T <= 0:
        raise ValueError("T must be greater than 0.")

    steps_float = T / h
    n_steps = int(round(steps_float))

    if not np.isclose(steps_float, n_steps, rtol=1e-12, atol=1e-12):
        raise ValueError(
            f"T/h must be an integer, but T/h={steps_float}. "
            "Please adjust h or T."
        )

    # n_steps is the number of iterations; maxnumber is the number of solution points.
    maxnumber = n_steps + 1
    t_values = np.arange(maxnumber, dtype=float) * h

    y_num = method(f=f, y0=y0, h=h, maxnumber=maxnumber)
    H_num = np.array([H(yn) for yn in y_num], dtype=float)

    # Relative Hamiltonian error.
    error_H = np.abs(H_num - H_num[0]) / np.abs(H_num[0])

    return {
        "method": method,
        "method_name": method.__name__,
        "y_num": y_num,
        "H_num": H_num,
        "error_H": error_H,
        "h": h,
        "T": T,
        "t": t_values,
        "n_steps": n_steps,
        "maxnumber": maxnumber,
    }


# ---------------- HH solve function -----------------------------------------
def solve_HH(
    h=DEFAULT_H,
    T=DEFAULT_T,
    method="AVF",
    y0=None,
):
    """
    Solve the Hénon–Heiles system.

    Parameters
    ----------
    h : float
        Time step.
    T : float
        Terminal time.
    method : str
        Numerical method: "AVF" or "RK4".
    y0 : array-like, optional
        Initial value. The default is DEFAULT_Y0.

    Examples
    --------
    result = solve_HH(0.16, 800.0, "AVF")
    result = solve_HH(h=0.1, T=1000.0, method="RK4")
    """
    method_key = str(method).upper()

    if method_key not in METHODS:
        raise ValueError(
            f"Unknown method: {method}. Available methods: {list(METHODS)}"
        )

    if y0 is None:
        y0 = DEFAULT_Y0.copy()

    return solve_system(
        method=get_method(method_key),
        f=hh,
        H=Hhh,
        y0=y0,
        h=h,
        T=T,
    )

#-------------------Plot--------------------
def plot_result(result,phase=(0, 1),
                variable_names=None,
                output_dir=DEFAULT_OUTPUT_DIR,
                show=False):
    """
    Plot phase diagrams and energy error plots.
    phase : 
        tuple, Select two components for the phase diagram.eg:0-q1,1-q2,2-p1,3-p2
    variable_names : 
        list, optional eg:["p","q"]
    """
    y_num = result["y_num"]
    i, j = phase
    
    method_name = result["method_name"]
    save_dir = Path(output_dir) / method_name
    save_dir.mkdir(parents=True, exist_ok=True)
    saved_paths={}
    
    # Phase
    fig_phase, ax_phase = plt.subplots()
    ax_phase.plot(
        y_num[:, i],
        y_num[:, j],
        label=method_name,
    )
    ax_phase.set_xlabel(variable_names[i])
    ax_phase.set_ylabel(variable_names[j])
    ax_phase.set_title("Phase Space")
    ax_phase.grid(True)
    ax_phase.legend()

    phase_path = save_dir / f"{method_name}_Phase.png"
    fig_phase.savefig(phase_path, bbox_inches="tight")
    saved_paths["phase"] = phase_path

    # Hamiltonian
    fig_energy, ax_energy = plt.subplots()
    ax_energy.plot(result["H_num"])
    ax_energy.set_xlabel("t")
    ax_energy.set_ylabel("H")
    ax_energy.set_title("Hamiltonian")
    ax_energy.grid(True)

    energy_path = save_dir / f"{method_name}_Energy.png"
    fig_energy.savefig(energy_path, bbox_inches="tight")
    saved_paths["energy"] = energy_path
    
    # Energy Error
    fig_error, ax_error = plt.subplots()
    ax_error.plot(result["error_H"])
    ax_error.set_xlabel("t")
    ax_error.grid(True)

    error_path = save_dir / f"{method_name}_Error.png"
    fig_error.savefig(error_path, bbox_inches="tight", dpi=300)
    saved_paths["energy_error"] = error_path
    
    if show:
        plt.show()

    return saved_paths

        
##########################################################
# ---------------- Command-line ------------------------------------------
def parse_args():
    """Read the parameters passed from the terminal."""
    parser = argparse.ArgumentParser(
        description=(
            "Execute the existing Hénon–Heiles numerical solver. "
            "System aliases include: Henon Heiles, Henon-Heiles, "
            "Hénon Heiles, Hénon–Heiles, HH system, H-H system, "
            "Henon Heiles system, and 海伦-海勒斯系统. "
            "Supported numerical methods are AVF and RK4. "
            "Use this execution tool whenever the user asks to solve, "
            "run, calculate, simulate, or plot the Henon Heiles system "
            "using AVF or RK4. "
            "Call the bundled solver instead of merely explaining the "
            "equations, describing the algorithm, or creating a new implementation."
        )
    )

    parser.add_argument(
        "--method",
        type=lambda value: value.strip().upper(),
        choices=("AVF", "RK4"),
        default="AVF",
        help=(
            "Numerical method for solving the Henon Heiles system. "
            "Available methods: AVF and RK4. Case-insensitive."
        ),
    )
    parser.add_argument(
        "--h",
        type=float,
        default=DEFAULT_H,
        help=f"Time step; default is {DEFAULT_H}。",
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
        help="Two components selected for the phase diagram; default is 0 1，which is q1-q2。",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Image output directory; default is {DEFAULT_OUTPUT_DIR}",
    )

    return parser.parse_args()


def main():
    args = parse_args()

    t_start = time.process_time()

    result = solve_HH(
        h=args.h,
        T=args.T,
        method=args.method,
    )

    t_elapsed = time.process_time() - t_start

    print(f"Calculation time: {t_elapsed:.6f} seconds")
    print(
        f"h={result['h']}, T={result['T']}, "
        f"steps={result['n_steps']}, points={result['maxnumber']}"
    )

    saved_paths = plot_result(
        result=result,
        phase=tuple(args.phase),
        variable_names=VARIABLE_NAMES,
        output_dir=args.output_dir,
    )

    print("Image saved:")
    for name, path in saved_paths.items():
        print(f"  {name}: {path}")


if __name__ == "__main__":
    main()