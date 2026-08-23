"""Compila jats-pub.exe (CLI, consola) y jats-pub-gui.exe (GUI, sin consola)
con PyInstaller a partir de jats_pub.spec, y los deja en dist/.

Uso:  python scripts/build_exe.py
Requiere el extra [build] instalado: pip install -e .[build,gui]

Nota: Quarto/Pandoc/veraPDF/Java NO se empaquetan (entorno.py los busca en
PATH en tiempo de ejecucion, igual que en modo no-empaquetado); quien
distribuya el .exe los sigue necesitando instalados aparte.
"""

import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def main() -> int:
    resultado = subprocess.run(
        [sys.executable, "-m", "PyInstaller", "jats_pub.spec", "--clean", "--noconfirm"],
        cwd=RAIZ,
        check=False,
    )
    if resultado.returncode != 0:
        return resultado.returncode

    dist = RAIZ / "dist"
    print(f"\nListos en {dist}:")
    for ejecutable in sorted(dist.glob("*.exe")):
        tamano_mb = ejecutable.stat().st_size / (1024 * 1024)
        print(f"  {ejecutable.name} ({tamano_mb:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
