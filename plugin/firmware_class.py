"""Turns the synth's firmware (firmware/src: sequencer, pitch, MIDI, buttons, lights, display) into one C++ class, so that every
copy of the plugin has its own. The C files stay the only source: this runs at every build.
    python firmware_class.py <output file>"""
import os, re, sys

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "firmware", "src")
# what is different in a plugin
CHANGES = [("pitch.c", "#define PITCH_FIRST (TICK_HZ/500) ", "#define PITCH_FIRST 1 "),              # nothing to settle: answer at once
           ("ui.c", '"USB", "MIDI IN"', '"HOST", "MIDI IN"'), ("ui.c", '{"USB CLOCK",', '{"HOST CLOCK",'),
           ("ui.c", '"V" VERSION', '"PLUGIN " VERSION')]


def convert(name):
    s = open(os.path.join(SRC, name), encoding="utf-8").read()
    for f, a, b in CHANGES:
        if f == name:
            assert s.count(a) == 1, (name, a)
            s = s.replace(a, b)
    out, kept = [], []
    for l in s.split("\n"):
        if re.match(r"#(include|pragma)", l) or re.match(r"extern ", l):
            continue
        if name.endswith(".h") and re.match(r"(?!typedef|static|enum|#|//|\s|})\w[\w \*]*\(.*\);", l):
            continue                                                 # prototypes: a class body needs none
        m = re.match(r"\s+static (?!const)(.+?;)(.*)", l)
        if m:                                                        # kept between calls: becomes a member
            kept.append(m[1]); continue
        l = re.sub(r"^static inline ", "", l)
        l = re.sub(r"^static const ", "static constexpr ", l)
        out.append(re.sub(r"^static (?!constexpr)", "", l))
    return f"// ---- {name}\n"+"\n".join(kept+out)


if __name__ == "__main__":
    text = "\n".join(convert(n) for n in ("app.h", "seq.c", "pitch.c", "control.c", "ui.c"))
    names = sorted(set(re.findall(r"^#define (\w+)", text, re.M)))
    with open(sys.argv[1], "w", encoding="utf-8", newline="\n") as f:
        f.write("// Made by firmware_class.py from firmware/src. Don't edit.\n"+text+"\n"+"\n".join("#undef "+n for n in names if n not in ("TICK_HZ", "VERSION"))+"\n")
