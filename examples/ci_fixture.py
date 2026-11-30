"""A CI-owned sandbox fixture that produces a real test failure and JUnit evidence."""
import argparse
from io import StringIO
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET


class CheckoutTest(unittest.TestCase):
    def test_checkout_amount(self):
        self.assertEqual(sum([20, 25]), 50)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("attempt", choices=["baseline", "retry"])
    args = parser.parse_args()
    root = Path("run-data/ci")
    root.mkdir(parents=True, exist_ok=True)

    output = StringIO()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(CheckoutTest)
    result = unittest.TextTestRunner(stream=output, verbosity=2).run(suite)
    xml = ET.Element("testsuite", tests=str(result.testsRun), failures=str(len(result.failures)))
    for test, traceback in result.failures:
        name = test.id().split(".")
        case = ET.SubElement(xml, "testcase", classname=name[-2], name=name[-1])
        ET.SubElement(case, "failure", type="AssertionError").text = traceback
    ET.ElementTree(xml).write(root / f"{args.attempt}.xml", encoding="utf-8")
    if args.attempt == "baseline":
        (root / "build.log").write_text(output.getvalue(), encoding="utf-8")
        (root / "checkout.py").write_text("def total(items)\n    return sum(items)\n", encoding="utf-8")
    return int(not result.wasSuccessful())


if __name__ == "__main__":
    raise SystemExit(main())
