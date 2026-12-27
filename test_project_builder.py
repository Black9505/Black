import sys
from pathlib import Path

project = Path(__file__).resolve().parent
sys.path.insert(0, str(project / "app" / "core"))

from project_builder import ProjectBuilder

builder = ProjectBuilder()

name = "BLACK_TEST_APP"

files = {
    "main.py": """
def main():
    print("BLACK TEST APP STARTED")

if __name__ == "__main__":
    main()
""",
    "ui.py": """
class MainWindow:
    def __init__(self):
        self.title = "BLACK TEST APP"
""",
    "styles.py": """
APP_THEME = "dark"
"""
}

print("=" * 50)
print("BLACK AI DEV TEAM — PROJECT BUILDER TEST")
print("=" * 50)

try:
    result = builder.create_project(name, files)
    print("CREATE:", result)

    validation = builder.validate_project(name)
    print("VALIDATION:", validation)

    report = builder.save_report(name, validation)
    print("REPORT:", report)

    if not validation["success"]:
        raise RuntimeError("Validation failed")

    print("\nSUCCESS: PROJECT BUILDER TEST PASSED")

except Exception as error:
    print("\nERROR:", error)
    raise
