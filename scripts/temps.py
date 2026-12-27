#!/usr/bin/env -S python3 -I
"""The temperatures the CPU / memory panel (SysInfoPanel) shows, read from hwmon in sysfs only.

  temps.py [HWMON_DIR]    HWMON_DIR defaults to /sys/class/hwmon; the tests point it at a fake tree

Prints one line per reading, in milli-°C as sysfs gives it:
  TEMP CPU <m°C>                   the one CPU sensor, by the order below
  TEMP GPU <m°C>                   the one GPU sensor, by the order below (amdgpu: its edge sensor)
  TEMP GPU junction <m°C>          amdgpu's hot spot, only when the chosen GPU has one
  TEMP nvme <label> <node> <m°C>   every NVMe sensor; the device node is appended because an NVMe's hwmon number
                                   does not follow its nvme number (hwmon1 can be nvme1 and hwmon2 nvme0)
  VRAM <used> <total>              bytes, from mem_info_vram_used / _total in the chosen GPU's own PCI device folder
                                   (hwmon's `device` link, so it is that card and no other); only amdgpu has these
                                   files, so Intel, nouveau and NVIDIA's own driver print nothing and the row hides
A missing, unreadable or non-numeric sensor prints nothing, which hides its row. Always exits 0, prints no errors.

Order (lower wins; on a tie the first hwmon, by name, wins), all in SENSORS below:
  CPU  1 k10temp (Tctl)   2 zenpower (Tctl, then Tdie)   3 coretemp (Package id 0)   9 acpitz
       k10temp and zenpower never load together; acpitz is a board zone, not the CPU, so it is only the last resort.
  GPU  1 amdgpu with a junction sensor (a discrete card)   2 other amdgpu (an APU's)   3 nouveau   4 xe (pkg)
       5 i915 (pkg). A discrete card beats the integrated one on a hybrid laptop. NVIDIA's own driver has no hwmon.
  A sensor without the expected label falls back to the hwmon's first temperature.

Python rather than sh: the scripts are Python stdlib, and one table can hold each chip's row, rank and labels,
where the sh version spelled the chip names out twice. Runs every 2 s while the panel is open, so it only reads files.
VRAM is read here rather than by a second process: the GPU is already chosen and its hwmon folder found.
"""
import glob
import os
import re
import sys

# hwmon name: (row, rank, labels tried in order, (hot-spot label, rank when that sensor reads) or None)
SENSORS = {
    "k10temp": ("CPU", 1, ("Tctl",), None),
    "zenpower": ("CPU", 2, ("Tctl", "Tdie"), None),
    "coretemp": ("CPU", 3, ("Package id 0",), None),
    "acpitz": ("CPU", 9, (), None),
    "amdgpu": ("GPU", 2, ("edge",), ("junction", 1)),
    "nouveau": ("GPU", 3, (), None),
    "xe": ("GPU", 4, ("pkg",), None),
    "i915": ("GPU", 5, ("pkg",), None),
}


def read(path):
    """The file's text without the trailing newline, None when it cannot be read."""
    try:
        with open(path, errors="replace") as f:
            return f.read().rstrip("\n")
    except OSError:
        return None


def num(v):
    """Whole numbers only, so a stray line cannot reach the panel's parser."""
    return v is not None and re.fullmatch(r"-?[0-9]+", v) is not None


def labelled(h, label):
    """The reading of h's first sensor with that label, None when there is none."""
    for lab in sorted(glob.glob(os.path.join(h, "temp*_label"))):
        if read(lab) == label:
            v = read(lab[: -len("_label")] + "_input")
            if v is not None:
                return v
    return None


def first(h):
    """The reading of h's first readable temperature sensor."""
    for f in sorted(glob.glob(os.path.join(h, "temp*_input"))):
        v = read(f)
        if v is not None:
            return v
    return None


def main():
    root = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else "/sys/class/hwmon"
    best = {}  # row -> (rank, reading, hot-spot reading or None, hwmon folder)
    for h in sorted(glob.glob(os.path.join(root, "hwmon*"))):
        name = read(os.path.join(h, "name"))
        if name is None:
            continue
        if name == "nvme":
            node = os.path.basename(os.path.realpath(os.path.join(h, "device")))
            for f in sorted(glob.glob(os.path.join(h, "temp*_input"))):
                v = read(f)
                if num(v):
                    print(f"TEMP nvme {read(f[: -len('_input')] + '_label') or ''} {node} {v}")
            continue
        if name not in SENSORS:
            continue
        row, rank, labels, hot = SENSORS[name]
        t = next((v for v in (labelled(h, lab) for lab in labels) if v), None)
        j = None
        if hot:
            j = labelled(h, hot[0])
            if num(j):
                rank = hot[1]
            else:
                j = None
        if not num(t):
            t = first(h)
        if not num(t):
            continue
        if rank < best.get(row, (99,))[0]:
            best[row] = (rank, t, j, h)
    if "CPU" in best:
        print(f"TEMP CPU {best['CPU'][1]}")
    if "GPU" in best:
        print(f"TEMP GPU {best['GPU'][1]}")
        if best["GPU"][2] is not None:
            print(f"TEMP GPU junction {best['GPU'][2]}")
        dev = os.path.join(best["GPU"][3], "device")
        used = read(os.path.join(dev, "mem_info_vram_used"))
        total = read(os.path.join(dev, "mem_info_vram_total"))
        if num(used) and num(total) and int(total) > 0:
            print(f"VRAM {used} {total}")


if __name__ == "__main__":
    try:
        main()
    except Exception:  # a panel row, not worth a traceback on the bar's stderr
        pass
    sys.exit(0)
