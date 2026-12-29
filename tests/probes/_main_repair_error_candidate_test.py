from pathlib import Path
import ast
import sys
from types import SimpleNamespace

candidate = Path(sys.argv[1])
source = candidate.read_text(encoding="utf-8")
tree = ast.parse(source, filename=str(candidate))

matches = []
for node in ast.walk(tree):
    if isinstance(node, (ast.ClassDef, ast.Module)):
        for item in node.body:
            if isinstance(item, ast.FunctionDef) and item.name == "_on_repair_apply_error":
                matches.append(item)

if len(matches) != 1:
    raise SystemExit(f"HANDLER_COUNT_INVALID: {len(matches)}")

handler = matches[0]
module = ast.Module(body=[handler], type_ignores=[])
ast.fix_missing_locations(module)

messages = []

class FakeMessageBox:
    @staticmethod
    def critical(*args):
        messages.append(args)

namespace = {"QMessageBox": FakeMessageBox}
exec(compile(module, str(candidate), "exec"), namespace)

method = namespace["_on_repair_apply_error"]

class FakeControl:
    def __init__(self):
        self.enabled = None

    def setEnabled(self, value):
        self.enabled = value

class FakeStatus:
    def __init__(self):
        self.value = None

    def setText(self, value):
        self.value = value

class FakeLanguage:
    def get(self, key):
        values = {
            "repair.critical_status": "Критическая ошибка: {name}",
            "repair.critical_title": "Ошибка восстановления",
            "repair.blocked_body": "Проект заблокирован",
        }
        return values[key]

manager = object()

ui = SimpleNamespace(
    repair_project_name="CandidateProject",
    repair_manager=manager,
    repair_blocked_projects=set(),
    run_tests_button=FakeControl(),
    prepare_repair_button=FakeControl(),
    cancel_repair_button=FakeControl(),
    apply_repair_button=FakeControl(),
    projects_status=FakeStatus(),
    language_manager=FakeLanguage(),
)

method(ui, RuntimeError("TEST_ERROR"))

assert ui.repair_manager is manager, "MANAGER_REFERENCE_LOST"
assert ui.repair_project_name == "CandidateProject", "PROJECT_NAME_LOST"
assert "CandidateProject" in ui.repair_blocked_projects, "PROJECT_NOT_BLOCKED"

controls = (
    ui.run_tests_button,
    ui.prepare_repair_button,
    ui.cancel_repair_button,
    ui.apply_repair_button,
)
assert all(control.enabled is False for control in controls), "BUTTON_NOT_DISABLED"

assert ui.projects_status.value == "Критическая ошибка: CandidateProject"
assert len(messages) == 1, "CRITICAL_MESSAGE_NOT_SHOWN"

print("MANAGER_REFERENCE_PRESERVED: PASS")
print("PROJECT_NAME_PRESERVED: PASS")
print("PROJECT_MARKED_BLOCKED: PASS")
print("ALL_FOUR_BUTTONS_DISABLED: PASS")
print("STATUS_UPDATED: PASS")
print("CRITICAL_MESSAGE_SHOWN: PASS")
print("MAIN_REPAIR_ERROR_CANDIDATE_TEST: PASS")
