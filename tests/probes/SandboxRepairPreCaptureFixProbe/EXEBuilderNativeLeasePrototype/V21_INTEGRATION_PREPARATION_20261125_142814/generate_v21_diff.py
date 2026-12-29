import ast
import difflib
import hashlib
import json
import sys
from pathlib import Path

production = Path(sys.argv[1])
candidate = Path(sys.argv[2])
lease = Path(sys.argv[3])
backup = Path(sys.argv[4])
output_dir = Path(sys.argv[5])

expected_changed = {
    "_assign_and_resume_windows_process",
    "_close_windows_job",
    "_create_windows_job",
    "_run_build_process",
    "_terminate_process_tree",
}

def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def parse_file(path):
    source = path.read_text(encoding="utf-8-sig")
    tree = ast.parse(source, filename=str(path))
    compile(tree, str(path), "exec")
    return source, tree

def class_methods(source, tree, class_name="EXEBuilder"):
    lines = source.splitlines(keepends=True)
    cls = next(
        (node for node in tree.body
         if isinstance(node, ast.ClassDef) and node.name == class_name),
        None
    )
    if cls is None:
        raise RuntimeError(f"Class {class_name} not found")

    result = {}
    for node in cls.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            start = node.lineno - 1
            end = node.end_lineno
            result[node.name] = {
                "source": "".join(lines[start:end]),
                "node": node,
            }
    return result

prod_source, prod_tree = parse_file(production)
cand_source, cand_tree = parse_file(candidate)
lease_source, lease_tree = parse_file(lease)

prod_methods = class_methods(prod_source, prod_tree)
cand_methods = class_methods(cand_source, cand_tree)

if set(prod_methods) != set(cand_methods):
    raise RuntimeError(
        "Method inventory differs. "
        f"Production-only: {sorted(set(prod_methods)-set(cand_methods))}; "
        f"Candidate-only: {sorted(set(cand_methods)-set(prod_methods))}"
    )

changed = {
    name for name in prod_methods
    if prod_methods[name]["source"] != cand_methods[name]["source"]
}

if changed != expected_changed:
    raise RuntimeError(
        f"Unexpected changed method set. Expected {sorted(expected_changed)}, "
        f"got {sorted(changed)}"
    )

for name in ("__init__", "build_project"):
    prod_sig = ast.dump(
        prod_methods[name]["node"].args,
        include_attributes=False
    )
    cand_sig = ast.dump(
        cand_methods[name]["node"].args,
        include_attributes=False
    )
    if prod_sig != cand_sig:
        raise RuntimeError(f"Public signature changed: {name}")

diff_lines = []
for name in sorted(expected_changed):
    diff_lines.extend(difflib.unified_diff(
        prod_methods[name]["source"].splitlines(keepends=True),
        cand_methods[name]["source"].splitlines(keepends=True),
        fromfile=f"PRODUCTION/{name}",
        tofile=f"V21_CANDIDATE/{name}",
        n=5,
    ))
    diff_lines.append("\n")

diff_path = output_dir / "V21_FIVE_METHODS_UNIFIED_DIFF.txt"
diff_path.write_text("".join(diff_lines), encoding="utf-8")

report = {
    "production": str(production),
    "candidate": str(candidate),
    "lease": str(lease),
    "backup": str(backup),
    "production_sha256": sha256(production),
    "candidate_sha256": sha256(candidate),
    "lease_sha256": sha256(lease),
    "backup_sha256": sha256(backup),
    "changed_methods": sorted(changed),
    "expected_changed_methods": sorted(expected_changed),
    "method_inventory_identical": True,
    "init_signature_identical": True,
    "build_project_signature_identical": True,
    "production_ast_compile": "PASS",
    "candidate_ast_compile": "PASS",
    "lease_ast_compile": "PASS",
    "diff_file": str(diff_path),
}

report_path = output_dir / "V21_INTEGRATION_AUDIT.json"
report_path.write_text(
    json.dumps(report, indent=2, ensure_ascii=False),
    encoding="utf-8"
)

print("AST_COMPILE_PRODUCTION: PASS")
print("AST_COMPILE_CANDIDATE: PASS")
print("AST_COMPILE_LEASE: PASS")
print("METHOD_INVENTORY_IDENTICAL: PASS")
print("PUBLIC_SIGNATURES_IDENTICAL: PASS")
print("\nCHANGED METHODS:")
for name in sorted(changed):
    print(" -", name)

print("\nDIFF:", diff_path)
print("REPORT:", report_path)
print("\nSHA256:")
print("Production:", report["production_sha256"])
print("Candidate: ", report["candidate_sha256"])
print("Lease:     ", report["lease_sha256"])
print("Backup:    ", report["backup_sha256"])
