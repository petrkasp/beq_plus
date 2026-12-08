import sys
sys.path.insert(0, "/home/user/beq_plus")
from lean_interact import AutoLeanServer, Command
from lean_env import make_repl_config
s = AutoLeanServer(config=make_repl_config(lean_project=sys.argv[1]))
h = s.run(Command(cmd="import Mathlib"), timeout=600)
env = h.env
tests = {
 "simp_all_arith!": "example (x y : ℤ) (this : ¬∃ x y : ℤ, 7 * x ^ 3 + 2 = y ^ 3) : 7 * x ^ 3 + 2 ≠ y ^ 3 := by\n  simp_all_arith!",
 "simp_all": "example (x y : ℤ) (this : ¬∃ x y : ℤ, 7 * x ^ 3 + 2 = y ^ 3) : 7 * x ^ 3 + 2 ≠ y ^ 3 := by\n  simp_all",
 "tauto": "example (x y : ℤ) (this : ¬∃ x y : ℤ, 7 * x ^ 3 + 2 = y ^ 3) : 7 * x ^ 3 + 2 ≠ y ^ 3 := by\n  tauto",
 "exact?": "example (x y : ℤ) (this : ¬∃ x y : ℤ, 7 * x ^ 3 + 2 = y ^ 3) : 7 * x ^ 3 + 2 ≠ y ^ 3 := by\n  exact?",
 "exact? irr": "example (x : ℝ) (y : ℚ) (a : Irrational x) : Irrational (x + y) := by\n  exact?",
 "exact? using this": "example (x y : ℤ) (this : ¬∃ x y : ℤ, 7 * x ^ 3 + 2 = y ^ 3) : 7 * x ^ 3 + 2 ≠ y ^ 3 := by\n  exact? using this",
 "try simp_all_arith!": "example (x y : ℤ) (this : ¬∃ x y : ℤ, 7 * x ^ 3 + 2 = y ^ 3) : 7 * x ^ 3 + 2 ≠ y ^ 3 := by\n  all_goals (try simp_all_arith!)\n  done",
}
from lean_interact import Command as C
for k, v in tests.items():
    r = s.run(C(cmd=v, env=env), timeout=120)
    print("==", k); [print("  ", m.severity, m.data[:250].replace("\n", " | ")) for m in r.messages]
