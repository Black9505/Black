# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules

hiddenimports = ['language_manager', 'test_runner', 'exe_builder', 'auto_repair', 'code_validator', 'project_builder', 'repair_patch', 'team', 'architecture_validator', 'native_handle_owner_lease_v21']
hiddenimports += collect_submodules('PySide6')


a = Analysis(
    ['D:/BLACK_AI_DEV_TEAM/tests/SandboxFullAppPackaging_20261126_000211/package_src/main.py'],
    pathex=['D:/BLACK_AI_DEV_TEAM/tests/SandboxFullAppPackaging_20261126_000211/package_src/core', 'D:/BLACK_AI_DEV_TEAM/tests/SandboxFullAppPackaging_20261126_000211/package_src/agents'],
    binaries=[],
    datas=[('D:/BLACK_AI_DEV_TEAM/tests/SandboxFullAppPackaging_20261126_000211/package_src/core', 'core'), ('D:/BLACK_AI_DEV_TEAM/tests/SandboxFullAppPackaging_20261126_000211/package_src/agents', 'agents')],
    hiddenimports=hiddenimports,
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
    name='BLACK_AI_DEV_TEAM',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    contents_directory='_internal',
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='BLACK_AI_DEV_TEAM',
)
