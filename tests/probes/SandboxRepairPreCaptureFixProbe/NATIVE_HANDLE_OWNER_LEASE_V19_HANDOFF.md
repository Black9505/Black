# NativeHandleOwner Lease — V19 Handoff Report

**Статус:** проверенный экспериментальный кандидат в Sandbox  
**Дата фиксации:** 2026-11-24  
**Область:** Windows HANDLE ownership / lease API  
**Production integration:** NOT PERFORMED  
**V23 integration:** NOT PERFORMED

---

## 1. Файлы кандидатов

### V18 reference candidate

- File: `native_handle_owner_lease_hardened_v18_candidate.py`
- SHA-256: `B339833C58122BF648F1B0C4C5F4E8DEE0DD6FB51BBF6335F5B35E68743C293F`
- Роль: контрольная версия для сравнения поведения и реализации `close()`.
- Статус: сохранён без изменений.

### V19 universal lease candidate

- File: `native_handle_owner_lease_universal_v19_candidate.py`
- SHA-256: `B0B804C4002B14946E9FFB404B8AE6FACB927B20228D33BD11263B9E2CF461EF`
- Размер: 19887 bytes
- Статус: sandbox candidate; тестирование описано ниже.

## 2. Архитектура V19

V19 заменяет выдачу сырого HANDLE из `borrow()` на объект `NativeHandleLease`.

Основные свойства:

1. `borrow()` выдаёт lease-объект.
2. `lease.invoke(operation_name, *args, **kwargs)` вызывает зарегистрированный адаптер.
3. Lease привязан к потоку, в котором был создан.
4. После выхода из контекста lease деактивируется.
5. Реестр адаптеров обёрнут в `MappingProxyType`.
6. `close()` сохраняет AST-структуру V18.
7. Закрытие ожидает завершения активных borrow/lease.
8. Callback закрытия выполняется вне критической секции блокировки согласно сохранённой реализации V18.

Адаптеры считаются доверенными компонентами. Они получают сырой HANDLE и технически могут сохранить его, вернуть наружу или передать другому коду.

## 3. Результаты тестирования V19

### Базовые функциональные тесты

**Результат: 8/8 PASS**

Проверялись:
- передача HANDLE адаптеру с аргументами;
- отклонение неизвестной операции;
- недействительность lease после выхода из контекста;
- запрет использования lease из другого потока;
- сохранение очистки borrow при исключении адаптера;
- ожидание активного lease при close;
- идемпотентность close;
- отклонение некорректного реестра адаптеров.

### Конкурентные тесты

**Результат: 4/4 PASS**

Проверялись:
- вложенные lease;
- запрет close из активного borrow;
- повторный вход в close из callback;
- конкурентные borrowers и closers.

В интенсивном сценарии:
- 10 раундов;
- 800 вызовов адаптеров;
- 30 конкурирующих вызовов close;
- зависаний и повторного выполнения callback не обнаружено.

### Реальные Windows HANDLE

**Результат: 2/2 PASS**

Использовались реальные Win32 Event HANDLE:
- 10 независимых циклов создания, установки события, ожидания и закрытия;
- callback закрытия вызван ровно один раз на каждый HANDLE;
- активный lease удерживал HANDLE действительным до выхода из контекста;
- после закрытия HANDLE становился недействительным.

### Статический аудит

**Результат: 8/8 PASS**

Подтверждены:
- контрольные SHA-256 V18 и V19;
- идентичность AST метода `close()`;
- выдача lease из `borrow()`;
- отсутствие публичного метода/свойства `handle`;
- структура lease;
- неизменяемая оболочка реестра адаптеров;
- поиск адаптера и передача ему `owner._handle`;
- проверки активности lease и идентификатора потока.

### Общий результат

| Набор | Результат |
|---|---:|
| Базовые тесты | 8/8 |
| Конкурентные тесты | 4/4 |
| Реальные Windows HANDLE | 2/2 |
| Статический аудит | 8/8 |
| **Всего** | **22/22** |

Результаты относятся к перечисленным тестовым сценариям и не являются доказательством отсутствия всех возможных ошибок.

## 4. Сохранность контрольных файлов

### Production

- File: `app\core\repair_patch.py`
- SHA-256 snapshot: `55BFB9741B838C0427F7BD4246F38A0A3FC4C7FDDEE91BD580CC34E9E8DB5384`

Это контрольный снимок на момент подготовки отчёта. Без исходного baseline-хеша он сам по себе не доказывает неизменность относительно более ранней даты.

### V23 inventory

Найдено файлов: **15**

- `tests\SandboxRepairPreCaptureFixProbe\durable_journal_v23_before_concurrency_lock.py` — `5A5FF310E2EF256853456CA68015542D45F58CC5DDD88D5CB2D9390736DA3F69`
- `tests\SandboxRepairPreCaptureFixProbe\durable_journal_v23_before_type_fix.py` — `70433B97C723FB6FA1EB3BE83DF592D6F8575A1098A3EA3F3CCC4E04EEF97509`
- `tests\SandboxRepairPreCaptureFixProbe\durable_journal_v23_native_candidate.before_native_lock.py` — `8AD37762C842C0048D8D7856E7E67E29CA41BDF164CC7677F0D9D34A4F73DE09`
- `tests\SandboxRepairPreCaptureFixProbe\durable_journal_v23_native_candidate.py` — `476BA5643ACE52BBB9C8F7C118C2D10F45017C392E7E0B40045392DFDC1BA474`
- `tests\SandboxRepairPreCaptureFixProbe\durable_journal_v23_recovery_hardening_candidate.p01_before_patch.py` — `476BA5643ACE52BBB9C8F7C118C2D10F45017C392E7E0B40045392DFDC1BA474`
- `tests\SandboxRepairPreCaptureFixProbe\durable_journal_v23_recovery_hardening_candidate.p02_before_patch.py` — `8F49BCD41DEBEBE85B866B6C795CB307B092F46BC80C31D3A73EAE491E613C22`
- `tests\SandboxRepairPreCaptureFixProbe\durable_journal_v23_recovery_hardening_candidate.p03_before_patch.py` — `FB1A271061A344B96FF052372661B71AC31C45E4678D74374357F3B72F23455F`
- `tests\SandboxRepairPreCaptureFixProbe\durable_journal_v23_recovery_hardening_candidate.p0411_before_patch.py` — `3F2F63E779DCE07486CF7ECA90C02AA18DD5010B608481732406FE3596167C9F`
- `tests\SandboxRepairPreCaptureFixProbe\durable_journal_v23_recovery_hardening_candidate.p04121_before_patch.py` — `CC5203104E40409E105E2602ECEB241B1AE4F5D8580DA63313FEE1FBB2821D06`
- `tests\SandboxRepairPreCaptureFixProbe\durable_journal_v23_recovery_hardening_candidate.p04125_before_patch.py` — `BF44DB0F616598C6338E7E79C42A60716EB038AD2FE9FCCB0465A05500AB79C3`
- `tests\SandboxRepairPreCaptureFixProbe\durable_journal_v23_recovery_hardening_candidate.p0437_before_patch.py` — `509C11184021E3363C0ECD4A5D726A1A796BC832D20D593A5234C3A986B23861`
- `tests\SandboxRepairPreCaptureFixProbe\durable_journal_v23_recovery_hardening_candidate.p071_before_patch.py` — `6F8C79BF3268D685DC81DCE615D304A2651887DBAF3EC4DAABEF7D8F26A1302F`
- `tests\SandboxRepairPreCaptureFixProbe\durable_journal_v23_recovery_hardening_candidate.p076_before_patch.py` — `ED945953D795EF0114697B7423FF4AEFAB5D42A84A4EC49E82A203CD6A08B70C`
- `tests\SandboxRepairPreCaptureFixProbe\durable_journal_v23_recovery_hardening_candidate.py` — `781E1A2CBE6B84A50ED10465BF9C8066895D66DA1580BE409F0220178DADA838`
- `tests\SandboxRepairPreCaptureFixProbe\durable_journal_v23.py` — `8AD37762C842C0048D8D7856E7E67E29CA41BDF164CC7677F0D9D34A4F73DE09`

Это текущий SHA-256 inventory. Для доказательства отсутствия изменений относительно предыдущего состояния требуется сравнение с сохранённым baseline inventory.

## 5. Ограничения и остаточные риски

1. Python underscore-атрибуты не являются механизмом безопасности. `owner._handle` доступен через introspection.
2. Доверенный адаптер может сохранить сырой HANDLE или раскрыть его вызывающему коду.
3. Проверены реальные Event HANDLE, но не все разновидности Windows HANDLE.
4. `MappingProxyType` защищает интерфейс отображения от обычного изменения, но не превращает весь Python-объект в защищённую границу.
5. Lease ограничивает штатный путь использования API, но не защищает от произвольного кода, работающего в том же процессе.
6. Тесты не заменяют отдельную проверку каждого адаптера и каждого типа HANDLE.

## 6. Правила дальнейшей работы

- Не изменять V18 reference candidate.
- Не изменять V19 без создания новой версии кандидата и нового SHA-256.
- Не изменять Production `repair_patch.py` в рамках этого этапа.
- Не изменять оригинальные V23-файлы и их резервные копии.
- Не переносить V19 в Production/V23 без отдельного плана интеграции, review и регрессионных тестов.
- Все последующие эксперименты проводить в Sandbox.

## 7. Итоговое решение

**V19 принят как проверенный sandbox-кандидат NativeHandleOwner Lease.**

Он прошёл 22 проверки в четырёх наборах, включая тесты реальных Windows Event HANDLE и статическое сравнение метода `close()` с V18.

Это решение не означает production approval и не разрешает интеграцию с V23.

---

*End of V19 handoff report.*
