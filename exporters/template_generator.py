import ezdxf

def generar_plantilla_dxf(ruta_salida: str = "Plantilla_Estructural_RNE.dxf"):
    doc = ezdxf.new("R2018", setup=True)
    doc.header["$INSUNITS"] = 6
    msp = doc.modelspace()

    capas = {
        "EST_CONTORNO_NIVEL": 7,
        "EST_PUNTO_BASE": 1,
        "EST_EJES": 8,
        "EST_COLUMNAS": 3,
        "EST_PLACAS": 4,
        "EST_MUROS_SOTANO": 6,
        "EST_VIGAS": 2,
        "EST_LOSAS": 5,
        "EST_VACIOS": 30
    }

    for nombre, color in capas.items():
        if nombre not in doc.layers:
            doc.layers.add(name=nombre, color=color)

    msp.add_lwpolyline([(0, 0), (15, 0), (15, 20), (0, 20)], close=True, dxfattribs={"layer": "EST_CONTORNO_NIVEL"})
    msp.add_text("SOTANO_1", dxfattribs={"layer": "EST_CONTORNO_NIVEL", "height": 0.4, "insert": (0.5, 19.0)})
    msp.add_point((2.0, 2.0), dxfattribs={"layer": "EST_PUNTO_BASE"})
    msp.add_circle((2.0, 2.0), radius=0.15, dxfattribs={"layer": "EST_PUNTO_BASE"})

    doc.saveas(ruta_salida)
    return ruta_salida
