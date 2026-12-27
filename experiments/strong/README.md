# A strong general model as formalizer

Question: how do our 7-8B formalizers compare with a much larger general model, and do Lean errors help
that model more than drawing another sample (they did not help the trained 8B formalizers)?

| | |
|---|---|
| Model | gpt-oss-120b through the e-INFRA CZ API (`https://llm.ai.e-infra.cz/v1`, at most 4 parallel requests) |
| Prompt | the general-model prompt of E2 (the one Qwen3-8B gets): informal statement, Lean header and helper definitions |
| Sampling | temperature 1.0, top_p 1.0 (OpenAI's recommendation), reasoning effort medium, at most 32,768 tokens |
| Arms | one sample (budget 1), repair from Lean errors and resampling, up to 4 generations each. Protocol of E3 (`experiments/e3/README.md`); both arms start from the same first samples |
| Score | strict BEq+ with the universe retry (`beq_plus_univ`, the headline), plain strict BEq+ next to it (`beq_plus`) |
| Benchmarks | ProofNet-Verified (367) and FATE (309 generated, the 220 of `fate_clean()` reported) |
| Outages | a request that keeps failing stops the run; it is never counted as a wrong answer |

The API serves whatever version is deployed on the day, so results record the date and served name and cannot
be reproduced bit for bit.

    export OPENAI_API_KEY=...          # not needed where the key is injected into the requests (cloud session)
    STRATEGY=resample SEED=0 experiments/strong/run_loop.sh
    STRATEGY=repair   SEED=0 experiments/strong/run_loop.sh
    python -m experiments.e3.analyze results/strong/scored/*.jsonl --out results/strong/summary

## Learned playbook, second attempt

The strong model writes the rules and also uses them (in E4 an 8B model wrote them, some wrong or contradictory).
Same folds as E4; the baseline is the same model without a playbook, on the same first samples.

    python -m experiments.e4.train --fold 0 --out-dir results/strong/playbook/f0 --model gpt-oss-120b \
        --refl-model gpt-oss-120b --gen-base-url $URL --refl-base-url $URL --gen-served-name gpt-oss-120b \
        --refl-served-name gpt-oss-120b --concurrency 4 --stream --api-retries 8 --refl-max-tokens 32768 \
        --gen-cache results/strong/playbook/f0/gen.cache.jsonl --lean-project ~/lean428 --workers 3
    python -m experiments.e4.generate --backend openai --model gpt-oss-120b --served-model-name gpt-oss-120b \
        --base-url $URL --concurrency 4 --stream --api-retries 8 --seed 0 --fold 0 --tag playbook \
        --playbook results/strong/playbook/f0/best_playbook.json --gen-cache results/strong/playbook/gen_f0_s0.cache.jsonl \
        --out results/strong/generated/gpt-oss-120b+playbook_f0_s0.jsonl

Tests without a key or Lean: `python -m pytest experiments/strong`.
