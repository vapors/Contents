import json
import pathlib
import re

BASE_MANIFEST = pathlib.Path("shapes_manifest_clean.json")
JSON_DIR = pathlib.Path("shapes_json")
OUT_MANIFEST = pathlib.Path("shapes_manifest_full.json")

DEFAULT_CATEGORIES = [
    "Platonic Solids",
    "Archimedean Solids",
    "Catalan Solids",
    "Kepler-Poinsot Solids",
    "Uniform Polyhedra",
    "Johnson Solids",
    "Prisms and Antiprisms",
    "Cupolae and Rotundae",
    "Compounds",
    "Duals",
    "Miscellaneous",
]

def normalize_name(name: str) -> str:
    name = (name or "").strip()
    name = re.sub(r"^[A-Z]\d+\s*:\s*", "", name)
    return name.strip()

def categorize(name: str) -> str:
    n = name.lower()

    if any(x in n for x in ["tetrahedron", "cube", "octahedron", "icosahedron", "dodecahedron"]):
        # avoid stealing more specific classes
        if not any(x in n for x in ["truncated", "snub", "stellated", "great", "small", "rhomb", "hemi"]):
            return "Platonic Solids"

    if any(x in n for x in ["great dodecahedron", "great icosahedron", "small stellated", "great stellated"]):
        return "Kepler-Poinsot Solids"

    if any(x in n for x in ["truncated", "snub", "rhombi", "cubocta", "icosidodeca"]):
        return "Archimedean Solids"

    if any(x in n for x in ["triakis", "pentakis", "disdyakis", "deltoidal", "tetrakis", "rhombic"]):
        return "Catalan Solids"

    if any(x in n for x in ["hemi", "hemidodeca", "hemiocta", "hemihexa", "icosihemi"]):
        return "Uniform Polyhedra"

    if any(x in n for x in ["gyro", "cupola", "rotunda", "elongated", "augmented", "diminished", "gyrate"]):
        # keep Cupola/Rotunda in their own bucket if obvious
        if "cupola" in n or "rotunda" in n:
            return "Cupolae and Rotundae"
        return "Johnson Solids"

    if "prism" in n or "antiprism" in n:
        return "Prisms and Antiprisms"

    if "compound" in n:
        return "Compounds"

    if any(x in n for x in ["dual", "deltoidal", "disdyakis", "triakis", "pentakis"]):
        return "Duals"

    return "Miscellaneous"

def load_json_name(json_path: pathlib.Path) -> str:
    data = json.loads(json_path.read_text(encoding="utf-8"))
    return normalize_name(data.get("name", json_path.stem))

def main():
    base = json.loads(BASE_MANIFEST.read_text(encoding="utf-8"))
    out = {"categories": {cat: [] for cat in DEFAULT_CATEGORIES}}

    seen = set()

    # keep current known-good entries
    for cat, items in base.get("categories", {}).items():
        out["categories"].setdefault(cat, [])
        for item in items:
            key = item.get("json_file") or item.get("name")
            if not key or key in seen:
                continue
            seen.add(key)
            item = dict(item)
            item["name"] = normalize_name(item.get("name", ""))
            out["categories"][cat].append(item)

    # add every remaining json file
    for json_file in sorted(JSON_DIR.glob("*.json")):
        jf = json_file.name
        if jf in seen:
            continue

        shape_name = load_json_name(json_file)
        cat = categorize(shape_name)

        out["categories"].setdefault(cat, [])
        out["categories"][cat].append({
            "name": shape_name,
            "json_file": jf,
            "txt_file": json_file.with_suffix(".txt").name,
            "page_url": "",
            "txt_url": "",
        })
        seen.add(jf)

    # sort entries
    for cat, items in out["categories"].items():
        items.sort(key=lambda x: x["name"].lower())

    # drop empty categories
    out["categories"] = {k: v for k, v in out["categories"].items() if v}

    OUT_MANIFEST.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"Wrote: {OUT_MANIFEST}")

if __name__ == "__main__":
    main()