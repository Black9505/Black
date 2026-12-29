import tempfile
import importlib.util
from pathlib import Path

source = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v3.py")
spec = importlib.util.spec_from_file_location("recovery_v3", source)
v3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v3)

def main():
    print("V5 RENAME STRESS TEST")
    print("ITERATIONS: 50")
    print("METHOD: ORIGINAL_V3_RENAME_FUNCTION")

    passed = 0
    failed = []

    with tempfile.TemporaryDirectory(prefix="BLACK_RENAME_STRESS_") as temp:
        root = Path(temp)

        for i in range(50):
            case = root / ("case_%03d" % i)
            case.mkdir()

            src = case / "source.bin"
            dst = case / "target.bin"

            payload = ("PAYLOAD_%03d" % i).encode("ascii")
            src.write_bytes(payload)
            expected_hash = v3.sha(payload)

            try:
                v3.rename_by_handle_no_replace(
                    src, dst, expected_hash
                )

                entries = sorted(p.name for p in case.iterdir())
                valid = (
                    dst.exists()
                    and not src.exists()
                    and dst.read_bytes() == payload
                    and entries == ["target.bin"]
                )

                if valid:
                    passed += 1
                else:
                    failed.append({
                        "iteration": i,
                        "entries": [repr(x) for x in entries],
                        "target_exists": dst.exists(),
                        "source_exists": src.exists(),
                        "target_bytes": (
                            repr(dst.read_bytes())
                            if dst.exists() else None
                        )
                    })

            except Exception as exc:
                failed.append({
                    "iteration": i,
                    "exception": repr(exc),
                    "entries": [
                        repr(p.name) for p in case.iterdir()
                    ]
                })

    print("PASSED:", passed)
    print("FAILED:", len(failed))

    for item in failed:
        print("FAIL_DETAIL:", item)

    print("PRODUCTION_SOURCE_MODIFIED: NO")
    print("REAL_PROJECT_MODIFIED: NO")
    print("TEMP_ONLY: YES")

    if failed:
        print("RENAME_STRESS_RESULT: FAIL")
        raise SystemExit(1)

    print("RENAME_STRESS_RESULT: PASS")

if __name__ == "__main__":
    main()
