import ezdxf

class GeneradorPlanosDXF:
    def __init__(self, ruta_salida: str = "Plano_Cimentacion_RNE.dxf"):
        self.doc = ezdxf.new("R2018", setup=True)
        self.doc.header["$INSUNITS"] = 6
        self.msp = self.doc.modelspace()
        self.ruta = ruta_salida
        self._configurar_capas()

    def _configurar_capas(self):
        capas = [
            ("PLN_ZAPATAS", 3),
            ("PLN_COLUMNAS", 1),
            ("PLN_PLACAS", 4),
            ("PLN_MUROS_SOTANO", 6),
            ("PLN_VIGAS_CIM", 2),
            ("PLN_LOSA_CONTORNO", 5),
            ("PLN_TEXTOS", 7)
        ]
        for nombre, color in capas:
            self.doc.layers.add(name=nombre, color=color)

    def dibujar_cimentacion(self, datos_cimentacion: dict, nivel_base: dict):
        # 1. Contorno de losa
        for losa in nivel_base.get("losas", []):
            self.msp.add_lwpolyline(losa["vertices"], close=True, dxfattribs={"layer": "PLN_LOSA_CONTORNO"})

        # 2. Vigas / Ejes
        for viga in nivel_base.get("vigas", []):
            self.msp.add_line(viga["inicio"], viga["fin"], dxfattribs={"layer": "PLN_VIGAS_CIM"})

        # 3. Columnas y Placas
        for col in nivel_base.get("columnas", []):
            cx, cy = col["centroide"]
            dx, dy = col["dim_x"] / 2.0, col["dim_y"] / 2.0
            pts = [(cx - dx, cy - dy), (cx + dx, cy - dy), (cx + dx, cy + dy), (cx - dx, cy + dy)]
            self.msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "PLN_COLUMNAS"})

        for placa in nivel_base.get("placas", []):
            self.msp.add_lwpolyline(placa["vertices"], close=True, dxfattribs={"layer": "PLN_PLACAS"})

        for muro in nivel_base.get("muros_sotano", []):
            self.msp.add_lwpolyline(muro["vertices"], close=True, dxfattribs={"layer": "PLN_MUROS_SOTANO"})

        # 4. Zapatas o Platea calculada
        if datos_cimentacion["sistema_elegido"] == "ZAPATAS_SUPERFICIALES":
            for zap in datos_cimentacion["elementos"]:
                cx, cy = zap["cx"], zap["cy"]
                bx, by = zap["B"] / 2.0, zap["L"] / 2.0
                pts = [(cx - bx, cy - by), (cx + bx, cy - by), (cx + bx, cy + by), (cx - bx, cy + by)]
                self.msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "PLN_ZAPATAS"})
                etiqueta = f"{zap['id']} [{zap['tipo']}] {zap['B']}x{zap['L']}m"
                self.msp.add_text(etiqueta, dxfattribs={"layer": "PLN_TEXTOS", "height": 0.16, "insert": (cx - bx, cy - by - 0.28)})

        self.doc.saveas(self.ruta)
        return self.ruta
