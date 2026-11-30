#!/usr/bin/env python3
"""Simulated publications-check results for a fictional "Example Proteomics Core", written to the real page.

Every lab, person, paper and journal here is made up; the counts are invented for a mid-sized core and are not
scaled from any real core's results. The page is written by core_financials.paper_page, the same code `run.py publications` uses.
Run: python sample_data/paper_check_example.py [out.html]   (default docs/paper-check-example.html)
"""
from __future__ import annotations

import random
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core_financials import paper_page  # noqa: E402
from core_financials import publications as P  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "docs" / "paper-check-example.html"
BUILT = date(2026, 11, 30)
SYLL_A = ["Var", "Bel", "Cor", "Dal", "Est", "Fen", "Gor", "Hal", "Isk", "Jor", "Kel", "Lun", "Mor", "Nev", "Ost",
          "Pell", "Quin", "Ros", "Sav", "Tor", "Ulm", "Vex", "Wyn", "Yar", "Zel"]
SYLL_B = ["anth", "ewick", "orrow", "ishby", "aquin", "ondel", "ustry", "emoor", "arvel", "ilton", "ach", "erly"]
FIRST = ["Ariel", "Bryn", "Cass", "Dara", "Emery", "Finn", "Gale", "Harper", "Indy", "Jules", "Kai", "Lane", "Morgan",
         "Noor", "Oakley", "Parker", "Quinn", "Reese", "Sage", "Tatum", "Rowan", "Ellis", "Shay", "Toby"]
STAFF = ["Belanth", "Corewick", "Halorrow"]
CONFIG = {
    "core_names": ["Example Proteomics Core", "Example Proteomics Facility", *STAFF],
    "other_facilities": ["Example Metabolomics Center", "Example Mass Spectrometry Facility"],
    "technique_terms": ["mass spectrometry", "LC-MS/MS", "Orbitrap", "timsTOF", "DIA-NN"],
    "technique_also": ["trypsin", "peptide*", "proteomic*"],
    "institution": "Davis", "core_staff": STAFF,
    "core_grants": [{"instrument": "Orbitrap Lumos", "ack": ["S10OD000001"]},
                    {"instrument": "Exploris 480", "ack": ["S10OD000002"]},
                    {"instrument": "timsTOF", "ack": ["Example Foundation"]}],
}
GENES = ["TP53", "MYC", "SIRT3", "HSP90", "mTORC1", "YAP1", "NRF2", "PINK1", "TFEB", "STAT3", "AMPK", "KRAS",
         "BRD4", "Parkin", "HIF1A", "LRRK2", "CD47", "PD-L1", "FOXO3", "ATG7", "SOD1", "Tau", "APOE", "GLUT4"]
PROCESSES = ["mitochondrial proteostasis", "stress granule assembly", "lysosomal turnover", "T cell exhaustion",
             "lipid droplet remodeling", "synaptic vesicle cycling", "nuclear export", "ciliary trafficking",
             "ferroptosis", "the unfolded protein response", "milk fat globule secretion", "seed storage protein folding",
             "phase separation", "insulin signaling", "extracellular matrix stiffening", "viral replication"]
MODELS = ["mouse liver", "human plasma", "zebrafish larvae", "Arabidopsis roots", "iPSC-derived neurons",
          "bovine milk", "canine tumors", "rice endosperm", "patient CSF", "primary macrophages", "yeast",
          "equine synovial fluid", "tomato fruit", "organoids", "rhesus macaque serum"]
FRAMES = ["{g} regulates {p} in {m}", "Proteomic profiling of {p} in {m}", "{g} loss rewires {p} in {m}",
          "A quantitative atlas of {p} in {m}", "{g}-dependent control of {p} in {m}",
          "Phosphoproteomics reveals {g} as a driver of {p} in {m}", "Sex differences in {p} in {m}"]
JOURNALS = ["Journal of Example Proteomics", "Example Cell Reports", "Molecular & Cellular Examples",
            "Example Plant Physiology", "Example Communications", "Journal of Example Biological Chemistry",
            "Example Scientific Reports", "Example Veterinary Research", "Example Nutrition"]
SERVICES = ["LC-MS/MS DIA", "Protein ID (gel band)", "Phosphopeptide enrichment", "TMT labeling", "Amino acid analysis",
            "Intact mass", "Data analysis (hour)"]
EVIDENCE = {
    "likely_core": [("Davis lab; Orbitrap Lumos DIA", "Methods describe nanoLC on an Orbitrap Fusion Lumos at UC Davis; "
                     "the first author submitted samples to the core that year; no facility named."),
                    ("Davis; timsTOF DIA-NN", "timsTOF DIA searched with DIA-NN, matching the core's workflow; a "
                     "submitter is first author; acknowledgments thank no facility."),
                    ("Davis; Exploris 480", "Exploris 480 DIA at UC Davis the month after the lab's order; the "
                     "lab owns no mass spec; no facility named."),
                    ("Davis; amino acid analysis", "Amino acid analysis on the core's instrument model; a lab member "
                     "ordered it from the core; methods name no facility."),
                    ("Davis; Lumos TMT", "TMT-labeled peptides on an Orbitrap Lumos at Davis; the PI's lab "
                     "ordered TMT labeling from the core that spring.")],
    "credits_core": [("Example Proteomics Core (other words)", "Thanks “the campus proteomics core” and a "
                      "staff member by first name; the methods are the core's write-up.")],
    "other_facility": [("Example Metabolomics Center", "LC-MS of metabolites at the Example Metabolomics Center; the "
                        "protein work was western blots."),
                       ("Another university's proteomics facility", "Proteomics done by a co-author's facility at "
                        "another university, named in the methods."),
                       ("Commercial service", "Samples sent to a commercial proteomics company, named in the methods.")],
    "in_house": [("Lab's own Q Exactive", "The lab's own instrument, named with the lab's grant in the methods."),
                 ("Lab's own Exploris", "Methods say the samples were run on the lab's Exploris 240.")],
    "no_new_proteomics": [("-", "Cites earlier proteomics data from the lab; no new mass spec in this paper."),
                          ("-", "Reanalysis of public data sets; no samples were run."),
                          ("-", "Review-style perspective; no new data.")],
    "unclear": [("Unclear", "Methods say “as described previously” and cite an earlier paper; no "
                 "instrument or facility named."),
                ("Unclear", "Mass spec mentioned in a figure legend only; no methods for it.")],
}
METHODS_EVIDENCE = {
    "core": ["nanoLC on an Orbitrap Fusion Lumos, DIA, searched with DIA-NN; matches the core's write-up",
             "timsTOF diaPASEF with the core's grant line and settings", "Exploris 480 DIA with the S10 line"],
    "not": ["one line: “samples were sent to the proteomics core”; no instrument or settings",
            "describes a Q Exactive the lab owns; the core is thanked for sample prep only",
            "“as described previously” with no instrument named"],
    "cant": ["methods not shown in the free version"],
}
# Distinct papers per outcome: invented for a mid-sized core, deliberately not scaled from any real core's run.
VERDICTS = {"likely_core": 10, "credits_core": 4, "other_facility": 34, "in_house": 16, "no_new_proteomics": 41,
            "unclear": 18}
N_NAMED, N_NAMED_ELSEWHERE, N_LIBRARY, N_ASK = 63, 3, 21, 8
N_NO_STAFF, N_METHODS_NOT, N_EXCERPTS, N_NO_FREE = 24, 6, 10, 3


def _labs(rng, n=210):
    used, labs = set(), []
    while len(labs) < n:
        last, first = rng.choice(SYLL_A) + rng.choice(SYLL_B), rng.choice(FIRST)
        if (last, first) in used:
            continue
        used.add((last, first))
        start = datetime(2020, 7, 1) + timedelta(days=rng.randint(0, 1900))
        end = min(start + timedelta(days=rng.randint(30, 1500)), datetime(2026, 4, 30))
        subs = [f"{rng.choice(FIRST)} {rng.choice(SYLL_A)}{rng.choice(SYLL_B)}" for _ in range(rng.randint(1, 4))]
        labs.append({"group": f"{last}, {first}", "last": last, "first": first, "start": start, "end": end,
                     "subs": subs, "services": "; ".join(rng.sample(SERVICES, rng.randint(1, 3)))})
    return labs


def _title(rng, used):
    while True:
        t = rng.choice(FRAMES).format(g=rng.choice(GENES), p=rng.choice(PROCESSES), m=rng.choice(MODELS))
        t = t[0].upper() + t[1:]
        if t not in used:
            used.add(t)
            return t


def simulate(seed: int = 2026):
    rng = random.Random(seed)
    labs = _labs(rng)
    used: set[str] = set()
    rows, verdicts, methods, library, papered = [], {}, {}, [], set()

    def paper(status, labs_for=None):
        lab = labs_for or rng.choice(labs)
        last_day = min(lab["end"] + timedelta(days=3 * 365), datetime(2026, 10, 31))
        d = lab["start"] + timedelta(days=rng.randint(60, max(61, (last_day - lab["start"]).days)))
        who = rng.choice([f"{lab['last']} {lab['first'][0]} (PI)",
                          f"{rng.choice(lab['subs']).split()[-1]} {rng.choice(lab['subs'])[0]} (submitter, with PI)"])
        r = {"group": lab["group"], "matched": who, "date": d.strftime("%Y-%m-%d"), "title": _title(rng, used),
             "journal": rng.choice(JOURNALS), "pmid": "", "pmcid": "", "doi": "", "link": "", "status": status,
             "lab_orders": f"{lab['start']:%Y-%m-%d} → {lab['end']:%Y-%m-%d}", "staff": "", "preprint": False}
        rows.append(r)
        papered.add(lab["group"])
        if rng.random() < 0.18:  # the same paper found under a second lab
            other = rng.choice(labs)
            rows.append({**r, "group": other["group"],
                         "lab_orders": f"{other['start']:%Y-%m-%d} → {other['end']:%Y-%m-%d}"})
            papered.add(other["group"])
        return r

    named = [paper(P.NAMED) for _ in range(N_NAMED)]
    for _ in range(N_NAMED_ELSEWHERE):  # generic name matched another university's core; a reviewer caught it
        r = paper(P.NAMED)
        verdicts[P.row_key(r)] = {"verdict": "other_facility", "confidence": "high",
                                  "where": "Another university's proteomics core",
                                  "evidence": "Credits another institution's facility: the “Proteomics Facility” "
                                              "of a co-author's university.", "action": "No action"}
    credited_extra = []
    ask_left = N_ASK
    for v, n in VERDICTS.items():
        for _ in range(n):
            status = (P.OTHER if v == "other_facility" and rng.random() < 0.35 else
                      P.OUTSIDE if v == "no_new_proteomics" and rng.random() < 0.4 else
                      P.CANT_CHECK if rng.random() < 0.08 else P.NOT_NAMED)
            r = paper(status)
            where, ev = rng.choice(EVIDENCE[v])
            action = "No action"
            if v == "likely_core":
                action = "Ask the lab" if ask_left > 0 else "Read the paper"
                ask_left -= 1
            elif v == "unclear":
                action = "Read the paper"
            verdicts[P.row_key(r)] = {"verdict": v, "confidence": rng.choice(["high", "medium"]) if action.startswith(
                "Ask") else rng.choice(["high", "medium", "low"]), "where": where, "evidence": ev, "action": action}
            if v == "credits_core":
                credited_extra.append(r)
    for _ in range(N_LIBRARY):
        r = paper(rng.choice([P.CANT_CHECK, P.OUTSIDE, P.OUTSIDE]))
        library.append({"key": P.row_key(r), "title": r["title"], "lab": r["group"], "date": r["date"],
                        "journal": r["journal"], "pmid": "", "doi": ""})

    credited = named + credited_extra
    rng.shuffle(credited)
    for i, r in enumerate(credited):
        if i >= N_NO_STAFF:
            staff = ", ".join(sorted(rng.sample(STAFF, rng.randint(1, 2))))
            for x in rows:
                if x["title"] == r["title"]:
                    x["staff"] = staff
    order = list(range(len(credited)))
    rng.shuffle(order)
    for j, i in enumerate(order):
        k = P.row_key(credited[i])
        if j < N_METHODS_NOT:
            methods[k] = {"methods": rng.choice([P.MC_NOT, P.MC_NOT, P.MC_VAGUE]),
                          "methods_detail": "Read: " + rng.choice(METHODS_EVIDENCE["not"])}
        elif j < N_METHODS_NOT + N_NO_FREE:
            methods[k] = {"methods": f"{P.MC_CANT}: no free full text", "methods_detail": ""}
        elif j < N_METHODS_NOT + N_NO_FREE + N_EXCERPTS:
            methods[k] = {"methods": P.MC_CORE, "methods_detail": "From excerpts only: " +
                          rng.choice(METHODS_EVIDENCE["core"])}
        elif rng.random() < 0.1:
            methods[k] = {"methods": f"{P.MC_CANT}: read, unclear",
                          "methods_detail": "Read: " + METHODS_EVIDENCE["cant"][0]}
        else:
            methods[k] = {"methods": P.MC_CORE, "methods_detail": "Read: " + rng.choice(METHODS_EVIDENCE["core"])}

    recent = [lab for lab in labs if lab["group"] not in papered and lab["end"] >= datetime(2023, 4, 30)]
    fu = pd.DataFrame([{"group": lab["group"], "submitters": ", ".join(lab["subs"]), "first_order": lab["start"],
                        "last_order": lab["end"], "services": lab["services"], "papers_before": 0}
                       for lab in sorted(recent, key=lambda x: x["end"], reverse=True)])
    people = len({lab["group"] for lab in labs} | {s for lab in labs for s in lab["subs"]})
    return rows, fu, verdicts, methods, library, people


def write(out=OUT) -> Path:
    rows, fu, verdicts, methods, library, people = simulate()
    return paper_page.write_page(
        out, rows, fu, CONFIG, "Example Proteomics Core", verdicts=verdicts, methods=methods, library=library,
        n_people=people, orders_span=("2020-07-01", "2026-04-30"), built=BUILT,
        banner="Example with simulated data: every lab, person, paper and journal on this page is made up. "
               "Run the publications check on your own core to get this page for your labs.")


if __name__ == "__main__":
    print(write(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT))
