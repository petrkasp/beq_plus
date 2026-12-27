import Mathlib
open Lean
run_cmd do
  let env ← getEnv
  let h ← IO.FS.Handle.mk "constants.txt" .write
  for (n, _) in env.constants.map₁.toList do
    if !n.isInternal then h.putStrLn n.toString
