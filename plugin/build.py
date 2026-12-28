"""Builds the VST3 with MinGW-w64 GCC: python build.py [test]
Result: "plugin/paraSynth One.vst3". With `test`, also builds and runs the instrument tests and a small host that loads the finished file.
The compiler is taken from PATH, or from MSYS2's usual place."""
import os, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
os.chdir(os.path.dirname(os.path.abspath(__file__)))
os.environ["PATH"] += r";C:\msys64\ucrt64\bin"
CXX = shutil.which("g++") or sys.exit("g++ (MinGW-w64, 64 bit) not found")
FLAGS = "-std=gnu++20 -O3 -ffast-math -fno-finite-math-only -Wall -Wextra -Wno-sign-compare -Wno-missing-field-initializers -Wno-narrowing -Wno-misleading-indentation -Wno-format-security -Wno-cast-function-type -Wno-unknown-pragmas -Wno-multichar -Wno-class-memaccess -Wno-overloaded-virtual -DNDEBUG -DRELEASE=1 -Ibuild -Isrc -isystem vst3sdk".split()
BUNDLE = os.path.join("paraSynth One.vst3", "Contents", "x86_64-win")


def run(*a): subprocess.run(a, check=True)
def compile_(name, folder="src"): run(CXX, *FLAGS, "-c", f"{folder}/{name}.cpp", "-o", f"build/{name}.o")


os.makedirs("build", exist_ok=True); os.makedirs(BUNDLE, exist_ok=True)
run(sys.executable, "firmware_class.py", "build/firmware.inc")
test = "test" in sys.argv[1:]
jobs = [(n, "src") for n in ("voice", "synth", "plugin", "editor")]+([("test_synth", "test"), ("host", "test")] if test else [])
with ThreadPoolExecutor(4) as pool: list(pool.map(lambda j: compile_(*j), jobs))
run(shutil.which("windres"), "-I", "src", "src/plugin.rc", "-o", "build/plugin_rc.o")
o = lambda *n: [f"build/{x}.o" for x in n]
run(CXX, "-shared", "-static", "-s", *o("voice", "synth", "plugin", "editor", "plugin_rc"), "-lgdiplus", "-lole32", "-lgdi32", "-luser32", "-o", os.path.join(BUNDLE, "paraSynth One.vst3"))
print("built", os.path.join(BUNDLE, "paraSynth One.vst3"), os.path.getsize(os.path.join(BUNDLE, "paraSynth One.vst3"))//1024, "KB")
if test:
    run(CXX, "-static", *o("test_synth", "synth", "voice"), "-o", "build/test_synth.exe")
    run(CXX, "-static", *o("host"), "-lgdiplus", "-lole32", "-lgdi32", "-luser32", "-o", "build/host.exe")
    with ThreadPoolExecutor(2) as pool: list(pool.map(lambda a: run(*a), [[os.path.abspath("build/test_synth.exe")], [os.path.abspath("build/host.exe"), os.path.join(BUNDLE, "paraSynth One.vst3"), "build"]]))
