"""Proves the simulator wrapper and the device models before any circuit relies on them."""
import unittest
import numpy as np
from ngspice import run, SimError


class Harness(unittest.TestCase):
    def test_rc_corner(self):
        d = run("V1 in 0 AC 1\nR1 in out 1k\nC1 out 0 159.155n", "ac lin 1 1000 1000")
        self.assertAlmostEqual(20*np.log10(abs(d["out"][0])), -3.01, delta=0.05)

    def test_broken_netlist_raises(self):
        with self.assertRaises(SimError):
            run("R1 a 0 1k\nXbad a 0 NO_SUCH_PART", "op")

    def test_rrio_follower_near_ground(self):
        d = run("V1 vcc 0 12\nV2 in 0 0.1\nX1 in out vcc 0 out OPA_RRIO\nR1 out 0 10k", "op")
        self.assertAlmostEqual(d["out"][0], 0.1, delta=0.005)

    def test_matched_pair_octave(self):
        d = run("V1 c 0 5\nVa c c1 0\nVb c c2 0\nVx b1 0 0.5\nVy b2 b1 0.01793\nQ1 c1 b1 0 NPN\nQ2 c2 b2 0 NPN", "op")
        self.assertAlmostEqual(d["vb#branch"][0]/d["va#branch"][0], 2.0, delta=0.04)

    def test_ota_transconductance(self):
        d = run("V1 vcc 0 12\nVr r 0 6\nVi p r DC 0 AC 1\nI1 0 abc 500u\nX1 p r abc vcc 0 out OTA\nVo out r 0", "ac lin 1 1000 1000")
        gm = abs(d["vo#branch"][0])
        self.assertAlmostEqual(gm, 9.6e-3, delta=0.96e-3)


if __name__ == "__main__":
    unittest.main()
