"""Convert MegaMek .mtf 'Mech files into small per-unit JSON files for hosting.

Usage:  python -I tools/build_mechs.py <mm-data meks folder> <output folder>
  e.g.  python -I tools/build_mechs.py ../mm-data-src/data/mekfiles/meks .

Writes:
  mechs/<slug>.json   one file per variant (weapons with locations, crits, armor, ...)
  index.json          { "models": { "AS7-D": ["atlas-as7-d"], ... }, "units": [ {...summary...} ] }

Source data: MegaMek Data (C) The MegaMek Team, CC BY-NC-SA 4.0.
"""
import json
import os
import re
import sys
from collections import Counter

LOC_CODES = {
    "Head": "HD", "Center Torso": "CT", "Left Torso": "LT", "Right Torso": "RT",
    "Left Arm": "LA", "Right Arm": "RA", "Left Leg": "LL", "Right Leg": "RL",
    "Front Left Leg": "FLL", "Front Right Leg": "FRL",
    "Rear Left Leg": "RLL", "Rear Right Leg": "RRL", "Center Leg": "CL",
}
# Armor keys in the file -> (location code, facing)
ARMOR_KEYS = {
    "hd": ("HD", "front"), "ct": ("CT", "front"), "lt": ("LT", "front"), "rt": ("RT", "front"),
    "la": ("LA", "front"), "ra": ("RA", "front"), "ll": ("LL", "front"), "rl": ("RL", "front"),
    "fll": ("FLL", "front"), "frl": ("FRL", "front"), "rll": ("RLL", "front"),
    "rrl": ("RRL", "front"), "cl": ("CL", "front"),
    "rtc": ("CT", "rear"), "rtl": ("LT", "rear"), "rtr": ("RT", "rear"),
}
SCALAR_KEYS = {
    "chassis": "chassis", "model": "model", "clanname": "clan_name", "config": "config",
    "techbase": "techbase", "era": "era", "rules level": "rules_level", "role": "role",
    "source": "source", "engine": "engine", "structure": "structure", "myomer": "myomer",
    "cockpit": "cockpit", "gyro": "gyro", "heat sinks": "heat_sinks", "armor": "armor_type",
    "base chassis heat sinks": "base_chassis_heat_sinks",
}
INT_KEYS = {"mass": "mass", "walk mp": "walk", "jump mp": "jump", "mul id": "mul_id",
            "era": "era", "rules level": "rules_level"}
FLUFF_KEYS = {"overview", "capabilities", "deployment", "history", "manufacturer",
              "primaryfactory", "notes", "fluffdate", "systemmanufacturer", "systemmode",
              "uuid", "generator", "published", "availability"}


def norm(name):
    """Loose equipment-name key so 'ISERMediumLaser (R)' matches 'ER Medium Laser'."""
    n = name.lower()
    n = re.sub(r"\((r|omni|omnipod|os|t)\)", "", n)
    n = re.sub(r"[^a-z0-9]", "", n)
    for prefix in ("is", "cl"):
        if n.startswith(prefix) and len(n) > len(prefix) + 2:
            n = n[len(prefix):]
            break
    return n


def to_int(s):
    m = re.search(r"-?\d+", s)
    return int(m.group()) if m else None


def slugify(s):
    s = s.lower().replace("'", "")
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "unnamed"


def parse_mtf(text):
    unit = {"quirks": [], "weapon_quirks": [], "armor": {}, "weapons": [], "crits": {}}
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        i += 1
        if not line or line.startswith("#"):
            continue
        # Critical-slot block: "Left Arm:" followed by slot lines until blank.
        if line.endswith(":") and line[:-1] in LOC_CODES:
            code = LOC_CODES[line[:-1]]
            slots = []
            while i < len(lines) and lines[i].strip():
                slots.append(lines[i].strip())
                i += 1
            unit["crits"][code] = slots
            continue
        m = re.match(r"^([A-Za-z][A-Za-z ]*?):(.*)$", line)
        if not m:
            continue
        key, val = m.group(1).strip().lower(), m.group(2).strip()
        if key == "weapons":
            count = to_int(val) or 0
            for _ in range(count):
                if i >= len(lines) or not lines[i].strip():
                    break
                raw = lines[i].strip()
                i += 1
                name, _, loc = raw.rpartition(",")
                unit["weapons"].append({"name": name.strip(), "location": LOC_CODES.get(loc.strip(), loc.strip())})
        elif key.endswith(" armor") and key[:-6] in ARMOR_KEYS:
            code, facing = ARMOR_KEYS[key[:-6]]
            unit["armor"].setdefault(code, {})[facing] = to_int(val.split(":")[-1])
        elif key == "quirk":
            unit["quirks"].append(val)
        elif key == "weaponquirk":
            unit["weapon_quirks"].append(val)
        elif key in INT_KEYS:
            unit[INT_KEYS[key]] = to_int(val)
        elif key in SCALAR_KEYS:
            unit[SCALAR_KEYS[key]] = val
        elif key in FLUFF_KEYS:
            continue
    return unit


def mark_rear_and_ammo(unit, warnings):
    """Rear mounting is only marked in crit slots ('Medium Laser (R)'); copy it onto weapons."""
    by_loc = {}
    for w in unit["weapons"]:
        by_loc.setdefault(w["location"], []).append(w)
    for loc, weapons in by_loc.items():
        slots = unit["crits"].get(loc, [])
        total = Counter(norm(s) for s in slots)
        rear = Counter(norm(s) for s in slots if "(R)" in s)
        names = Counter(norm(w["name"]) for w in weapons)
        for key, rear_slots in rear.items():
            n = names.get(key, 0)
            if n == 0:
                warnings.append(f"{unit.get('chassis')} {unit.get('model')}: rear crit '{key}' in {loc} has no weapon")
                continue
            size = max(1, total[key] // n)
            rear_count = rear_slots // size
            for w in weapons:
                if rear_count == 0:
                    break
                if norm(w["name"]) == key and not w.get("rear"):
                    w["rear"] = True
                    rear_count -= 1
    for w in unit["weapons"]:
        if "(OS)" in w["name"]:
            w["one_shot"] = True
    unit["ammo"] = [
        {"name": s.replace("(R)", "").strip(), "location": loc}
        for loc, slots in unit["crits"].items() for s in slots if "ammo" in s.lower()
    ]


def main():
    src, out = sys.argv[1], sys.argv[2]
    mech_dir = os.path.join(out, "mechs")
    os.makedirs(mech_dir, exist_ok=True)
    models, units, warnings, used = {}, [], [], set()
    for root, _, files in os.walk(src):
        for f in sorted(files):
            if not f.lower().endswith(".mtf"):
                continue
            path = os.path.join(root, f)
            with open(path, encoding="utf-8", errors="replace") as fh:
                unit = parse_mtf(fh.read())
            if not unit.get("chassis"):
                warnings.append(f"{path}: no chassis, skipped")
                continue
            mark_rear_and_ammo(unit, warnings)
            unit["source_file"] = os.path.relpath(path, src).replace("\\", "/")
            slug = slugify(f"{unit['chassis']} {unit.get('model', '')}")
            base, n = slug, 2
            while slug in used:
                slug, n = f"{base}-{n}", n + 1
            used.add(slug)
            unit["slug"] = slug
            with open(os.path.join(mech_dir, slug + ".json"), "w", encoding="utf-8") as fh:
                json.dump(unit, fh, ensure_ascii=False, separators=(",", ":"))
            models.setdefault(unit.get("model", ""), []).append(slug)
            units.append({k: unit.get(k) for k in ("slug", "chassis", "model", "mass", "config", "techbase", "era", "mul_id")})
    units.sort(key=lambda u: (u["chassis"], u["model"] or ""))
    with open(os.path.join(out, "index.json"), "w", encoding="utf-8") as fh:
        json.dump({"models": models, "units": units}, fh, ensure_ascii=False, separators=(",", ":"))
    # Hand-written aliases for codes the TTS roster spells differently (aliases.json).
    alias_path = os.path.join(out, "aliases.json")
    if os.path.exists(alias_path):
        with open(alias_path, encoding="utf-8") as fh:
            aliases = json.load(fh).get("aliases", {})
        for key, entry in aliases.items():
            if entry["slug"] not in used:
                print(f"  alias {key}: unknown slug {entry['slug']}")
                continue
            if key in models and "|" not in key:
                print(f"  alias {key}: shadows a real model code, skipped")
                continue
            models[key] = [entry["slug"]]
        print(f"{len(aliases)} aliases merged")
    # Lean model-code -> slug map so clients can resolve "AS7-D" without the full index.
    with open(os.path.join(out, "models.json"), "w", encoding="utf-8") as fh:
        json.dump(models, fh, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    print(f"{len(units)} units written to {mech_dir}")
    print(f"{len(warnings)} warnings")
    for w in warnings[:25]:
        print("  " + w)


if __name__ == "__main__":
    main()
