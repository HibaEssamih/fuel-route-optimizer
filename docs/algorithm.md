# Fixed-route fuel planning

Minimize the sum of price times gallons bought. Fuel after a purchase must be between zero and 50 gallons and sufficient for the next leg. Each mile consumes 0.1 gallons. The initial fuel is sunk inventory. No minimum purchase, stop penalty, time cost, detour, or volume discounts.

Sort stations by route progress and price, retaining the cheapest at each identical position. Append a zero-price destination. Scan backwards with a monotone stack, popping stations whose prices are greater than or equal to the current price. The remaining top is the first strictly cheaper point ahead.

On arrival subtract miles since the previous candidate divided by MPG. A negative balance indicates an infeasible gap. The target departure fuel is the smaller of capacity and gallons to the next cheaper point. Purchase only the positive difference between target and current inventory.

Why it works: before the first cheaper point, any required purchase at a higher price can be moved to the current station up to tank capacity without increasing cost. Buying extra here to carry through a reachable cheaper station can instead be delayed until that station. Prepaid inventory is never discarded. These exchanges preserve feasibility. Repeating the decision establishes minimum unrounded expenditure on this ordered path. Equal prices favor earlier purchases. This does not establish a globally minimal stop count. Each purchase is rounded half-up to cents and the total adds the displayed amounts. Cent rounding can affect ties.

For 700 miles with a single stop at mile 400, arrive with 10 gallons, buy 20 at $3 and finish empty. The journey burns 70 gallons and the driver spends $60 after departure.

Sorting costs O(n log n). Stack construction and the forward pass each cost O(n) time and space. Tests compare 500 seeded discrete scenarios to independent dynamic programming over all possible tank levels. For explicit station detours or stop penalties, consider a shortest-path model with fuel state.
