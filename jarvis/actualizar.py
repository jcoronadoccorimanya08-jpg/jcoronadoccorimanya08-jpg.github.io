"""
Rojo se actualiza solo: al prender, mira en GitHub si hay una versión nueva y, si la hay,
baja sus archivos y los reemplaza. Nunca toca lo tuyo: claves, configuración, memoria,
datos de tus apps, voces, registros ni el Chrome aparte de la música.

Todo o nada: si falla la descarga de un solo archivo, no cambia ninguno.
Sin internet, Rojo arranca igual con la versión que tienes.
"""

import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

CARPETA = Path(__file__).parent
REPO = "jcoronadoccorimanya08-jpg/jcoronadoccorimanya08-jpg.github.io"
RAMA = "ccr-49524636-7c60sy"
# Estos nunca se tocan (además de todo lo que no esté en la lista ARCHIVOS).
PROPIOS = {"config.json", "clave_elevenlabs.txt", "clave_claude.txt", "clave_groq.txt", "memoria.json",
           "apps.json", "rojo.log", "rojo.anterior.log"}


def leer(url, timeout=8):
    pedido = urllib.request.Request(url, headers={"User-Agent": "rojo-actualizador"})
    with urllib.request.urlopen(pedido, timeout=timeout) as r:
        return r.read()


def version_local():
    try:
        return int((CARPETA / "VERSION").read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return 0


def actualizar():
    rama = RAMA
    try:
        rama = json.loads((CARPETA / "config.json").read_text(encoding="utf-8")).get("rama_rojo", RAMA)
    except (OSError, ValueError):
        pass
    try:
        # El commit exacto de la última versión: así todos los archivos son de la misma versión.
        sha = json.loads(leer(f"https://api.github.com/repos/{REPO}/commits/{rama}"))["sha"]
        base = f"https://raw.githubusercontent.com/{REPO}/{sha}/jarvis/"
        nueva = int(leer(base + "VERSION").decode().strip())
    except Exception as e:
        print(f"(No pude revisar si hay versión nueva: {str(e)[:60]}. Sigo con la que tengo.)")
        return False
    actual = version_local()
    if nueva <= actual:
        return False
    print(f"Hay una versión nueva de Rojo ({actual} -> {nueva}). Actualizando...")
    try:
        lista = [n.strip() for n in leer(base + "ARCHIVOS").decode().splitlines() if n.strip()]
        lista = [n for n in lista if n not in PROPIOS and "/" not in n and "\\" not in n and not n.startswith(".")]
        bajados = {n: leer(base + n, timeout=20) for n in lista + ["VERSION"]}
    except Exception as e:
        print(f"(La descarga falló: {str(e)[:60]}. No cambié nada.)")
        return False
    viejo_requisitos = (CARPETA / "requirements.txt").read_bytes() if (CARPETA / "requirements.txt").exists() else b""
    for nombre, contenido in bajados.items():
        destino = CARPETA / nombre
        if destino.exists() and destino.read_bytes() == contenido:
            continue
        if nombre.endswith(".bat") and destino.exists():
            # Un .bat no se puede cambiar mientras corre: queda listo y se cambia solo la próxima vez que se abre.
            (CARPETA / (nombre + ".nuevo")).write_bytes(contenido)
            continue
        temporal = CARPETA / (nombre + ".bajando")
        temporal.write_bytes(contenido)
        os.replace(temporal, destino)
    if bajados.get("requirements.txt", viejo_requisitos) != viejo_requisitos:
        print("Instalando lo nuevo que necesita (un momento)...")
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", str(CARPETA / "requirements.txt")])
    print(f"Listo: Rojo ahora está en la versión {nueva}.")
    return True


if __name__ == "__main__":
    actualizar()
