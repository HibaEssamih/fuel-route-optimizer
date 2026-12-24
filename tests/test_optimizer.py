import random
from decimal import Decimal as D

import pytest

from routes.optimizer import Infeasible, Pump, optimize


def plan(n, f, rows):
    return optimize(D(n), [Pump(D(m), D(str(p)), str(m)) for m, p in rows], D(f))


@pytest.mark.parametrize(
    "n,f,rows,amounts,cost",
    [
        (300, 50, [], [], "0.00"),
        (500, 50, [], [], "0.00"),
        (700, 50, [(400, 3)], [20], "60.00"),
        (
            1200,
            0,
            [
                (0, 3.8),
                (200, 3.9),
                (350, 3.1),
                (480, 4.2),
                (700, 3),
                (900, 3.7),
                (1050, 3.5),
            ],
            [35, 35, 50],
            "391.50",
        ),
        (800, 50, [(250, 2.5), (480, 4), (700, 3)], [25, 5], "77.50"),
        (600, 50, [(400, 3), (400, 2), (500, 2)], [10], "20.00"),
    ],
)
def test_plans(n, f, rows, amounts, cost):
    stops, s = plan(n, f, rows)
    assert [p["gallons_to_purchase"] for p in stops] == amounts
    assert s["total_fuel_cost"] == cost
    assert s["remaining_fuel_gallons"] == f + sum(amounts) - n / 10


def test_gap():
    with pytest.raises(Infeasible):
        plan(1200, 50, [(450, 2), (1050, 2)])
    with pytest.raises(ValueError):
        plan(20, 51, [])
    with pytest.raises(ValueError):
        plan(20, 0, [(0, 0)])


def test_independent_oracle():
    # Each edge consumes a whole number of 10-gallon units. Enumerate all purchases.
    rng = random.Random(42)
    for _ in range(500):
        n = rng.randint(2, 20)
        fuel = rng.randint(0, 5)
        prices = {i: rng.randint(1, 6) for i in range(n) if rng.random() < 0.55}
        states = {fuel: 0}
        for i in range(n):
            new = {}
            for level, cost in states.items():
                for buy in range(6 - level if i in prices else 1):
                    end = level + buy - 1
                    if end >= 0:
                        new[end] = min(
                            new.get(end, 1e9), cost + buy * 10 * prices.get(i, 0)
                        )
            states = new
        args = (n * 100, fuel * 10, [(m * 100, p) for m, p in prices.items()])
        if not states:
            with pytest.raises(Infeasible):
                plan(*args)
        else:
            stops, s = plan(*args)
            assert D(s["total_fuel_cost"]) == min(states.values())
            assert all(
                0
                <= p["fuel_on_arrival_gallons"]
                < p["fuel_after_purchase_gallons"]
                <= 50
                for p in stops
            )
