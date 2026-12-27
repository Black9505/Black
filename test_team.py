import sys
from pathlib import Path

project = Path(__file__).resolve().parent
sys.path.insert(0, str(project / "app" / "agents"))

from team import AITeamOrchestrator

def show_step(role, status):
    print(f"\n[{role}] {status}", flush=True)

print("=" * 55)
print("BLACK AI DEV TEAM — TEAM TEST")
print("=" * 55)

team = AITeamOrchestrator()

task = """
Создай небольшую Python-функцию safe_divide(a, b).
Она должна делить два числа, обрабатывать деление на ноль
и возвращать понятный результат.
Предложи тесты для проверки функции.
"""

try:
    results = team.run_task(task, on_step=show_step)

    output = project / "data" / "team_test_results.txt"
    output.parent.mkdir(parents=True, exist_ok=True)

    with output.open("w", encoding="utf-8") as file:
        for role, answer in results.items():
            file.write(f"\n{'=' * 55}\n")
            file.write(f"{role}\n")
            file.write(f"{'=' * 55}\n")
            file.write(answer + "\n")

    print("\n" + "=" * 55)
    print("SUCCESS: ВСЕ ЧЕТЫРЕ РОЛИ ЗАВЕРШИЛИ РАБОТУ")
    print(f"Результаты сохранены: {output}")
    print("=" * 55)

except Exception as error:
    print("\nTEAM ERROR:", repr(error))
    raise
