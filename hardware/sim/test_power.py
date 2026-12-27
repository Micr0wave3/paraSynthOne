import unittest
import power
from power import V

REG_REJECTION_HF = 10**(-20/20)          # L78M12 at 1.2 MHz: little better than its output capacitor, assume 20 dB


class Power(unittest.TestCase):
    def test_ripple(self):
        r = 0.050*power.filter_gain(V["F_BOOST"])*REG_REJECTION_HF
        print(f"boost ripple left on 12 V: {r*1e6:.1f} uV")
        self.assertLess(r, 50e-6)

    def test_feedback_sets_the_voltage_and_headroom(self):
        v = 0.6*(1+V["R_FBT"]/V["R_FBB"])
        drop = sum(power.LOAD_12V.values())*1e-3*0.45
        lowest = v*0.98 - drop                                   # 2% feedback tolerance
        print(f"boost {v:.2f} V, regulator headroom at least {lowest-12:.2f} V")
        self.assertAlmostEqual(v, V["V_BOOST"], delta=0.1)
        self.assertGreaterEqual(lowest-12, 1.9)

    def test_usb_budget(self):
        i = power.usb_current()
        print(f"USB current, everything on: {i:.0f} mA")
        self.assertLess(i, 400)

    def test_boost_switches_continuously(self):
        ripple, avg = power.boost_ripple_current()
        quiet = avg*(sum(power.LOAD_12V.values())-37)/sum(power.LOAD_12V.values())
        print(f"inductor: {quiet*1e3:.0f} mA average with no headphones, {ripple*1e3:.0f} mA ripple")
        self.assertGreater(quiet, ripple/2)


if __name__ == "__main__":
    unittest.main()
