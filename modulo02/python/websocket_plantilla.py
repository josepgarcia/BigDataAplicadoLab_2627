"""Plantilla conceptual: sin URL ni adaptación de proveedor validadas."""

import asyncio
import json
import logging

import websockets

from fuente_controlada import adaptar_cotizacion


def adaptar_evento(datos: dict) -> dict:
    return adaptar_cotizacion(datos, datos["symbol"], "websocket")


async def consumir(url: str) -> None:
    espera = 1
    fallos = 0
    while fallos < 5:
        try:
            async with websockets.connect(url) as conexion:
                async for mensaje in conexion:
                    try:
                        evento = adaptar_evento(json.loads(mensaje))
                    except (KeyError, ValueError, TypeError) as error:
                        logging.error("Mensaje incompatible, no publicado: %s", error)
                        continue
                    espera = 1
                    fallos = 0
                    print(json.dumps(evento, ensure_ascii=False))
                raise OSError("La fuente cerró la conexión")
        except (OSError, ValueError, websockets.WebSocketException) as error:
            fallos += 1
            logging.warning("Conexión interrumpida: %s. Reintento en %s s", error, espera)
            if fallos == 5:
                raise RuntimeError("Agotados cinco intentos consecutivos") from error
            await asyncio.sleep(espera)
            espera = min(espera * 2, 30)


if __name__ == "__main__":
    raise SystemExit("Plantilla sin conexión: valida antes URL, campos y restricciones del proveedor")
