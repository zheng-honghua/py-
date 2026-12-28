"""Negative controls for the published batch, run only on a temporary copy."""
from argparse import ArgumentParser
import json
from pathlib import Path
from shutil import copytree, ignore_patterns
from tempfile import TemporaryDirectory

from audit_evidence import audit, write_json


def test(batch, regional):
    with TemporaryDirectory(prefix="hiring-evidence-test-") as tmp:
        copy = Path(tmp).resolve() / batch.name
        copytree(batch, copy, ignore=ignore_patterns("随件证据审计"))
        post = "44160563"
        evidence = json.loads((copy / "ocr_regions.json").read_text())
        pay = next(r for r in evidence if r["post_id"] == post and r["kind"] == "salary")
        with (copy / pay["screenshot"]).open("ab") as file:
            file.write(b"changed for negative control")
        pay["box"][3] += 7
        write_json(copy / "ocr_regions.json", evidence)

        clean = copy / "clean_data.csv"
        original = clean.read_bytes()
        first = next(line for line in original.splitlines() if line.startswith(post.encode() + b","))
        corrupt = first.replace(b",187500.0,", b",187501.0,")
        if corrupt == first:
            raise ValueError("Salary test fixture no longer matches archived row")
        clean.write_bytes(original.replace(first, corrupt, 1))

        checks, _, _ = audit(copy, regional)
        row = next(r for r in checks if r["record_id"] == "HN:" + post)
        expected = {
            "截图被改动": "截图哈希不一致",
            "OCR 原始裁剪坐标被改动": "OCR 坐标与原始结果不一致",
            "清洗 CSV 的薪资中点被改动": "清洗 CSV 薪资字段不一致",
        }
        actual = {case: {"status": "PASS" if issue in row["evidence_audit_errors"] else "FAIL", "detected": issue}
                  for case, issue in expected.items()}
        return actual


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    parser.add_argument("--regional", help="默认自动定位批次内唯一的地区存档")
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    if not args.regional:
        (region_dir,) = args.batch.glob("*-regional-capture")
        args.regional = region_dir.name
    result = test(args.batch.resolve(), args.regional)
    write_json(args.report, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(any(item["status"] != "PASS" for item in result.values()))
