"""Runs unit tests and outputs a JUnit XML report for Jenkins CI."""

from pathlib import Path
import sys
import time
import unittest
from xml.etree.ElementTree import Element, SubElement, ElementTree

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


def run_with_junit(output_path: str) -> int:
    loader = unittest.TestLoader()
    suite = loader.discover("tests")
    runner = unittest.TextTestRunner(verbosity=2)

    start = time.perf_counter()
    result = runner.run(suite)
    elapsed = time.perf_counter() - start

    testsuite = Element(
        "testsuite",
        name="ShopPulseTests",
        tests=str(result.testsRun),
        failures=str(len(result.failures)),
        errors=str(len(result.errors)),
        skipped=str(len(result.skipped)),
        time=f"{elapsed:.3f}",
    )

    failed_map = {id(test): ("failure", trace) for test, trace in result.failures}
    failed_map.update({id(test): ("error", trace) for test, trace in result.errors})

    def collect_cases(item: unittest.TestSuite | unittest.TestCase) -> None:
        if isinstance(item, unittest.TestSuite):
            for child in item:
                collect_cases(child)
            return
        case_el = SubElement(
            testsuite,
            "testcase",
            classname=item.__class__.__name__,
            name=getattr(item, "_testMethodName", None) or str(item),
        )
        if id(item) in failed_map:
            kind, trace = failed_map[id(item)]
            err_el = SubElement(case_el, kind, message=f"Test {kind}")
            err_el.text = trace

    collect_cases(suite)
    ElementTree(testsuite).write(output_path, encoding="utf-8", xml_declaration=True)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    report_file = sys.argv[1] if len(sys.argv) > 1 else "test-results.xml"
    raise SystemExit(run_with_junit(report_file))
