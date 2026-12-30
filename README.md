# Staggered wind farm: 50 turbines with DUST

A parametric case study in native [DUST](https://www.dust.polimi.it/) input, with lifting-line rotors,
free particle wakes and FMM. It covers geometry generation, execution, post-processing of the loads of
each rotor, velocity probes, VTK visualisation and a comparison with an aligned farm and an isolated
turbine.

![Plan view of the staggered layout](reports/layout-staggered.svg)

**Status: work in progress.** The set-up runs, but only short checks are published here (0.393 s of
simulated time, plus a 36-step benchmark). There is no result on wake losses yet.

## Physical configuration

| Parameter | Value |
|---|---:|
| Turbines | 50, in 10 rows × 5 columns |
| Blades per turbine | 3, so 150 blades in total |
| Diameter / hub height | 126 m / 90 m |
| Streamwise row spacing | 7D = 882 m |
| Lateral spacing | 5D = 630 m |
| Offset of alternate rows | 2.5D = 315 m |
| Uniform wind | 8 m/s along +x |
| Density | 1.225 kg/m³ |
| Tip speed ratio | 7 |
| Angular velocity | 0.888889 rad/s ≈ 8.488 rpm |
| Rotor period | 7.069 s |
| Distance from first to last row | 7.938 km |

The parameters are in `configs/study.json`. Coordinates are exported to `layout.csv`, with rows and
columns numbered from zero; `layout.svg` is a schematic plan view. In the aligned comparison only the
lateral coordinates of alternate rows change.

The rotor is **generic and educational**, not the NREL 5 MW model. The blade goes from 0.08R to R; the
chords at the five sections are 3, 4, 3, 2 and 1 m. The twist is built from
β(r)=atan[(2U/3)/(ωr)]−6°, using the DUST geometric convention `twist = −β`. The factor 2/3 is only
used to build the initial geometry: the solver computes induction and wakes. The local frames have
their z axis along global +x, which is the rotor axis. The load frame is fixed at the hub, which avoids
moments computed about the origin of the farm. In the tests, positive rotation and +x wind give a
positive extracted torque.

## Spack environment

The verified installation is `dust-polimi@0.8.2-b`, hash `5gura6i`, commit
`b9e18655b76ac8ed0a2c0ae0c139676f02ef5958`, GCC 14.3.1. The Python scripts only use the standard
library, with no pip dependencies.

```bash
# If Spack is not initialised yet, adapt the path to your installation:
source ~/spack/share/spack/setup-env.sh
source scripts/env.sh
spack find -lv dust-polimi
command -v dust_pre dust dust_post
```

This applies to the current shell; repeat the `source` commands in a new one. Spack may need to write
its database lock even while loading.

## Quick check

```bash
python3 scripts/study.py generate --layout isolated --profile smoke
python3 scripts/study.py generate --layout aligned --profile smoke
python3 scripts/study.py generate --layout staggered --profile smoke
python3 scripts/study.py run isolated-smoke
python3 scripts/study.py run aligned-smoke
python3 scripts/study.py run staggered-smoke
python3 scripts/study.py compare staggered-smoke aligned-smoke isolated-smoke \
    --allow-transient --output smoke-comparison.md
```

These three cases have been run. The report in `reports/smoke-comparison.md` records real results, but
a duration of 0.393 s only checks that everything works. **The initial power and the differences
between layouts are not an estimate of production or of steady wake losses.**

The generator and the runner refuse to overwrite a non-empty `Output`. To repeat a case, archive its
`runs/<case>` folder and generate it again. Binary output and logs stay in `runs/`, ignored by Git; the
verification report and its CSV files are kept in `reports/`.

## Interference study

### Campaign on a 64 GB workstation

The `workstation` campaign is set up for **24 threads**, in the order staggered → isolated → aligned.
When it finishes it writes `reports/workstation-comparison.md` and keeps CSV files and metadata in
`reports/workstation-results/`. Its results are not published here yet. While it runs, the current state
is in `runs/campaign-workstation/status.json`.

```bash
python3 scripts/campaign.py status
# Explicit stop, keeping the checkpoints already written:
python3 scripts/campaign.py stop
```

The profile keeps 24 radial elements per blade, 120 steps per revolution and 2,000 s of physical time.
It uses `fmm_panels = T`, 1,008 m FMM boxes and six levels, and updates the wake every three steps
(`ndt_update_wake = 3`), that is every 0.177 s or 9° of rotation, while the geometry step stays at 3°.
This lowers the time resolution of the wake and needs a later comparison with an update at every step.
The capacity is 44,819,280 particles for the 50-turbine cases; no wake is deliberately truncated to
reach it. Output is saved every ten revolutions (70.69 s) and at the end, to limit disk usage. The final
window contains about seven snapshots: this is not a load campaign with high time resolution.

Each executable has an address-space limit of 54 GiB. The monitor stops the case if free disk space
drops below 16 GiB, keeping the files already written. These limits are not a certified estimate of peak
memory: the monitor records the actual resident memory. Cases run in sequence. A failed case stops the
campaign; partial results are kept and not treated as complete.

The initial benchmark of 36 steps, about 2.12 s of physical time, measured:

| Threads | Solver time | Peak RSS of the DUST process |
|---|---:|---:|
| 12 | 76.81 s | about 3.97 GiB |
| 24 | 62.02 s | about 3.97 GiB |

The initial improvement is about 19%; it does not predict the cost of the full simulation, because the
particle population grows. Measurements and metadata are in `reports/workstation-benchmark.json`. The
memory limit may still make a restart from a checkpoint necessary; the physical parameters of a running
case are never changed automatically.

To start the campaign:

```bash
source scripts/env.sh
for layout in staggered isolated aligned; do
    python3 scripts/study.py generate --layout "$layout" --profile workstation
done
python3 scripts/campaign.py worker --threads 24
```

The `worker` command stays active for the whole campaign: keep it in a persistent terminal if you start
it by hand. Do not start it a second time while the lock says a campaign is active.

### Profiles

| Profile | Duration | Steps/revolution | Radial elements/blade | Output |
|---|---:|---:|---:|---:|
| smoke | 0.393 s | 72 | 8 | every step |
| pilot | 70.686 s | 72 | 16 | every 12 steps |
| study | about 2000 s | 120 | 24 | every revolution |
| fine | about 2000 s | 240 | 40 | every revolution |

`pilot` measures cost and initial behaviour, not the ten rows at steady state. At U∞ the flow-through
time is 992.25 s. The preliminary criterion requires averaging to start after
1.5×992.25 + 10 periods ≈ 1559 s. The `study` profile averages the last 20%, starting at about 1600 s.
This is an operating criterion, not proof of steady state: lower convection speeds may need a longer
run. For the isolated turbine the criterion is 5 revolutions before averaging starts.

```bash
for layout in isolated aligned staggered; do
    python3 scripts/study.py generate --layout "$layout" --profile study
done
# Run on a machine with enough resources, after the pilot:
python3 scripts/study.py run isolated-study --threads 4
python3 scripts/study.py run aligned-study --threads 4
python3 scripts/study.py run staggered-study --threads 4
python3 scripts/study.py compare staggered-study aligned-study isolated-study
```

The `study` cases are prepared; **these long simulations have not been run**. The particle capacity is
sized to the conservative bound `1.1 × N_turbines × 3 × N_blade_elements × N_steps`, with the minimum
set by the profile. For 50 `study` turbines that means about 134 million slots: the vorticity and
position data alone take several GB, and actual memory use is much larger. HDF5 output can be large. Do
not extrapolate the cost from the four-step check: particles and interactions grow. Before production,
measure the pilot and estimate RAM, disk space and time on an HPC machine. Slots are allocated even
before they are used. The threshold avoids an early stop from saturation; it is recomputed automatically
if duration or resolution increases.

The domain keeps particles up to 20D after the last row, with lateral margins of 2D. By default the FMM
uses a single enclosing cube and six levels, which avoids allocating millions of cells because of many
initial boxes. Check the sensitivity to domain size, number of levels and multipole degree. The
regularisation radius is 2 m, with stretching and diffusion active.

## Results and analysis

Each case contains:

- `dust_pre.in`, `blade.in`, `References.in`, `dust.in`, `dust_post.in`: DUST input.
- `case.json`: parameters, duration, capacity and SHA-256 of the polars.
- `execution.json`: executables, exit codes, times and threads, for new runs.
- `Output/farm_res_*.h5`: time series from the solver.
- `Postpro/farm_loads_T*.dat`: integral loads of the three blades, in the hub frame.
- `Postpro/farm_hubs.dat`: point velocities 0.25D upstream of each hub.
- `Postpro/farm_wake-*.vtu`: geometry and wakes at the last result, for ParaView.
- `metrics.csv`, `summary.json`: indicators per turbine and summary.

In ParaView open the VTU file and show the rotors as surfaces and the particles as points, coloured by
vorticity. Coordinates are in metres and the wind blows along +x. For a time sequence, edit the `viz`
analysis in `dust_post.in`, choose a range and run `dust_post dust_post.in` again.

The indicators are T=local Fz, Q=local Mz, P=Qω, Ct=T/(½ρAU∞²), Cp=P/(½ρAU∞³), A=πR². The coefficients
are normalised by the undisturbed wind, also for turbines in a wake. The scripts also compute the
standard deviation of power, the relative difference between the means of the two halves of the window
and the probe deficit `1−ux/U∞`. The latter is a point value, not a disk-averaged equivalent velocity.

The farm efficiency is `ΣP/(50P_isolated)`; the relative loss is `1−efficiency`. The comparison includes
row averages. No mechanical or electrical efficiency is applied, and no AEP is computed from a single
wind speed. The comparison needs the same profile and physical configuration, and rejects results that
are too short unless `--allow-transient` is given.

```bash
# Change the window after a completed simulation:
python3 scripts/study.py analyse staggered-study --average-from 1700
```

Before drawing conclusions about the wakes, require at least: load series that are stable over several
revolutions; drift of the means below 2%; a `study/fine` comparison of Cp, Ct and power per row, ideally
within 3%; sensitivity to core size, FMM and domain; a check that the wakes reach every row. These are
proposed targets, not results demonstrated by this repository.

## Assumptions and next steps

Uniform steady wind, rigid rotors, fixed RPM, and no controller, tower, nacelle, ground, atmospheric
shear or imposed ambient turbulence. The solver's diffusion does not replace a calibrated model of
atmospheric turbulence. The example polars and the generic geometry limit quantitative use; a design
study needs real data and validation. A possible reduction to actuator disks would need a separate check
of the DUST formulation for rotors that extract energy.

Natural extensions: wind directions, other spacings and offsets, yaw steering, real operating curves,
convergence campaigns and a comparison with measurements or a second solver. Do not credit staggering
with an advantage before a converged comparison.

## Sources

- [DUST: applications, including wind turbines](https://www.dust.polimi.it/applications/).
- [Official DUST repository](https://public.gitlab.polimi.it/DAER/dust).
- Manual and sources of the installed version: `DUST_user_manual/content/solver.tex`,
  `preprocessor.tex`, `postprocessor.tex`; input of the `robin` example.
- Origin and licence of the polars: `assets/README.md` and `assets/DUST-LICENSE.md`.

## License

[MIT](LICENSE). The airfoil polar in `assets/` comes from DUST and keeps its own
[licence](assets/DUST-LICENSE.md).
