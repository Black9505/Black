# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['D:/BLACK_AI_DEV_TEAM/tests/SandboxRepairPreCaptureFixProbe/EXEBuilderNativeLeasePrototype/_V21_PYINSTALLER_IMPORT_PROBE_20261125_142643/main.py'],
    pathex=['D:/BLACK_AI_DEV_TEAM/tests/SandboxRepairPreCaptureFixProbe/EXEBuilderNativeLeasePrototype/_V21_PYINSTALLER_IMPORT_PROBE_20261125_142643'],
    binaries=[],
    datas=[],
    hiddenimports=['exe_builder'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='V21ImportPackagingProbe',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='V21ImportPackagingProbe',
)
