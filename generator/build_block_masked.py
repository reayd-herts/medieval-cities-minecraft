"""gotic_build.py --block, with courtyards outside the test block masked out of the plan.

  ../../.venv/bin/python build_block_masked.py gotic256 14     # -> builds/gotic256_s14_block/
  ../../.venv/bin/python build_block_masked.py --check 15      # mask changes nothing where the frozen code runs

Why: for gotic256 seed 14, gotic_build.build() crashes in block mode
("cannot convert float NaN to integer"). Its courtyard loop covers every block with courtyard
cells inside the test block's bounding box + 6, and neighbouring block 9's courtyard reaches into
it; block 9's plots are not built in block mode, so its ground level is NaN. gotic_build.py is
frozen, so this file only changes its input: the plan's courtyard is limited to the test block.
Effect: the neighbour's stray courtyard cells stay as natural terrain instead of levelled grass.
"""
import sys

import numpy as np

import gotic
import gotic_build as B


def masked_plan(name, seed=0, L=None):
    P = gotic.plan(name, seed, L)
    st = P["state"]
    st.courtyard = st.courtyard & (st.block == B.test_block(st))
    return P


def check(seed):
    P = gotic.plan("gotic256", seed)
    m0 = B.build(P, seed, block=B.test_block(P["state"]))
    Q = masked_plan("gotic256", seed)
    m1 = B.build(Q, seed, block=B.test_block(Q["state"]))
    assert m0.blocks == m1.blocks and np.array_equal(m0.cleared, m1.cleared), "mask is not neutral"
    print(f"seed {seed}: masked build identical to the frozen build ({len(m0.blocks)} blocks)")


if __name__ == "__main__":
    if sys.argv[1] == "--check":
        check(int(sys.argv[2]))
    else:
        B.plan = masked_plan
        B.main(sys.argv[1], int(sys.argv[2]), True)
