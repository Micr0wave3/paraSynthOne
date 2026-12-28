"""Builds the plugin: python build.py [test]
Windows, with MinGW-w64 GCC from PATH or MSYS2's usual place: "plugin/paraSynth One.vst3".
macOS, with Xcode's command line tools: "paraSynth One.vst3" and "paraSynth One.component" (the Audio Unit) in plugin/build/mac, for Intel and Apple silicon, and a zip of both in plugin/mac.
With `test`, also builds and runs the instrument tests and a small host that loads the finished files. On a Mac this installs the Audio Unit for you, because only installed ones can be loaded."""
import os, plistlib, re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
os.chdir(os.path.dirname(os.path.abspath(__file__)))
MAC = sys.platform == "darwin"
if not MAC: os.environ["PATH"] += r";C:\msys64\ucrt64\bin"
CXX = shutil.which("clang++" if MAC else "g++") or sys.exit("Xcode's command line tools not found" if MAC else "g++ (MinGW-w64, 64 bit) not found")
FLAGS = "-std=gnu++20 -O3 -ffast-math -fno-finite-math-only -Wall -Wextra -Wno-sign-compare -Wno-missing-field-initializers -Wno-narrowing -Wno-misleading-indentation -Wno-format-security -Wno-cast-function-type -Wno-unknown-pragmas -Wno-multichar -Wno-class-memaccess -Wno-overloaded-virtual -DNDEBUG -DRELEASE=1 -Ibuild -Isrc -isystem vst3sdk".split()
BUNDLE = os.path.join("paraSynth One.vst3", "Contents", "x86_64-win")


def run(*a): subprocess.run(a, check=True)
def compile_(name, folder="src"): run(CXX, *FLAGS, "-c", f"{folder}/{name}.cpp", "-o", f"build/{name}.o")


def mac(test):
    version = re.search(r'PLUGIN_VERSION "(.*?)"', open("src/controls.h").read())[1]
    both = ["-arch", "arm64", "-arch", "x86_64", "-mmacosx-version-min=11.0"]
    flags = [*FLAGS, *both, "-fvisibility=hidden", "-Wno-unknown-warning-option", "-Wno-deprecated-declarations", "-Wno-unused-parameter", "-Wno-enum-enum-conversion", "-Wno-deprecated-anon-enum-enum-conversion", "-Wno-delete-non-abstract-non-virtual-dtor"]
    view = lambda f: [f"-DPANEL_VIEW=paraSynthOnePanel{f}", "-DAU_VIEW=paraSynthOneAUView", '-DAU_VIEW_NAME="paraSynthOneAUView"', "-fobjc-arc"]
    jobs = [(f"src/{n}.cpp", n, []) for n in ("voice", "synth", "controls", "panel", "plugin")]
    jobs += [("src/view_mac.mm", "view_vst3", view("VST3")), ("src/editor_mac.mm", "editor_mac", view("VST3")), ("src/view_mac.mm", "view_au", view("AU")), ("src/au.mm", "au", view("AU"))]
    if test: jobs += [("test/test_synth.cpp", "test_synth", []), ("test/host_mac.mm", "host_mac", ["-fobjc-arc"])]
    with ThreadPoolExecutor(4) as pool: list(pool.map(lambda j: run(CXX, *flags, *j[2], "-c", j[0], "-o", f"build/{j[1]}.o"), jobs))
    o = lambda *n: [f"build/{x}.o" for x in n]
    frameworks = [x for f in ("Cocoa", "AudioToolbox", "CoreMIDI") for x in ("-framework", f)]
    shutil.rmtree("build/mac", ignore_errors=True)
    for kind, name, objects in (("vst3", "VST3", ("plugin", "editor_mac", "view_vst3")), ("component", "Audio Unit", ("au", "view_au"))):
        bundle = f"build/mac/paraSynth One.{kind}"
        for d in ("MacOS", "Resources"): os.makedirs(f"{bundle}/Contents/{d}")
        run(CXX, "-bundle", *both, "-Wl,-dead_strip", *o("voice", "synth", "controls", "panel", *objects), *frameworks, "-o", f"{bundle}/Contents/MacOS/paraSynth One")
        run("strip", "-x", f"{bundle}/Contents/MacOS/paraSynth One")
        for p in ("panel", "parts"): shutil.copy(f"art/{p}.png", f"{bundle}/Contents/Resources")
        info = {"CFBundleDevelopmentRegion": "en", "CFBundleExecutable": "paraSynth One", "CFBundleIdentifier": f"io.github.micr0wave3.parasynthone.{kind}", "CFBundleInfoDictionaryVersion": "6.0",
                "CFBundleName": "paraSynth One", "CFBundlePackageType": "BNDL", "CFBundleSignature": "????", "CFBundleShortVersionString": version, "CFBundleVersion": version, "LSMinimumSystemVersion": "11.0",
                "CFBundleSupportedPlatforms": ["MacOSX"], "NSHighResolutionCapable": True}
        if kind == "component":
            a, b, c = map(int, version.split("."))
            info["AudioComponents"] = [{"type": "aumu", "subtype": "pSo1", "manufacturer": "Mcrw", "name": "Micr0wave3: paraSynth One", "description": "Bass synthesizer with a step sequencer",
                                        "factoryFunction": "paraSynthOneFactory", "version": a << 16 | b << 8 | c, "sandboxSafe": True, "tags": ["Synthesizer"]}]
        with open(f"{bundle}/Contents/Info.plist", "wb") as f: plistlib.dump(info, f)
        with open(f"{bundle}/Contents/PkgInfo", "w") as f: f.write("BNDL????")
        run("codesign", "--force", "--sign", "-", bundle)             # Apple silicon loads nothing unsigned; this one names nobody
        print("built", bundle, flush=True)
    os.makedirs("mac", exist_ok=True)
    package = os.path.abspath(f"mac/paraSynth One {version} for Mac.zip")
    if os.path.exists(package): os.remove(package)
    run("ditto", "-c", "-k", "--norsrc", "build/mac", package)
    if not test: return
    installed = os.path.expanduser("~/Library/Audio/Plug-Ins/Components/paraSynth One.component")
    shutil.rmtree(installed, ignore_errors=True)
    shutil.copytree("build/mac/paraSynth One.component", installed)
    subprocess.run(["killall", "-9", "AudioComponentRegistrar"], stderr=subprocess.DEVNULL)         # macOS starts it again, and then it knows the new unit
    run(CXX, *both, *o("test_synth", "synth", "voice"), "-o", "build/test_synth")
    run(CXX, *both, *o("host_mac"), *frameworks, "-o", "build/host_mac")
    os.makedirs("build/pictures", exist_ok=True)
    run("build/test_synth"); run("build/host_mac", "build/mac/paraSynth One.vst3", "build/pictures")


os.makedirs("build", exist_ok=True)
run(sys.executable, "firmware_class.py", "build/firmware.inc")
test = "test" in sys.argv[1:]
if MAC: mac(test); sys.exit()
os.makedirs(BUNDLE, exist_ok=True)
jobs = [(n, "src") for n in ("voice", "synth", "controls", "panel", "plugin", "editor")]+([("test_synth", "test"), ("host", "test")] if test else [])
with ThreadPoolExecutor(4) as pool: list(pool.map(lambda j: compile_(*j), jobs))
run(shutil.which("windres"), "-I", "src", "src/plugin.rc", "-o", "build/plugin_rc.o")
o = lambda *n: [f"build/{x}.o" for x in n]
run(CXX, "-shared", "-static", "-s", *o("voice", "synth", "controls", "panel", "plugin", "editor", "plugin_rc"), "-lgdiplus", "-lole32", "-lgdi32", "-luser32", "-o", os.path.join(BUNDLE, "paraSynth One.vst3"))
print("built", os.path.join(BUNDLE, "paraSynth One.vst3"), os.path.getsize(os.path.join(BUNDLE, "paraSynth One.vst3"))//1024, "KB")
if test:
    run(CXX, "-static", *o("test_synth", "synth", "voice"), "-o", "build/test_synth.exe")
    run(CXX, "-static", *o("host"), "-lgdiplus", "-lole32", "-lgdi32", "-luser32", "-o", "build/host.exe")
    with ThreadPoolExecutor(2) as pool: list(pool.map(lambda a: run(*a), [[os.path.abspath("build/test_synth.exe")], [os.path.abspath("build/host.exe"), os.path.join(BUNDLE, "paraSynth One.vst3"), "build"]]))
