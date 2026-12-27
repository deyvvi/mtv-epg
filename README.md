# mtv-epg

Generador automático de guías de programación en formato **XMLTV** para **Perú, Argentina, Colombia y Chile**, actualizado cada 5 días mediante GitHub Actions.

## EPGs disponibles

| País | Archivo | URL |
| :--- | :--- | :--- |
| Perú | `PE.xml` | `https://deyvvi.github.io/mtv-epg/PE.xml` |
| Argentina | `AR.xml` | `https://deyvvi.github.io/mtv-epg/AR.xml` |
| Colombia | `CO.xml` | `https://deyvvi.github.io/mtv-epg/CO.xml` |
| Chile | `CL.xml` | `https://deyvvi.github.io/mtv-epg/CL.xml` |

## Uso en listas M3U

Agrega el atributo `url-tvg` en la primera línea de tu lista M3U:

```m3u
#EXTM3U url-tvg="https://deyvvi.github.io/mtv-epg/PE.xml"
```

## Ejecución local

No requiere dependencias externas (solo librería estándar de Python 3.11+):

```bash
# Generar todos los países (PE, AR, CO, CL)
python epg.py

# Generar solo uno o varios países
python epg.py PE AR
```

## Agregar un nuevo país

1. Agrega el archivo `channels/<CODIGO>.json` con la estructura `userChannels`.
2. Añade la entrada del país en el diccionario `COUNTRIES` dentro de `epg.py`.
3. Opcional: agrega su tarjeta en `index.html`.
