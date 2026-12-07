import io

import numpy as np

import ga

CSV = '﻿"Subject","Start Date","Start Time","End Date","End Time","Description","Location"\n' \
      '"Python","2026/09/15","13:10:00","2026/09/15","14:00:00","",""\n' \
      '"Python","2026/09/22","14:10:00","2026/09/22","15:00:00","",""\n'


def test_import():
    busy = ga.busy_from_csv(io.StringIO(CSV))
    assert busy.shape == (5, 24) and busy.sum() == 2 and busy[1, 13] and busy[1, 14]  # 9/15 是星期二


def test_fitness_counts_each_rule():
    busy = np.zeros((3, 4), bool); busy[0, 0] = True
    vet = np.array([False, True, False])
    pop = np.array([[[0, 0], [0, 2], [1, 2], [1, 2]]])  # H=2：每天兩個時段，共兩天
    parts, _ = ga.fitness(pop, busy, vet, H=2)
    assert parts[:, 0].tolist() == [1, 3, 2, 1]  # 上課、連班、缺老手、重複


def test_evolve_solves_and_keeps_locks():
    busy = np.random.default_rng(0).random((10, 30)) < 0.2  # 10 人、5 天 × 6 節，約兩成時間有課
    busy[5, 0] = False  # 預選的人在那節要沒課
    vet = np.arange(10) % 2 == 0
    best, hist = ga.evolve(busy, vet, K=2, H=6, locks=[(0, 0, 5)], gens=300, seed=1)
    assert hist[-1].sum() == 0 and best[0, 0] == 5
