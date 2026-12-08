"""Runs BEq+ verbosely on given rows; records which step proved each direction."""
import json, sys, re
sys.path.insert(0, "/home/user/beq_plus")
from datasets import load_dataset
from lean_interact import AutoLeanServer
import beq_plus as bp
from lean_env import make_repl_config

proj, rows_file, shard, nshard, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
rows = json.load(open(rows_file))[shard::nshard]
ds = load_dataset("PAug/ProofNetVerif", split="valid+test")
server = AutoLeanServer(config=make_repl_config(lean_project=proj))
print("tactic:", bp.configure_tactics(server), flush=True)
with open(out, "w") as f:
    for row in rows:
        ex = ds[row]
        bp.console.begin_capture()
        ok = bp.beq_plus(ex["lean4_formalization"], ex["lean4_prediction"], ex["lean4_src_header"], server, 120, verbose=True)
        log = bp.console.end_capture()
        f.write(json.dumps({"row": row, "id": ex["id"], "beq_plus": ok, "log": log}, ensure_ascii=False) + "\n"); f.flush()
