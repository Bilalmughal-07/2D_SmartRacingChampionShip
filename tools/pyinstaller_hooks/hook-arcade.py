"""Bundle Arcade data with VERSION as a file, not a destination directory.

Arcade 3.3.3's distributed hook nests VERSION/VERSION, causing its frozen
runtime to report version 0.0.0. Keep the package's own resource layout.
"""

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

datas = collect_data_files("arcade", includes=["VERSION", "resources/system/**"])
binaries = collect_dynamic_libs("pymunk")
hiddenimports = ["arcade.gl.backends.opengl.provider", "arcade.gl.backends.opengl"]
