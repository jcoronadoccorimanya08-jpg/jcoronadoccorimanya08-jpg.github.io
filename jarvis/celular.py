"""
Rojo de bolsillo: Rojo también en tu celular (https://jcoronadoccorimanya08-jpg.github.io/rojo-movil/).

Se conecta UNA vez con un código QR: jarvis.bat, opción 16, o dile a Rojo «conecta mi celular». El código lleva la
dirección de tu puente de Google y su clave (y tu nombre y tu ciudad, para que te salude bien). Rojo lo muestra en
una página que se borra sola al minuto y medio. No le saques foto ni la compartas: es la llave de tu agenda y tu Gmail.
"""

import base64
import json
import threading

import poderes
import puente

PAGINA = f"{poderes.SITIO}/rojo-movil/"


def enlace() -> str:
    d = puente.datos()
    datos = {"u": d["url"], "k": d["clave"], "n": poderes.nombre(), "ci": poderes.ciudad(),
             "a": poderes.config().get("asistente", "Rojo")}
    codigo = base64.urlsafe_b64encode(json.dumps(datos, separators=(",", ":"), ensure_ascii=False).encode()).decode()
    return PAGINA + "#c=" + codigo.rstrip("=")


def pagina_qr(svg: str) -> str:
    return f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><title>Rojo en tu celular</title>
<style>
  body {{ margin: 0; min-height: 100vh; display: grid; place-items: center; background: #05080d; color: #dbe7f0;
         font: 17px/1.5 "Segoe UI", system-ui, sans-serif; text-align: center; }}
  main {{ max-width: 560px; padding: 24px; }}
  .qr {{ background: #fff; padding: 18px; border-radius: 18px; display: inline-block; margin: 18px 0; }}
  small {{ color: #7f93a3; display: block; }}
</style></head><body><main>
  <h1>Rojo en tu celular</h1>
  <p>Abre la <b>cámara</b> de tu celular, apunta a este código y toca el enlace que aparece.</p>
  <div class="qr">{svg}</div>
  <p>Después, en Chrome del celular: menú ⋮ → <b>Agregar a la pantalla principal</b> (o «Instalar app»).</p>
  <small>Este código es la llave de tu agenda y tu Gmail: no le saques foto ni lo compartas.
  La página se borra sola en un minuto y medio.</small>
</main></body></html>"""


def borrar_qr():
    (poderes.CARPETA / "celular_qr.html").unlink(missing_ok=True)


def mostrar_qr() -> str:
    if not puente.conectado():
        return "Primero conecta el puente de Google: jarvis punto bat, opción 15."
    import segno
    svg = segno.make(enlace(), error="m").svg_inline(scale=7, dark="#000", light="#fff", border=2)
    ruta = poderes.CARPETA / "celular_qr.html"
    ruta.write_text(pagina_qr(svg), encoding="utf-8")
    poderes.abrir_url(ruta.as_uri())
    reloj = threading.Timer(90, borrar_qr)
    reloj.daemon = True
    reloj.start()
    return "Te puse el código en la pantalla: escanéalo con la cámara de tu celular. Se borra solo en un minuto y medio."
