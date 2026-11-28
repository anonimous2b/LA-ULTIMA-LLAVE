"""Demuestra, paso a paso y sin confiar en nosotros, que un archivo existía en una fecha.

Uso:
    pip install opentimestamps
    python3 verificar_sello.py <archivo.html>

Necesita <archivo.html>.ots al lado. Hace cuatro cosas:
  1. Calcula la huella SHA256 del archivo.
  2. Comprueba que el sello .ots es de esa huella.
  3. Recorre las operaciones del sello (cada una es un SHA256 o un pegado de bytes) hasta llegar a la
     «raíz de Merkle» de un bloque de Bitcoin.
  4. Pide ese bloque a dos exploradores públicos (blockstream.info y mempool.space) y compara su raíz
     de Merkle con la calculada. A los exploradores solo se les manda el número de bloque.

Si las raíces coinciden, el archivo existía antes de la hora de ese bloque: nadie puede fabricar
hoy un archivo con esa huella ni cambiar un bloque de Bitcoin ya minado.
"""
import ctypes.util
import datetime
import hashlib
import json
import subprocess
import sys

# misma falla del Kali Live que resuelve _ots.py: sin /etc/ld.so.cache no encuentra OpenSSL
_buscar = ctypes.util.find_library
ctypes.util.find_library = lambda n: _buscar(n) or {"ssl": "libssl.so.3", "crypto": "libcrypto.so.3"}.get(n)

from opentimestamps.core.notary import BitcoinBlockHeaderAttestation, PendingAttestation  # noqa: E402
from opentimestamps.core.op import OpAppend, OpPrepend, OpSHA256  # noqa: E402
from opentimestamps.core.serialize import StreamDeserializationContext  # noqa: E402
from opentimestamps.core.timestamp import DetachedTimestampFile  # noqa: E402

EXPLORADORES = {
    "blockstream.info": "https://blockstream.info/api",
    "mempool.space": "https://mempool.space/api",
}


def pedir(url):
    r = subprocess.run(["curl", "-s", "-f", "-m", "30", url], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"no respondió {url}")
    return r.stdout.strip()


def caminos(ts, recorrido=()):
    """Cada camino desde la huella del archivo hasta una atestación: (operaciones, atestación, mensaje final)."""
    for at in ts.attestations:
        yield list(recorrido), at, ts.msg
    for op, sub in ts.ops.items():
        yield from caminos(sub, recorrido + ((op, sub.msg),))


def describir(op):
    if isinstance(op, OpSHA256):
        return "SHA256 del resultado"
    if isinstance(op, OpAppend):
        return f"pegar al final  {op[0].hex()[:16]}…" if len(op[0]) > 8 else f"pegar al final  {op[0].hex()}"
    if isinstance(op, OpPrepend):
        return f"pegar al inicio {op[0].hex()[:16]}…" if len(op[0]) > 8 else f"pegar al inicio {op[0].hex()}"
    return str(op)


def main(archivo):
    datos = open(archivo, "rb").read()
    huella = hashlib.sha256(datos).digest()
    print(f"ARCHIVO  {archivo}\n         {len(datos):,} bytes")
    print(f"\n1) Huella SHA256 del archivo, calculada ahora:\n   {huella.hex()}")

    with open(archivo + ".ots", "rb") as f:
        sello = DetachedTimestampFile.deserialize(StreamDeserializationContext(f))
    print(f"\n2) Huella que figura dentro del sello .ots:\n   {sello.file_digest.hex()}")
    if sello.file_digest != huella:
        print("   NO COINCIDEN: el archivo cambió o el sello es de otro archivo.")
        return 1
    print("   Coinciden: el sello es de este archivo exacto.")

    bitcoin = [(ops, at, msg) for ops, at, msg in caminos(sello.timestamp)
               if isinstance(at, BitcoinBlockHeaderAttestation)]
    pendientes = [at for _, at, _ in caminos(sello.timestamp) if isinstance(at, PendingAttestation)]
    if not bitcoin:
        print(f"\n3) El sello todavía no llegó a Bitcoin ({len(pendientes)} calendarios pendientes). "
              "Correr archivar_fuentes.py <proyecto> --actualizar más tarde.")
        return 1

    ops, at, raiz = min(bitcoin, key=lambda c: c[1].height)
    print(f"\n3) Camino del sello hasta el bloque {at.height} de Bitcoin ({len(ops)} operaciones):")
    for i, (op, resultado) in enumerate(ops, 1):
        if i <= 3 or i > len(ops) - 2:
            print(f"   {i:>2}. {describir(op):34s} → {resultado.hex()[:24]}…")
        elif i == 4:
            print(f"   ..  ({len(ops) - 5} operaciones más)")
    raiz_explorador = raiz[::-1].hex()  # Bitcoin muestra los hashes con los bytes al revés
    print(f"   Resultado final = raíz de Merkle que debería tener el bloque {at.height}:\n   {raiz_explorador}")

    print(f"\n4) Lo que dicen del bloque {at.height} dos exploradores públicos independientes:")
    ok, respondieron = True, 0
    for nombre, base in EXPLORADORES.items():
        try:
            h = pedir(f"{base}/block-height/{at.height}")
            b = json.loads(pedir(f"{base}/block/{h}"))
        except Exception as e:  # noqa: BLE001
            print(f"   {nombre:17s} sin respuesta ({e})")
            continue
        fecha = datetime.datetime.fromtimestamp(b["timestamp"], datetime.timezone.utc)
        igual = b["merkle_root"] == raiz_explorador
        respondieron += 1
        ok &= igual
        print(f"   {nombre:17s} raíz {b['merkle_root'][:24]}…  {'COINCIDE' if igual else 'NO COINCIDE'}"
              f"   minado {fecha:%d/%m/%Y %H:%M} UTC")
    if not respondieron:
        print("\nConclusión: no respondió ningún explorador; no se pudo comparar. Probá de nuevo más tarde.")
        return 1
    print("\nConclusión: " + ("el archivo existía, idéntico byte por byte, antes de que se minara ese bloque."
                              if ok else "la verificación NO pasó."))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
