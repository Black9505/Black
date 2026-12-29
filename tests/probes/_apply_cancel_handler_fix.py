from pathlib import Path
import hashlib
import py_compile

path = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\app\main.py")
text = path.read_text(encoding="utf-8")

old = '''        try:
            manager.cancel_pending()
        except Exception as error:
'''

new = '''        try:
            cancelled = manager.cancel_pending()
            if not cancelled:
                self.projects_status.setText(
                    "Операция выполняется. Отмена сейчас недоступна."
                )
                return
        except Exception as error:
'''

if text.count(old) != 1:
    raise SystemExit(
        f"EXPECTED_ONE_TARGET_BLOCK_FOUND: {text.count(old)}. FILE NOT CHANGED."
    )

updated = text.replace(old, new, 1)

compile(updated, str(path), "exec")
path.write_text(updated, encoding="utf-8")

py_compile.compile(str(path), doraise=True)

print("CANCEL_HANDLER_PATCH: APPLIED")
print("SYNTAX_CHECK: PASS")
print("NEW_SHA256:", hashlib.sha256(path.read_bytes()).hexdigest().upper())
