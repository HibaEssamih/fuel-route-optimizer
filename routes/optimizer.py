"""Fuel quantities are gallons. Progress is measured in miles."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP
from decimal import Decimal as D


@dataclass(frozen=True)
class Pump:
    mile: D
    price: D
    id: str


class Infeasible(ValueError):
    pass


def money(n):
    return str(n.quantize(D(".01"), rounding=ROUND_HALF_UP))


def optimize(distance, pumps, initial, mpg=D(10), capacity=D(50)):
    if distance <= 0 or mpg <= 0 or not 0 <= initial <= capacity:
        raise ValueError("Invalid trip")
    # At a shared mile only the cheapest pump matters.
    ordered = sorted(pumps, key=lambda p: (p.mile, p.price, p.id))
    path = []
    for p in ordered:
        if p.price <= 0:
            raise ValueError("Invalid price")
        if 0 <= p.mile < distance and (not path or path[-1].mile != p.mile):
            path.append(p)
    path.append(Pump(distance, D(0), "finish"))
    stack = []
    cheaper = {}
    for i in reversed(range(len(path))):
        while stack and path[stack[-1]].price >= path[i].price:
            stack.pop()
        if stack:
            cheaper[i] = path[stack[-1]].mile
        stack.append(i)
    fuel = initial
    previous = last = bought = total = D(0)
    stops = []
    for i, p in enumerate(path):
        fuel -= (p.mile - previous) / mpg
        if fuel < -D("1e-16"):
            raise Infeasible(f"Insufficient fuel between mile {previous} and {p.mile}.")
        fuel = max(D(0), fuel)
        previous = p.mile
        if p.mile == distance:
            break
        target = min(capacity, (cheaper[i] - p.mile) / mpg)
        amount = target - fuel
        if amount <= 0:
            continue
        cost = money(amount * p.price)
        total += D(cost)
        bought += amount
        reason = (
            "Fill to capacity before higher prices."
            if target == capacity
            else (
                "Enough to finish."
                if cheaper[i] == distance
                else f"Reach a lower price at mile {cheaper[i]:.1f}."
            )
        )
        stops.append(
            {
                "stop_number": len(stops) + 1,
                "station_id": p.id,
                "distance_from_start_miles": float(p.mile),
                "distance_from_previous_stop_miles": float(p.mile - last),
                "price_per_gallon": str(p.price),
                "fuel_on_arrival_gallons": float(fuel),
                "gallons_to_purchase": float(amount),
                "fuel_after_purchase_gallons": float(target),
                "purchase_cost": cost,
                "remaining_range_miles": float(target * mpg),
                "reason": reason,
            }
        )
        fuel = target
        last = p.mile
    return stops, {
        "total_distance_miles": float(distance),
        "total_fuel_consumed_gallons": float(distance / mpg),
        "total_fuel_purchased_gallons": float(bought),
        "remaining_fuel_gallons": float(fuel),
        "total_refueling_stops": len(stops),
        "total_fuel_cost": money(total),
        "currency": "USD",
    }
