"""Makes the two downloads of a release from the finished plugins in this folder: python package.py <output folder>
Their names have no version, so that links to the latest release keep working."""
import os, re, sys, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
VERSION = re.search(r'PLUGIN_VERSION "(.*?)"', open(os.path.join(HERE, "src", "controls.h"), encoding="utf-8").read())[1]
MANUAL = "https://github.com/Micr0wave3/paraSynthOne/blob/main/docs/plugin.md"
WINDOWS = f"""paraSynth One {VERSION} for 64-bit Windows (VST3)

1. Close your DAW.
2. Copy the whole folder "paraSynth One.vst3" to
       C:\\Program Files\\Common Files\\VST3
   Windows asks for administrator rights. To install it for yourself only, use
       %LOCALAPPDATA%\\Programs\\Common\\VST3
   and make the last folder if it isn't there.
3. Start the DAW and have it scan for plugins. The synth is an instrument, by Micr0wave3.
4. Put it on an instrument track and press play: pattern A1 runs with the song.

To uninstall, delete the folder. It isn't signed, and it has been tried in REAPER 7 only.

Manual: {MANUAL}
"""
MAC = f"""paraSynth One {VERSION} for macOS 11 or later, Apple silicon and Intel

There are two plugins here. You need one:
    paraSynth One.component    Audio Unit, for Logic, GarageBand and others
    paraSynth One.vst3         VST3, for Ableton Live, Cubase, REAPER and others

1. Close your DAW.
2. In the Finder, choose Go, then Go to Folder, and copy the plugin to
       ~/Library/Audio/Plug-Ins/Components      for the Audio Unit
       ~/Library/Audio/Plug-Ins/VST3            for the VST3
   Make the folder if it isn't there.
3. The plugins aren't registered with Apple, so macOS blocks them after a download. To allow yours, open Terminal, paste its line and press Return:
       xattr -dr com.apple.quarantine ~/Library/Audio/Plug-Ins/Components/"paraSynth One.component"
       xattr -dr com.apple.quarantine ~/Library/Audio/Plug-Ins/VST3/"paraSynth One.vst3"
4. Start the DAW. In Logic and GarageBand, the synth is under AU Instruments, Micr0wave3.
5. Put it on an instrument track and press play: pattern A1 runs with the song.

To uninstall, delete the plugin. It passes Apple's validator, but nobody has tried it in a DAW on a Mac yet.

Manual: {MANUAL}
"""


def text(name): return open(os.path.join(HERE, *name.split("/")), encoding="utf-8").read()


def main(out):
    os.makedirs(out, exist_ok=True)
    licence = "paraSynth One\n\n"+text("../LICENSE")+"\n\nThe VST3 interfaces inside are Steinberg's:\n\n"+text("vst3sdk/pluginterfaces/LICENSE.txt")
    crlf = lambda s: s.replace("\r\n", "\n").replace("\n", "\r\n")
    path = os.path.join(out, "paraSynth-One-Windows-VST3.zip")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        inside = "paraSynth One.vst3/Contents/x86_64-win/paraSynth One.vst3"
        z.write(os.path.join(HERE, *inside.split("/")), inside)
        z.writestr("INSTALL.txt", crlf(WINDOWS)); z.writestr("LICENSE.txt", crlf(licence))
    print(path, os.path.getsize(path))
    path = os.path.join(out, "paraSynth-One-Mac-AU-VST3.zip")
    with zipfile.ZipFile(os.path.join(HERE, "mac", f"paraSynth-One-{VERSION}-mac.zip")) as a, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for i in a.infolist(): z.writestr(i, a.read(i), None if i.is_dir() else zipfile.ZIP_DEFLATED)              # with their permissions: programs must stay programs
        z.writestr("INSTALL.txt", MAC); z.writestr("LICENSE.txt", licence.replace("\r\n", "\n"))
    print(path, os.path.getsize(path))


if __name__ == "__main__": main(sys.argv[1])
