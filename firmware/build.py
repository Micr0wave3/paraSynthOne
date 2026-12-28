"""Tests the firmware on the PC, builds it, then runs the built program in an emulator of the chip.
    python build.py            needs gcc and arm-none-eabi-gcc (MSYS2: mingw-w64-ucrt-x86_64-gcc, mingw-w64-ucrt-x86_64-arm-none-eabi-gcc)
Writes parasynth_one.bin. Exit code 0 = everything passed."""
import glob, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
if not shutil.which("arm-none-eabi-gcc") and os.path.isdir("C:/msys64/ucrt64/bin"):
    os.environ["PATH"] = "C:\\msys64\\ucrt64\\bin;"+os.environ["PATH"]
SRC = os.path.join(HERE, "src")
LOGIC = [os.path.join(SRC, f+".c") for f in ("seq", "pitch", "control", "store", "ui")]
WARN = ["-Wall", "-Wextra", "-Wno-sign-compare", "-Werror", "-std=gnu17", "-I", SRC]


def run(*a, **k):
    if subprocess.run(a, **k).returncode:
        sys.exit("FAILED: "+" ".join(os.path.basename(x) for x in a[:1]+a[-2:]))


with tempfile.TemporaryDirectory(prefix="pso-") as t:
    exe, emu, elf = (os.path.join(t, n) for n in ("logic.exe", "emu.exe", "ps.elf"))
    run("gcc", *WARN, "-O1", "-g", *LOGIC, os.path.join(HERE, "test", "test_logic.c"), "-lm", "-o", exe)
    run(exe)
    r = subprocess.run(["arm-none-eabi-gcc", "-mcpu=cortex-m0", "-mthumb", "-Os", *WARN, "-ffunction-sections", "-fdata-sections", "-nostartfiles", "--specs=nano.specs",
                        "--specs=nosys.specs", "-Wl,--gc-sections,--no-warnings", "-T", os.path.join(SRC, "stm32f072.ld"), *sorted(glob.glob(SRC+"/*.c")), "-lm", "-o", elf])
    if r.returncode:
        sys.exit("firmware did not build")
    run("arm-none-eabi-size", elf)
    out = os.path.join(HERE, "parasynth_one.bin")
    run("arm-none-eabi-objcopy", "-O", "binary", elf, out)
    run("gcc", *WARN, "-O2", os.path.join(HERE, "test", "emulator.c"), os.path.join(HERE, "test", "test_firmware.c"), "-lm", "-o", emu)
    run(emu, out, *sys.argv[1:])
print("firmware OK: "+os.path.basename(out), os.path.getsize(out), "bytes")
