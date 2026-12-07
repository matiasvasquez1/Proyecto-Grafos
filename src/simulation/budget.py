"""Money management: available versus reserved funds.

The balance can never become negative. A reservation keeps money aside for
an operation that has been authorized but has not finished yet (a flight).
Buying soldiers and flights cost money; ground trips are free.
"""


class Budget:
    """The team's money, split into available and reserved."""

    def __init__(self, initial):
        self.balance = initial     # Money that belongs to the team (from the JSON).
        self.reserved = 0          # Part of the balance promised to running operations.
        self.spent = 0             # Total money paid so far (for the UI).
        self.earned = 0            # Total rewards received so far (for the UI).

    def available(self):
        """Money that can still be used: balance minus reservations."""
        return self.balance - self.reserved

    def can_pay(self, amount):
        """True if paying `amount` would not use reserved money."""
        return amount <= self.available()

    def spend(self, amount):
        """Pay right away (e.g. buying a soldier). Fails without changing anything."""
        if not self.can_pay(amount):
            raise ValueError("Presupuesto insuficiente")
        self.balance -= amount
        self.spent += amount

    def reserve(self, amount):
        """Set money aside for an authorized operation (e.g. a flight)."""
        if not self.can_pay(amount):
            raise ValueError("Presupuesto insuficiente")
        self.reserved += amount   # Balance stays the same; only `available` drops.

    def commit_reservation(self, amount):
        """The reserved operation finished: the money is now really spent."""
        # Always safe: the amount was already checked when it was reserved.
        self.reserved -= amount
        self.balance -= amount
        self.spent += amount

    def earn(self, amount):
        """Add a reward (e.g. an enemy machine was destroyed)."""
        self.balance += amount
        self.earned += amount
