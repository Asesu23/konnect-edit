from PyInstaller.utils.hooks import collect_all

datas, binaries, hiddenimports = collect_all("imageio_ffmpeg")
datas += [("konnect_edit/assets", "konnect_edit/assets")]

a = Analysis(
    ["main.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["scipy", "matplotlib", "pytest"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="konnect-edit",
    debug=False,
    strip=False,
    upx=False,
    console=True,
    hide_console="hide-early",
)
