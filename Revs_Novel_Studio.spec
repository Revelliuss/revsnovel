# -*- mode: python ; coding: utf-8 -*-
# Revs Novel Studio v0.9 — PyInstaller --onedir Paketleme (Hızlı Açılış <1 sn)
import os
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

mobile_web_files = [
    'index.html',
    'app.js',
    'style.css',
    'sw.js',
    'manifest.json',
    'favicon.ico',
    'icon.png',
    'icon-192.png',
    'icon-512.png',
    'icon.svg',
    'lotm_cover.jpg',
    'starter_data.json',
]

datas = [
    ('web', 'web'),
    ('mobile/lib', 'mobile/lib'),
    ('app_icon.ico', '.'),
    ('app_icon.png', '.'),
]
for _mf in mobile_web_files:
    _mp = os.path.join('mobile', _mf)
    if os.path.isfile(_mp):
        datas.append((_mp, 'mobile'))

binaries = []
datas += collect_data_files('webview')
binaries += collect_dynamic_libs('webview')

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=[
        'webview.platforms.winforms',
        'webview.platforms.edgechromium',
        'certifi',
        'requests',
        'cloudscraper',
        'explore_covers_data',
        'translation_lab',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'webview.platforms.android',
        'webview.platforms.cocoa',
        'webview.platforms.gtk',
        'webview.platforms.qt',
        'tkinter',
        'playwright',
        'pytest',
    ],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Revs_Novel_Studio',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['app_icon.ico'],
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='Revs_Novel_Studio',
)
