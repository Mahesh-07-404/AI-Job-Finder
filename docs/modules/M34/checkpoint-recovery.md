# M34 Supervisor orchestration · checkpoint recovery

Every step commits its result before the next task becomes claimable. A replacement worker can continue from committed results.
