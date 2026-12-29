# BLACK AI DEV TEAM — V21 Native HANDLE Ownership

Дата фиксации: 2026-11-25
Статус: Production integration verified

## 1. Итог

V21 Native HANDLE Ownership интегрирован в Production EXE Builder.
Интеграция и последующие проверки завершились успешно.

Production-код после интеграции не изменялся в ходе тестирования.

## 2. Production-файлы и SHA-256

| Файл | SHA-256 |
|---|---|
| app/core/exe_builder.py | 2C58CDF77B93CAC414484BD8DEB5C2B2AA3821F1445D5D448BC0D6D3AF956CD4 |
| app/core/native_handle_owner_lease_v21.py | B52A015148F03EEEEF7B1E2C3B1BA20F09A8853345DECE3FE6BCC60C8DCB7A04 |
| Original exe_builder.py backup | 5CC6DAA185987B4F547DD88219E4D6D9A647E75B78E527F286EEA7899176DB88 |

## 3. Архитектура V21

- Windows Job Object HANDLE управляется через NativeHandleOwner.
- Popen продолжает владеть process._handle.
- Доступ к Job Object HANDLE предоставляется через thread-bound borrow lease.
- Закрытие HANDLE ожидает завершения активных borrow-операций.
- Завершение дерева процессов выполняется через Job Object.
- При таймауте формируется отчёт сборки.
- Ошибки закрытия Job Object не должны незаметно заменять первичную ошибку выполнения.

## 4. Изменённые методы EXEBuilder

В Production Builder изменены пять методов:

1. _assign_and_resume_windows_process
2. _close_windows_job
3. _create_windows_job
4. _run_build_process
5. _terminate_process_tree

Методы __init__ и build_project сохранили исходные сигнатуры.
Верхнеуровневые импорты не изменялись.
Сравнение AST подтвердило отсутствие добавленных или удалённых методов класса.

## 5. Lease-модуль

Файл: app/core/native_handle_owner_lease_v21.py

SHA-256:
B52A015148F03EEEEF7B1E2C3B1BA20F09A8853345DECE3FE6BCC60C8DCB7A04

Lease-модуль обеспечивает контролируемое заимствование HANDLE, учёт активных операций и сериализацию закрытия владельцем.

## 6. Результаты тестирования

### Статические и mock-тесты

- Static audit: 33/33.
- Mock behavior: 6 passed.
- Mock Win32: 8 passed.
- V21 failure/concurrency: 6 passed.
- Thread isolation/stress: 4 passed.
- Всего статических и mock-проверок: 57/57.

### Реальные Windows-тесты в Sandbox

- Job Object normal exit: passed.
- Timeout termination: passed.
- Process-tree termination: passed.
- Normal process HANDLE comparison: 30 запусков, baseline/final 191, delta 0.
- Repeated timeout/tree: 20 циклов, после первоначального роста +3 дальнейшего роста не наблюдалось.
- Сравнение с обычным subprocess timeout не выявило дополнительной утечки HANDLE со стороны V21.
- Actual build_project timeout integration в Sandbox: passed.
- Повторные timeout cycles: passed.
- PyInstaller import/Lease lifecycle probe: passed.
- Smoke Build: EXE собран и запущен, exit code 0, stdout V21_SMOKE_BUILD_OK.

### Production Builder smoke test

- Загружен именно app/core/exe_builder.py.
- PyInstaller 6.22.3.
- Build success: True.
- Return code: 0.
- EXE exit code: 0.
- EXE stdout: V21_SMOKE_BUILD_OK.

### Production process-tree timeout

Проверен установленный Production _run_build_process.

- Timeout: True.
- Родительский PID 18592: EXITED_1.
- Дочерний PID 16832: EXITED_1.
- Проверка завершения выполнена через Windows API.

### Production build_project timeout

Проверен полный метод build_project() установленного Production Builder.

- success: false.
- error: Build timeout after 4 seconds.
- build_report.txt создан.
- Диагностика runtime сохранена.
- Родительский PID 19032: EXITED_1.
- Дочерний PID 16820: EXITED_1.
- Production SHA-256 до и после теста совпали.

## 7. Резервные копии

Оригинальная резервная копия:

D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe\EXEBuilderNativeLeasePrototype\V21_INTEGRATION_PREPARATION_20261125_142814\ProductionBackup\exe_builder.py

Ожидаемый SHA-256:
5CC6DAA185987B4F547DD88219E4D6D9A647E75B78E527F286EEA7899176DB88

Дополнительные swap backup-файлы с совпадающим оригинальным SHA-256:

Не обнаружены в папке подготовки при итоговой проверке. Основная резервная копия ProductionBackup\exe_builder.py проверена отдельно и имеет ожидаемый оригинальный SHA-256.



Резервные копии не удалять до завершения последующего периода эксплуатации.

## 8. Порядок отката

Откат выполнять только при подтверждённой необходимости и после остановки процессов, использующих Builder.

1. Проверить SHA-256 резервной копии.
2. Сохранить текущий Production exe_builder.py отдельно для расследования.
3. Восстановить оригинальный exe_builder.py из ProductionBackup.
4. Удалить native_handle_owner_lease_v21.py только после проверки, что восстановленный Builder больше его не импортирует.
5. Проверить AST/compile и импорт EXEBuilder.
6. Выполнить Sandbox smoke test.
7. Сохранить журнал отката и контрольные суммы.

Этот отчёт не выполняет откат и не меняет Production.

## 9. Ограничения вывода

Пройденные тесты подтверждают проверенные сценарии нормального завершения, таймаута, завершения дерева процессов и Smoke Build.

Они не являются гарантией отсутствия всех возможных ошибок на любых проектах, конфигурациях Windows или сторонних PyInstaller hooks.

## 10. Финальный статус

V21 Production integration: VERIFIED

Production Builder SHA-256:
2C58CDF77B93CAC414484BD8DEB5C2B2AA3821F1445D5D448BC0D6D3AF956CD4

Lease module SHA-256:
B52A015148F03EEEEF7B1E2C3B1BA20F09A8853345DECE3FE6BCC60C8DCB7A04

Original backup SHA-256:
5CC6DAA185987B4F547DD88219E4D6D9A647E75B78E527F286EEA7899176DB88

Production source files were not modified by the verification tests.
