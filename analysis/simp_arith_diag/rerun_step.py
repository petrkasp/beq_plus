"""On the given Lean project, re-run per direction only the BEq+ step that succeeded on 4.8; keep Lean messages."""
import json, sys, re, glob
sys.path.insert(0, "/home/user/beq_plus")
from datasets import load_dataset
from lean_interact import AutoLeanServer, Command
from lean_interact.interface import LeanError, Pos
from lean_interact.utils import clean_last_theorem_string, indent_code, split_conclusion
from lean_env import make_repl_config

proj, shard, nshard, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
recs = sorted((json.loads(l) for f in glob.glob("/home/user/diag/w48_*.jsonl") for l in open(f)), key=lambda r: r["row"])[shard::nshard]
ds = load_dataset("PAug/ProofNetVerif", split="valid+test")
B, R = "base_theorem", "reformulated_theorem"
def prove_all(ts):
    ind = " ; ".join(f"(all_goals try {t})" for t in ts)
    comb = "all_goals (" + " ; ".join(f"(try {t})" for t in ts) + ")"
    return "all_goals intros\nfirst | (" + ind + ") | (" + comb + ")"
PA = prove_all(["tauto", "simp_all_arith!", "noncomm_ring", "exact?"])
PH = prove_all(["tauto", "simp_all_arith!", "exact? using this"])
server = AutoLeanServer(config=make_repl_config(lean_project=proj))
with open(out, "w") as f:
    for rec in recs:
        ex = ds[rec["row"]]
        steps = re.findall(r"Proof (exact|apply|have|convert)", rec["log"])
        res = {"row": rec["row"], "id": ex["id"], "steps": steps, "dirs": []}
        for (a, b), step in zip([(ex["lean4_formalization"], ex["lean4_prediction"]), (ex["lean4_prediction"], ex["lean4_formalization"])], steps):
            c1 = ex["lean4_src_header"] + "\n\n" + clean_last_theorem_string(a, B, add_sorry=True) + "\n\n"
            start = c1.count("\n") + 1
            c = c1 + clean_last_theorem_string(b, R, add_sorry=False) + " := by"
            if step == "exact": proofs = ["exact?"]
            elif step == "apply": proofs = [f"apply {B}\n" + PA]
            elif step == "convert": proofs = [f"convert (config := .unfoldSameFun) {B} using {s}\n" + PA for s in range(5)]
            else:
                ic = split_conclusion(c1); concl = c1[ic:c1.rfind(":=")].strip()
                proofs = [f"have {concl} := by\n" + indent_code(f"apply_rules [{B}]\n" + PA, 2) + "\n" + PH]
            d = {"step": step, "ok": False, "msgs": []}
            for p in proofs:
                try:
                    o = server.run(Command(cmd=c + indent_code("\nintros\nsymm_saturate\n" + p, 2)), timeout=120)
                except TimeoutError:
                    d["msgs"] = ["TIMEOUT"]; continue
                if isinstance(o, LeanError):
                    d["msgs"] = [o.message[:400]]; continue
                ok = o.lean_code_is_valid(start_pos=Pos(line=start, column=0), allow_sorry=False)
                if step == "exact": ok = ok and any(m.data.startswith("Try this:") and B in m.data for m in o.messages)
                d["msgs"] = [f"{m.severity}@{m.start_pos.line - start}: {m.data[:400]}" for m in o.messages if m.start_pos.line >= start][:8]
                if ok: d["ok"] = True; break
            res["dirs"].append(d)
        f.write(json.dumps(res, ensure_ascii=False) + "\n"); f.flush()
