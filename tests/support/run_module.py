"""Child-process entry point for one canonical unittest module."""

import json
import sys
import traceback
import unittest
from pathlib import Path

from tests.support.isolation import runtime_state


class IsolatedResult(unittest.TextTestResult):
    def startTest(self, test):
        super().startTest(test)
        context = runtime_state()
        context.__enter__()
        test.addCleanup(context.__exit__, None, None, None)


def main():
    module, destination = sys.argv[1:]
    summary = {"module": module, "passed": False, "tests": 0}
    try:
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromName(module)
        if not suite.countTestCases():
            raise RuntimeError(f"No tests collected from {module}")
        result = unittest.TextTestRunner(verbosity=1, resultclass=IsolatedResult).run(suite)
        summary.update(passed=result.wasSuccessful(), tests=result.testsRun,
                       failures=len(result.failures), errors=len(result.errors), skipped=len(result.skipped))
    except Exception:
        traceback.print_exc()
        summary["reason"] = "collection_error"
    Path(destination).write_text(json.dumps(summary), encoding="utf-8")
    return int(not summary["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
