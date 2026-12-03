"""Login jitter (PR #24). One job: a random 15-45 s pause between mailbox logins in one cloud run.

Without it every mailbox logs in within the same second from one rotating cloud IP, which Google reads as a
suspicious sign-in. A per-run budget keeps the whole run inside the workflow timeout.
"""
import random
import time

MIN_S, MAX_S, BUDGET_S = 15, 45, 420


class Jitter:
    def __init__(self, sleep=time.sleep, rng=None, budget=BUDGET_S):
        self.sleep, self.rng, self.left, self.first = sleep, rng or random.Random(), budget, True

    def wait(self):
        """Pause before every login except the first of the run."""
        if self.first:
            self.first = False
            return 0
        pause = min(self.rng.uniform(MIN_S, MAX_S), self.left)
        if pause > 0:
            self.sleep(pause)
            self.left -= pause
        return pause
