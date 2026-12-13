---
name: run_Solve_Hamilton_system
description: |
  After the solver tool returns successfully, present the returned results
  clearly to the user. Include the system name, numerical method, time step,
  terminal time, number of steps, number of solution points, calculation time,
  generated output files, and energy error information when available.
  Do not omit returned solver statistics.
  Collection of dedicated existing Hamiltonian-system solver tools.
  Each script has its own tool-specific description and supported methods.
  Select the script whose description matches the requested system, and
  execute the bundled solver instead of creating a new implementation.

---

# run_Solve_Hamilton_system

The gateway registers the two scripts as two independent MCP tools:

```text
energy-preserving-method__run_Solve_Hamilton_system__run_Solve_HH
energy-preserving-method__run_Solve_Hamilton_system__run_Solve_Lorentz
```

## run_Solve_HH

Parameters:

- `method`: `AVF` or `RK4`; default `AVF`
- `h`: time-step size; default `0.16`
- `T`: terminal time; default `800`

## run_Solve_Lorentz

Parameters:

- `method`: `BDLI`, `BORIS`, or `RK4`; default `BORIS`
- `h`: time-step size; default `0.3141592653589793`
- `T`: terminal time; default `607.2698599389071`

After a successful call, summarize the returned solver output directly. Do not
write or execute another solver merely to verify or summarize it.


# Mandatory tool behavior

When a request contains:

1. a system alias such as `Henon Heiles`, `Hénon–Heiles`, or `HH`;
2. an execution verb such as `solve`, `run`, `simulate`, or `求解`;
3. a supported method such as `RK4` or `AVF`;

the request means that this tool must execute the existing solver.