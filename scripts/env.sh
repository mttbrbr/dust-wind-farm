#!/usr/bin/env bash
# Source this file in a shell where Spack is initialized.
spack load dust-polimi || return 1
export OMP_NUM_THREADS=${OMP_NUM_THREADS:-24}
export OPENBLAS_NUM_THREADS=1
