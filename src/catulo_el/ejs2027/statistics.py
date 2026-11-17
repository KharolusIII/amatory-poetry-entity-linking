"""Paired and clustered inference on aligned mention outcomes."""
from collections import defaultdict
from math import comb, fsum
import random


def group_split(rows, *, seed, development=0.6, selection=0.2):
    if min(development, selection) <= 0 or development + selection >= 1:
        raise ValueError("Development, selection and held-out fractions must be positive")
    poems = sorted({r.mention.poem_id for r in rows})
    if len(poems) < 3:
        raise ValueError("At least three poems are required")
    random.Random(seed).shuffle(poems)
    a = max(1, min(len(poems) - 2, round(development * len(poems))))
    b = max(a + 1, min(len(poems) - 1, a + round(selection * len(poems))))
    return {poem: role for role, group in (("development", poems[:a]), ("selection", poems[a:b]),
                                            ("held_out_evaluation", poems[b:])) for poem in group}


def exact_mcnemar(gained, lost):
    n = gained + lost
    return min(1.0, 2 * sum(comb(n, i) for i in range(min(gained, lost) + 1)) / 2**n)


def holm(pvalues):
    adjusted, previous = {}, 0.0
    for index, (name, value) in enumerate(sorted(pvalues.items(), key=lambda item: item[1])):
        if not 0.0 <= value <= 1.0:
            raise ValueError("Invalid p-value")
        previous = max(previous, min(1.0, value * (len(pvalues) - index)))
        adjusted[name] = previous
    return adjusted


def _clusters(trials):
    groups = defaultdict(lambda: [0, 0, 0])
    for poem, before, after in trials:
        counts = groups[poem]
        counts[0] += bool(before)
        counts[1] += bool(after)
        counts[2] += 1
    return [counts for _, counts in sorted(groups.items())]


def _quantile(values, quantile):
    values = sorted(values)
    position = (len(values) - 1) * quantile
    left = int(position)
    right = min(left + 1, len(values) - 1)
    return values[left] + (position - left) * (values[right] - values[left])


def paired_poems(trials, *, seed, replicates=10_000):
    trials = list(trials)
    if not trials or replicates < 1:
        raise ValueError("Paired observations and positive resample count are required")
    gained = sum(not a and b for _, a, b in trials)
    lost = sum(a and not b for _, a, b in trials)
    groups = _clusters(trials)
    rng = random.Random(seed)
    before, after, micro, macro = [], [], [], []
    total = len(trials)
    n = len(groups)
    cluster_deltas = [b - a for a, b, _ in groups]
    macro_deltas = [(b - a) / size for a, b, size in groups]
    observed_micro = abs(sum(cluster_deltas))
    observed_macro = abs(fsum(macro_deltas))
    extreme_micro = extreme_macro = 0
    for _ in range(replicates):
        sample = rng.choices(groups, k=n)
        a, b, size = map(sum, zip(*sample))
        before.append(a / size)
        after.append(b / size)
        micro.append((b - a) / size)
        macro.append(fsum((y - x) / m for x, y, m in sample) / n)
        signs = [1 if rng.getrandbits(1) else -1 for _ in groups]
        extreme_micro += abs(sum(x * sign for x, sign in zip(cluster_deltas, signs))) >= observed_micro
        extreme_macro += abs(fsum(x * sign for x, sign in zip(macro_deltas, signs))) >= observed_macro - 1e-12
    intervals = {label: [_quantile(values, .025), _quantile(values, .975)]
                 for label, values in (("before_micro", before), ("after_micro", after),
                                       ("delta_micro", micro), ("delta_macro_poem", macro))}
    return {"paired_mentions": total, "poems": n, "gained": gained, "lost": lost,
            "delta_micro": (gained - lost) / total, "delta_macro_poem": fsum(macro_deltas) / n,
            "cluster_bootstrap_ci95": intervals, "replicates": replicates, "seed": seed,
            "mcnemar_exact_descriptive_p": exact_mcnemar(gained, lost),
            "cluster_permutation_micro_p": (extreme_micro + 1) / (replicates + 1),
            "cluster_permutation_macro_p": (extreme_macro + 1) / (replicates + 1)}
