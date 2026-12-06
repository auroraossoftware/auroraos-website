#!/usr/bin/env python3
"""
ingest_amd_processors.py
Parses all .xlsx workbooks in `AMD Chips/` (Embedded, Client/Workstation, Server),
preserves all 79 distinct data categories for every chip specified in the files,
merges with any existing non-overlapping legacy AMD entries, and writes the
external catalog to `data/amd-cpus.js` without bloating `app.js`.
"""

import datetime
import json
import os
import re
import zipfile
import xml.etree.ElementTree as ET

WORKSPACE = "/workspaces/auroraos-website"
AMD_DIR = os.path.join(WORKSPACE, "AMD Chips")
DATA_DIR = os.path.join(WORKSPACE, "data")
OUT_JS = os.path.join(DATA_DIR, "amd-cpus.js")
APP_JS = os.path.join(WORKSPACE, "app.js")

WORKBOOKS = [
    ("Processor Specifications.xlsx", "Client & Workstation"),
    ("Server Processor Specifications.xlsx", "Server & Enterprise"),
    ("Embedded Processor Specifications.xlsx", "Embedded"),
]

# Complete 79-column schema across all 3 AMD workbooks (+ source dataset)
AMD_CATEGORY_SCHEMA = [
    {
        "id": "identity",
        "title": "Identity & Lifecycle",
        "accent": "cyan",
        "fields": [
            {"key": "dataset", "label": "Source Catalog"},
            {"key": "name", "label": "Name"},
            {"key": "family", "label": "Family"},
            {"key": "series", "label": "Series"},
            {"key": "processorType", "label": "Processor Type"},
            {"key": "formFactor", "label": "Form Factor"},
            {"key": "formerCodename", "label": "Former Codename"},
            {"key": "cpuType", "label": "CPU Type"},
            {"key": "launchDate", "label": "Launch Date"},
            {"key": "lastTimeBuy", "label": "Last Time Buy"},
            {"key": "recNewDesigns", "label": "Recommended for new designs"},
            {"key": "pricing1ku", "label": "1kU Pricing"},
        ],
    },
    {
        "id": "compute",
        "title": "Compute & Cache Topology",
        "accent": "blue",
        "fields": [
            {"key": "cores", "label": "# of CPU Cores"},
            {"key": "threads", "label": "# of Threads"},
            {"key": "baseClock", "label": "Base Clock"},
            {"key": "cpuBaseFreq", "label": "CPU Base Freq."},
            {"key": "maxBoostClock", "label": "Max. Boost Clock"},
            {"key": "cpuMaxFreq", "label": "CPU Max Freq."},
            {"key": "allCoreBoost", "label": "All Core Boost Speed"},
            {"key": "l1Cache", "label": "L1 Cache"},
            {"key": "l2Cache", "label": "L2 Cache"},
            {"key": "totalL2Cache", "label": "Total L2 Cache"},
            {"key": "l3Cache", "label": "L3 Cache"},
            {"key": "totalL3Cache", "label": "Total L3 Cache"},
            {"key": "processTech", "label": "Processor Technology for CPU Cores"},
            {"key": "unlocked", "label": "Unlocked for Overclocking"},
        ],
    },
    {
        "id": "power",
        "title": "Power, Thermal & Cooling",
        "accent": "amber",
        "fields": [
            {"key": "defaultTdp", "label": "Default TDP"},
            {"key": "tdp", "label": "TDP"},
            {"key": "ctdp", "label": "AMD Configurable TDP (cTDP)"},
            {"key": "defaultCpuPower", "label": "Default CPU Power"},
            {"key": "defaultPpt", "label": "Default PPT"},
            {"key": "pptRange", "label": "PPT Range"},
            {"key": "tjmax", "label": "Max. Operating Temperature (Tjmax)"},
            {"key": "junctionTemp", "label": "Junction Temp Range"},
            {"key": "thermalPib", "label": "Thermal Solution (PIB)"},
            {"key": "thermalMpk", "label": "Thermal Solution (MPK)"},
            {"key": "recommendedCooler", "label": "Recommended Cooler"},
        ],
    },
    {
        "id": "memory",
        "title": "Memory Architecture & Bandwidth",
        "accent": "purple",
        "fields": [
            {"key": "sysMemType", "label": "System Memory Type"},
            {"key": "memType", "label": "Memory Type"},
            {"key": "memChannels", "label": "Memory Channels"},
            {"key": "memController", "label": "Memory Controller"},
            {"key": "sysMemSpec", "label": "System Memory Specification"},
            {"key": "perSocketMemBw", "label": "Per Socket Mem BW"},
        ],
    },
    {
        "id": "graphics",
        "title": "Integrated Graphics & Display",
        "accent": "green",
        "fields": [
            {"key": "gfxModel", "label": "Graphics Model"},
            {"key": "gpuBrand", "label": "GPU Brand"},
            {"key": "gfxCores", "label": "Graphics Core Count"},
            {"key": "gpuCu", "label": "GPU CU"},
            {"key": "gfxFreq", "label": "Graphics Frequency"},
            {"key": "gpuBase", "label": "GPU Base"},
            {"key": "gfxBoostFreq", "label": "Graphics Boost Frequency"},
            {"key": "gpuMax", "label": "GPU Max"},
            {"key": "numDisplays", "label": "# of Displays"},
            {"key": "maxRes", "label": "Max Resolution (for single display)"},
            {"key": "displayInterfaces", "label": "Display Interfaces"},
            {"key": "hwVideo", "label": "HW Video Encode / Decode"},
        ],
    },
    {
        "id": "ai",
        "title": "AI & Neural Processing (NPU)",
        "accent": "green",
        "fields": [
            {"key": "ryzenAi", "label": "AMD Ryzen™ AI"},
            {"key": "npuTops", "label": "NPU TOPS"},
            {"key": "overallTops", "label": "Overall TOPS"},
        ],
    },
    {
        "id": "io",
        "title": "Platform, Expansion & I/O",
        "accent": "cyan",
        "fields": [
            {"key": "cpuSocket", "label": "CPU Socket"},
            {"key": "platform", "label": "Platform"},
            {"key": "infrastructure", "label": "Infrastructure"},
            {"key": "socketCount", "label": "Socket Count"},
            {"key": "pcieVersion", "label": "PCI Express® Version"},
            {"key": "pcieLanes", "label": "PCIe® Lanes"},
            {"key": "gen4", "label": "Gen4"},
            {"key": "ethernet", "label": "Ethernet"},
            {"key": "usb", "label": "USB"},
            {"key": "usb32Gen2", "label": "USB 3.2 Gen2"},
            {"key": "sata", "label": "SATA"},
            {"key": "lowSpeedIf", "label": "Low Speed Interfaces"},
            {"key": "raidSupport", "label": "RAID Support"},
        ],
    },
    {
        "id": "ecosystem",
        "title": "OS Support, Security & Workloads",
        "accent": "blue",
        "fields": [
            {"key": "osSupport", "label": "*OS Support"},
            {"key": "securityProcessor", "label": "Security Processor"},
            {"key": "infinityGuard", "label": "AMD Infinity Guard"},
            {"key": "supportedTech", "label": "Supported Technologies"},
            {"key": "workloadAffinity", "label": "Workload Affinity"},
        ],
    },
    {
        "id": "packaging",
        "title": "Packaging & Product IDs",
        "accent": "purple",
        "fields": [
            {"key": "opn", "label": "OPN"},
            {"key": "pidBoxed", "label": "Product ID Boxed"},
            {"key": "pidTray", "label": "Product ID Tray"},
            {"key": "pidMpk", "label": "Product ID MPK"},
        ],
    },
]

HEADER_TO_KEY = {}
for grp in AMD_CATEGORY_SCHEMA:
    for f in grp["fields"]:
        if f["key"] != "dataset":
            HEADER_TO_KEY[f["label"]] = f["key"]


def col_to_idx(col_str):
    idx = 0
    for ch in col_str:
        if ch.isalpha():
            idx = idx * 26 + (ord(ch.upper()) - ord("A") + 1)
    return idx - 1


def parse_xlsx(path):
    """Parse the first worksheet of an .xlsx file into a list of dicts keyed by header."""
    with zipfile.ZipFile(path) as z:
        ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        strings = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall("m:si", ns):
                texts = [
                    t.text or ""
                    for t in si.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t")
                ]
                strings.append("".join(texts))

        root = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
        raw_rows = []
        for row in root.findall(".//m:sheetData/m:row", ns):
            row_dict = {}
            for c in row.findall("m:c", ns):
                ref = c.attrib.get("r", "")
                col_letters = "".join(ch for ch in ref if ch.isalpha())
                cidx = col_to_idx(col_letters) if col_letters else len(row_dict)
                t = c.attrib.get("t")
                v_el = c.find("m:v", ns)
                is_el = c.find("m:is", ns)
                val = ""
                if v_el is not None and v_el.text is not None:
                    val = strings[int(v_el.text)] if t == "s" else v_el.text
                elif is_el is not None:
                    val = "".join(
                        x.text or ""
                        for x in is_el.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t")
                    )
                row_dict[cidx] = val.strip()
            raw_rows.append(row_dict)

    headers = raw_rows[0]
    records = []
    for r in raw_rows[1:]:
        rec = {}
        for idx, h in headers.items():
            if not h:
                continue
            val = r.get(idx, "")
            if val != "":
                rec[h] = val
        if rec.get("Name"):
            records.append(rec)
    return headers, records


def convert_launch_date(val):
    if not val:
        return ""
    s = str(val).strip()
    if s.isdigit():
        num = int(s)
        if 20000 <= num <= 70000:
            dt = datetime.date(1899, 12, 30) + datetime.timedelta(days=num)
            return dt.strftime("%Y-%m-%d")
    return s


def clean_chip_title(raw_name):
    s = re.sub(r"[™®]", "", raw_name)
    # Fix missing space after Ryzen in entries like "AMD Ryzen™AI Max+ PRO 495"
    s = re.sub(r"\bRyzen([A-Z])", r"Ryzen \1", s)
    s = " ".join(s.split())
    return s


def normalize_match_key(name):
    s = re.sub(r"[™®]", "", name)
    s = re.sub(r"\bRyzen([A-Z])", r"Ryzen \1", s)
    s = re.sub(r"\s*with\s+radeon.*$", "", s, flags=re.I)
    s = re.sub(r"\s*\([^)]*\)\s*$", "", s)
    s = re.sub(r"\bprocessor\b", "", s, flags=re.I)
    s = s.replace("+", " plus ")
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    if not s.startswith("amd-"):
        s = "amd-" + s
    return s


def canonical_slug(name):
    s = re.sub(r"[™®]", "", name)
    s = re.sub(r"\bRyzen([A-Z])", r"Ryzen \1", s)
    s = s.replace("+", " plus ")
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    if not s.startswith("amd-"):
        s = "amd-" + s
    return s


def parse_existing_amd_entries():
    """Extract existing amd-* keys/entries from app.js (or data/amd-cpus.js on re-run)."""
    existing = {}

    if os.path.exists(APP_JS):
        with open(APP_JS, "r", encoding="utf-8") as f:
            js_text = f.read()
        marker = "/* --- 100 Specific AMD Chip Variants --- */"
        end_marker = "'apple-m4-m3':"
        if marker in js_text and end_marker in js_text:
            _, rest = js_text.split(marker, 1)
            amd_block, _ = rest.split(end_marker, 1)
            for m in re.finditer(r"'(amd-[^']+)':\s*\{([^}]+)\}", amd_block):
                key = m.group(1)
                body = m.group(2)
                entry = {}
                for fm in re.finditer(r"(\w+):\s*'((?:\\'|[^'])*)'", body):
                    entry[fm.group(1)] = fm.group(2).replace("\\'", "'")
                fac_m = re.search(r"factor:\s*([0-9.]+)", body)
                if fac_m:
                    entry["factor"] = float(fac_m.group(1))
                npu_m = re.search(r"npuSupported:\s*(true|false)", body)
                if npu_m:
                    entry["npuSupported"] = npu_m.group(1) == "true"
                existing[key] = entry

    if not existing and os.path.exists(OUT_JS):
        with open(OUT_JS, "r", encoding="utf-8") as f:
            txt = f.read()
        m = re.search(r"window\.AMD_CPU_CATALOG\s*=\s*(\{.*\});\s*$", txt, re.S)
        if m:
            try:
                existing = json.loads(m.group(1))
            except json.JSONDecodeError:
                pass

    return existing


def build_existing_lookup(existing):
    lookup = {}
    for k, entry in existing.items():
        if k in ("amd-zen5-ai", "amd-zen4", "amd-zen3"):
            continue
        name = entry.get("name", k)
        base = re.sub(r"\s*\([^)]*\)\s*$", "", name)
        base = re.sub(r'\s*"[^"]+"\s*', " ", base)
        variants = {
            k,
            normalize_match_key(base),
            normalize_match_key(k.replace("-", " ")),
        }
        # Handle app.js shortened slugs (threadripper without ryzen, emb vs embedded)
        for v in list(variants):
            variants.add(v.replace("amd-threadripper-", "amd-ryzen-threadripper-"))
            variants.add(v.replace("amd-ryzen-emb-", "amd-ryzen-embedded-"))
            variants.add(v.replace("amd-epyc-emb-", "amd-epyc-embedded-"))
            variants.add(v.replace("-pro-hx-", "-hx-pro-"))
        for v in variants:
            if v and v not in lookup:
                lookup[v] = k
    return lookup


def parse_first_float(val):
    if not val:
        return None
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)", str(val))
    return float(m.group(1)) if m else None


def clean_clock_display(val):
    if not val:
        return ""
    s = " ".join(str(val).split())
    s = re.sub(r"^Up to\s+", "", s, flags=re.I)
    return s


def derive_architecture_profile(clean_name, rec, datasets):
    """Derive architecture family, SIMD vector ISA, NPU, Linux driver, and compute factor."""
    n = clean_name.lower()
    series = rec.get("Series", "").lower()
    cpu_type = rec.get("CPU Type", "").lower()
    codename = rec.get("Former Codename", "").lower()
    family_raw = rec.get("Family", "").lower()
    os_sup = rec.get("*OS Support", "").lower()
    gfx = (rec.get("Graphics Model") or rec.get("GPU Brand") or "").lower()
    ryzen_ai = rec.get("AMD Ryzen™ AI", "").lower()
    npu_tops = rec.get("NPU TOPS", "")

    # Determine Zen generation / microarchitecture
    arch = "AMD x86_64"
    zen_gen = 0
    if (
        "zen 5" in cpu_type
        or any(k in codename for k in ["granite ridge", "strix", "fire range", "krackan", "gorgon", "turin", "shimada"])
        or any(k in series for k in ["9000", "9005", "9006", "8005", "4005", "2005", "ai 300", "ai max", "ai 400", "400 series", "x100"])
        or re.search(r"\b(9950|9900|9800|9700|9600|9996|9966|9846|9756|9965|9845|9755|9655|9575|9555)\b", n)
    ):
        arch = "Zen 5"
        zen_gen = 5
    elif (
        "zen 4" in cpu_type
        or any(k in codename for k in ["raphael", "phoenix", "hawk point", "dragon range", "genoa", "bergamo", "siena", "storm peak"])
        or any(k in series for k in ["7000", "8000", "8040", "7040", "7045", "9004", "8004", "4004"])
    ):
        arch = "Zen 4"
        zen_gen = 4
    elif (
        "zen 3" in cpu_type
        or any(k in codename for k in ["vermeer", "cezanne", "barcelo", "rembrandt", "chagall", "milan"])
        or any(k in series for k in ["5000", "6000", "7030", "7035", "7003", "v3000"])
    ):
        arch = "Zen 3"
        zen_gen = 3
    elif (
        "zen 2" in cpu_type
        or any(k in codename for k in ["matisse", "renoir", "lucienne", "castle peak", "rome", "mendocino"])
        or any(k in series for k in ["3000", "4000", "7020", "7002", "v2000"])
    ):
        arch = "Zen 2"
        zen_gen = 2
    elif "zen+" in cpu_type or any(k in codename for k in ["pinnacle", "picasso", "colfax"]) or any(k in series for k in ["2000", "r2000"]):
        arch = "Zen+"
        zen_gen = 1.5
    elif "zen" in cpu_type or any(k in codename for k in ["summit", "raven", "whitehaven", "naples", "dali", "pollock"]) or any(k in series for k in ["1000", "7001", "v1000", "r1000"]):
        arch = "Zen"
        zen_gen = 1
    elif "excavator" in cpu_type or "bristol" in codename or "carrizo" in codename or "stoney" in codename:
        arch = "Excavator"
    elif "steamroller" in cpu_type or "kaveri" in codename or "godavari" in codename:
        arch = "Steamroller"
    elif "jaguar" in cpu_type or "beema" in codename or "kabini" in codename or "mullins" in codename:
        arch = "Jaguar"
    elif "fx" in family_raw or "opteron" in n:
        arch = "Bulldozer / Piledriver"
    elif "phenom" in family_raw:
        arch = "K10 Stars"
    elif "a-series" in family_raw or "e-series" in family_raw or "athlon" in family_raw:
        arch = "AMD APU / x86_64"

    # Family display label
    parts = [arch]
    if rec.get("Former Codename"):
        parts.append(rec["Former Codename"])
    elif rec.get("Series"):
        parts.append(rec["Series"])
    family_label = " • ".join(parts)

    # Vector ISA
    if zen_gen >= 5:
        vector = "AVX-512 (Native 512-bit) + VNNI + BF16"
    elif zen_gen == 4:
        vector = "AVX-512 (256-bit Double-Pumped) + VNNI + BF16"
    elif zen_gen >= 2:
        vector = "AVX2 + FMA3 + BMI2"
    elif zen_gen >= 1:
        vector = "AVX2 + FMA3"
    elif arch in ("Excavator", "Steamroller", "Bulldozer / Piledriver"):
        vector = "AVX + FMA3 / FMA4 + AES"
    else:
        vector = "SSE4a / AVX x86_64"

    # NPU detection
    npu_supported = False
    npu_str = "None (Host CPU / Discrete GPU Offload)"
    if "Server & Enterprise" in datasets and "epyc" in n:
        npu_str = "Dedicated Enterprise AI Cluster / Instinct"
    elif npu_tops or ryzen_ai == "available" or any(k in n for k in ["ryzen ai", "8945", "8845", "8840", "8645", "8640", "7940", "7840", "7640"]):
        npu_supported = True
        if npu_tops:
            npu_str = f"AMD XDNA NPU ({npu_tops})"
        elif zen_gen >= 5:
            npu_str = "AMD XDNA 2 NPU (Up to 50 TOPS)"
        else:
            npu_str = "AMD XDNA NPU (Up to 16 TOPS)"

    # Driver stack
    is_server = "Server & Enterprise" in datasets or "epyc" in n or "opteron" in n
    if npu_supported:
        driver = "Linux 6.10+ (amdgpu_xdna / XRT + amdgpu)"
    elif is_server and zen_gen >= 5:
        driver = "Linux 6.11+ LTS Enterprise (amd_pstate / epyc)"
    elif is_server and zen_gen >= 4:
        driver = "Linux 6.6+ LTS Enterprise (amd_pstate / kfd)"
    elif is_server:
        driver = "Linux 5.15+ LTS Enterprise (amdgpu / edac)"
    elif zen_gen >= 5:
        driver = "Linux 6.10+ (amdgpu / amd_pstate)"
    elif zen_gen >= 4:
        driver = "Linux 6.6+ LTS (amdgpu / kfd)"
    elif zen_gen >= 2:
        driver = "Linux 5.15+ LTS (amdgpu)"
    else:
        driver = "Linux LTS x86_64 (amdgpu / radeon)"

    if "rhel" in os_sup or "ubuntu" in os_sup:
        if "RHEL" not in driver and "Ubuntu" not in driver:
            driver += " • RHEL/Ubuntu Certified"

    # Compute factor heuristic for inference calculator
    cores_num = parse_first_float(rec.get("# of CPU Cores")) or 4
    boost_ghz = parse_first_float(rec.get("Max. Boost Clock") or rec.get("CPU Max Freq.") or rec.get("Base Clock") or rec.get("CPU Base Freq.")) or 3.0
    if "mhz" in (rec.get("Max. Boost Clock") or rec.get("Base Clock") or "").lower():
        boost_ghz /= 1000.0

    base_gen = {5: 1.14, 4: 1.04, 3: 0.90, 2: 0.80, 1.5: 0.72, 1: 0.66}.get(zen_gen, 0.50)
    core_bonus = min(0.32, (cores_num ** 0.5) * 0.03)
    clock_bonus = max(-0.08, min(0.12, (boost_ghz - 3.5) * 0.04))
    npu_bonus = 0.04 if npu_supported else 0.0
    factor = round(max(0.38, min(1.65, base_gen + core_bonus + clock_bonus + npu_bonus)), 2)

    return family_label, vector, npu_str, npu_supported, driver, factor


def merge_specs(target_specs, rec):
    for header, val in rec.items():
        key = HEADER_TO_KEY.get(header)
        if not key:
            continue
        if header == "Launch Date":
            val = convert_launch_date(val)
        if key not in target_specs or not target_specs[key]:
            target_specs[key] = val
        elif val and val not in target_specs[key].split(" • "):
            target_specs[key] = f"{target_specs[key]} • {val}"


def main():
    os.makedirs(DATA_DIR, exist_ok=True)
    existing_amd = parse_existing_amd_entries()
    existing_lookup = build_existing_lookup(existing_amd)
    print(f"Found {len(existing_amd)} existing AMD entries in current workspace.")

    merged_chips = {}
    used_keys = set()
    key_by_norm = {}

    total_rows_read = 0
    for filename, dataset_label in WORKBOOKS:
        path = os.path.join(AMD_DIR, filename)
        if not os.path.exists(path):
            raise FileNotFoundError(f"Missing workbook: {path}")
        _, records = parse_xlsx(path)
        total_rows_read += len(records)
        print(f"Parsed {len(records)} rows from {filename} [{dataset_label}]")

        for rec in records:
            raw_name = rec["Name"]
            canon_k = canonical_slug(raw_name)
            norm_k = normalize_match_key(raw_name)

            if canon_k in key_by_norm:
                slug = key_by_norm[canon_k]
                entry = merged_chips[slug]
                if dataset_label not in entry["datasets"]:
                    entry["datasets"].append(dataset_label)
                merge_specs(entry["specs"], rec)
                entry["specs"]["dataset"] = " • ".join(entry["datasets"])
                # Also merge combined record fields for summary derivation
                for hk, hv in rec.items():
                    if hk not in entry["_raw"] or not entry["_raw"][hk]:
                        entry["_raw"][hk] = hv
            else:
                slug = existing_lookup.get(canon_k) or existing_lookup.get(norm_k)
                if not slug or slug in used_keys:
                    slug = canon_k
                    if slug in used_keys:
                        slug = f"{slug}-{dataset_label.split()[0].lower()}"
                    if slug in used_keys:
                        slug = f"{slug}-{len(used_keys)}"
                used_keys.add(slug)
                key_by_norm[canon_k] = slug

                specs = {}
                merge_specs(specs, rec)
                specs["dataset"] = dataset_label
                merged_chips[slug] = {
                    "datasets": [dataset_label],
                    "specs": specs,
                    "_raw": dict(rec),
                }

    # Finalize structured catalog entries for Excel chips
    catalog = {}
    for slug, bundle in merged_chips.items():
        rec = bundle["_raw"]
        specs = bundle["specs"]
        datasets = bundle["datasets"]
        clean_name = clean_chip_title(rec["Name"])

        cores = rec.get("# of CPU Cores", "").strip() or "—"
        threads = rec.get("# of Threads", "").strip() or (cores if cores != "—" else "—")

        base_freq = clean_clock_display(rec.get("Base Clock") or rec.get("CPU Base Freq.")) or "—"
        turbo_freq = clean_clock_display(rec.get("Max. Boost Clock") or rec.get("CPU Max Freq.")) or base_freq

        tdp_raw = rec.get("Default TDP") or rec.get("TDP") or ""
        if not tdp_raw and rec.get("Default CPU Power"):
            m = re.match(r"([0-9]+\s*W)", rec["Default CPU Power"], re.I)
            tdp_raw = m.group(1) if m else rec["Default CPU Power"]
        tdp = tdp_raw.strip() or "—"

        family_label, vector, npu_str, npu_supported, driver, factor = derive_architecture_profile(
            clean_name, rec, datasets
        )

        litho = rec.get("Processor Technology for CPU Cores", "").strip()
        if not litho:
            if "Zen 5" in family_label:
                litho = "TSMC 4nm / 3nm"
            elif "Zen 4" in family_label:
                litho = "TSMC 5nm / 4nm"
            elif "Zen 3" in family_label or "Zen 2" in family_label:
                litho = "TSMC 7nm"
            elif "Zen+" in family_label:
                litho = "12nm FinFET"
            elif "Zen" in family_label:
                litho = "14nm FinFET"
            else:
                litho = "—"

        l3 = rec.get("L3 Cache") or rec.get("Total L3 Cache") or ""
        l2 = rec.get("L2 Cache") or rec.get("Total L2 Cache") or ""
        if l3:
            cache = f"{l3} L3"
        elif l2:
            cache = f"{l2} L2"
        else:
            cache = "—"

        mem_type = (rec.get("System Memory Type") or rec.get("Memory Type") or "").strip()
        mem_spec = rec.get("System Memory Specification", "").strip()
        if mem_type and mem_spec:
            memory_types = f"{mem_type} ({mem_spec})"
        else:
            memory_types = mem_type or mem_spec or "—"

        mem_ch = rec.get("Memory Channels", "").strip()
        if not mem_ch and rec.get("Memory Controller"):
            mc_m = re.search(r"([0-9]+)\s*Channel", rec["Memory Controller"], re.I)
            mem_ch = mc_m.group(1) if mc_m else rec["Memory Controller"]
        memory_channels = mem_ch or "—"

        socket = (rec.get("CPU Socket") or rec.get("Platform") or rec.get("Infrastructure") or "—").strip()

        gfx = (rec.get("Graphics Model") or rec.get("GPU Brand") or "").strip()
        if gfx:
            igpu = gfx
        elif "Server & Enterprise" in datasets:
            igpu = "None (Server / Discrete)"
        else:
            igpu = "None (Discrete Required)"

        launch_date = convert_launch_date(rec.get("Launch Date", ""))
        ltb = rec.get("Last Time Buy", "").strip()
        if ltb:
            status = f"Embedded (LTB {ltb})" if int(ltb) >= 2026 else f"Discontinued (LTB {ltb})"
        elif any(x in rec.get("Family", "") for x in ["A-Series", "E-Series", "FX-Series", "Phenom", "PRO A-Series"]) or "Opteron" in clean_name:
            status = "Legacy / Discontinued"
        else:
            status = "Launched"

        release_date = launch_date or (f"LTB {ltb}" if ltb else "—")
        segment = (rec.get("Form Factor") or (" • ".join(datasets))).strip()
        max_temp = (rec.get("Max. Operating Temperature (Tjmax)") or rec.get("Junction Temp Range") or "—").strip()

        summary_bits = []
        if cores != "—":
            summary_bits.append(f"{cores}C/{threads}T" if threads not in ("—", cores) else f"{cores}C")
        if turbo_freq != "—":
            summary_bits.append(turbo_freq)
        if tdp != "—":
            summary_bits.append(tdp)
        display_name = f"{clean_name} ({', '.join(summary_bits)})" if summary_bits else clean_name

        catalog[slug] = {
            "name": display_name,
            "family": family_label,
            "npu": npu_str,
            "vector": vector,
            "driver": driver,
            "factor": factor,
            "npuSupported": npu_supported,
            "cores": cores,
            "threads": threads,
            "baseFreq": base_freq,
            "turboFreq": turbo_freq,
            "tdp": tdp,
            "lithography": litho,
            "cache": cache,
            "maxMemory": "—",
            "memoryTypes": memory_types,
            "memoryChannels": memory_channels,
            "socket": socket,
            "igpu": igpu,
            "status": status,
            "releaseDate": release_date,
            "segment": segment,
            "maxTemp": max_temp,
            "datasets": datasets,
            "specs": specs,
        }

    # Preserve any unmatched legacy amd-* entries that existed previously in app.js
    superseded = {"amd-ryzen-ai-9-pro-hx-375", "amd-ryzen-ai-9-pro-hx-370"}
    legacy_preserved = 0
    for k, entry in existing_amd.items():
        if k in ("amd-zen5-ai", "amd-zen4", "amd-zen3") or k in catalog or k in superseded:
            continue
        legacy_preserved += 1
        preserved = dict(entry)
        preserved.setdefault("datasets", ["Legacy Catalog"])
        if "specs" not in preserved:
            preserved["specs"] = {
                "dataset": "Legacy Catalog",
                "name": entry.get("name", k),
                "family": entry.get("family", "AMD x86_64"),
                "cores": entry.get("cores", "—"),
                "threads": entry.get("threads", "—"),
                "baseClock": entry.get("baseFreq", "—"),
                "maxBoostClock": entry.get("turboFreq", "—"),
                "defaultTdp": entry.get("tdp", "—"),
                "processTech": entry.get("lithography", "—"),
                "l3Cache": entry.get("cache", "—"),
                "sysMemType": entry.get("memoryTypes", "—"),
                "memChannels": entry.get("memoryChannels", "—"),
                "cpuSocket": entry.get("socket", "—"),
                "gfxModel": entry.get("igpu", "—"),
                "launchDate": entry.get("releaseDate", "—"),
                "formFactor": entry.get("segment", "—"),
                "tjmax": entry.get("maxTemp", "—"),
            }
        catalog[k] = preserved

    # Write data/amd-cpus.js
    header_comment = (
        "/**\n"
        " * Aurora OS Hardware Checker — Comprehensive AMD Silicon Catalog\n"
        f" * Generated by scripts/ingest_amd_processors.py ({len(catalog)} AMD processors, 79 official spec categories)\n"
        " */\n"
    )
    js_payload = (
        header_comment
        + "window.AMD_CATEGORY_SCHEMA = "
        + json.dumps(AMD_CATEGORY_SCHEMA, ensure_ascii=False, indent=2)
        + ";\n\nwindow.AMD_CPU_CATALOG = "
        + json.dumps(catalog, ensure_ascii=False, separators=(",", ":"))
        + ";\n"
    )

    with open(OUT_JS, "w", encoding="utf-8") as f:
        f.write(js_payload)

    print(
        f"Wrote {OUT_JS}: {len(catalog)} total AMD entries "
        f"({len(merged_chips)} from {total_rows_read} workbook rows + {legacy_preserved} preserved legacy entries)."
    )

    # Strip old inline AMD chip entries from app.js if still present
    with open(APP_JS, "r", encoding="utf-8") as f:
        app_text = f.read()

    amd_start = "/* --- 100 Specific AMD Chip Variants --- */"
    apple_start = "    'apple-m4-m3': {"
    if amd_start in app_text and apple_start in app_text:
        before, rest = app_text.split(amd_start, 1)
        _, after = rest.split(apple_start, 1)
        replacement_comment = (
            "/* --- Specific AMD Chip Variants loaded externally from data/amd-cpus.js --- */\n"
            "    ...(window.AMD_CPU_CATALOG || {}),\n"
        )
        new_app_text = before + replacement_comment + apple_start + after
        with open(APP_JS, "w", encoding="utf-8") as f:
            f.write(new_app_text)
        print("Removed inline AMD chip entries from app.js and linked window.AMD_CPU_CATALOG.")
    else:
        print("app.js already uses external AMD catalog.")


if __name__ == "__main__":
    main()
