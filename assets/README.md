# Origin of the aerodynamic data

`naca0012.c81` is an unmodified copy of `share/dust/examples/robin/airfoil_table/naca0012.c81` from
the Spack package `dust-polimi@0.8.2-b`, hash `5gura6ipxrxguatgaevvailnxmiybvok`, commit
`b9e18655b76ac8ed0a2c0ae0c139676f02ef5958`.

The licence shipped with the package is in `DUST-LICENSE.md`. The file is the dataset of the ROBIN
example, not a certification of the rotor of this wind farm. It contains one table at Reynolds 2.5e6
with data at several Mach numbers; the generic rotor uses these polars for a reproducible
demonstration. Before any design use, replace geometry and polars with those of the real turbine, over
suitable ranges of Reynolds number, Mach number and angle of attack.
