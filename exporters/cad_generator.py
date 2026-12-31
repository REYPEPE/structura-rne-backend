import ezdxf

class GeneradorPlanosDXF:
    def __init__(self, ruta_salida: str = "Planos_Estructurales_RNE.dxf"):
        self.doc = ezdxf.new("R2018", setup=True)
        self.doc.header["$INSUNITS"] = 6
        self.msp = self.doc.modelspace()
        self.ruta = ruta_salida
        self._configurar_capas()

    def _configurar_capas(self):
        capas = [
            ("PLN_CIMENTACION", 3),
            ("PLN_COLUMNAS", 1),
            ("PLN_PLACAS", 4),
            ("PLN_MUROS_SOTANO", 6),
            ("PLN_VIGAS", 2),
            ("PLN_LOSA_CONTORNO", 5),
            ("PLN_VIGUETAS_ALIG", 8),
            ("PLN_VACIOS_ASPA", 30),
            ("PLN_CUADROS_TEXTO", 7),
            ("PLN_MARCOS_LAMINA", 9)
        ]
        for nombre, color in capas:
            self.doc.layers.add(name=nombre, color=color)

    def _dibujar_marco_titulo(self, x0: float, y0: float, ancho: float, alto: float, titulo: str):
        pts = [(x0, y0), (x0 + ancho, y0), (x0 + ancho, y0 + alto), (x0, y0 + alto)]
        self.msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "PLN_MARCOS_LAMINA"})
        self.msp.add_text(
            titulo,
            dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.35, "insert": (x0, y0 - 0.65)}
        )

    def generar_juego_planos(self, datos_cimentacion: dict, niveles: dict, info_proyecto: dict):
        nombres_niveles = list(niveles.keys())
        nivel_base = niveles[nombres_niveles[0]]

        xs, ys = [0.0, 7.0], [0.0, 20.0]
        for losa in nivel_base.get("losas", []):
            for vx, vy in losa["vertices"]:
                xs.append(vx)
                ys.append(vy)
        ancho_planta = max(max(xs) - min(xs), 7.0)
        alto_planta = max(max(ys) - min(ys), 15.0)
        paso_x = ancho_planta + 4.5

        # LÁMINA E-01: PLANTA DE CIMENTACIÓN Y MUROS DE SÓTANO
        self._dibujar_planta_base(nivel_base, off_x=0.0, off_y=0.0)
        self._dibujar_detalle_cimentacion(datos_cimentacion, nivel_base, info_proyecto, off_x=0.0, off_y=0.0)
        self._dibujar_marco_titulo(-0.8, -1.2, ancho_planta + 1.6, alto_planta + 2.0, "LAMINA E-01: PLANTA DE CIMENTACION (RNE E.050)")

        # LÁMINA E-02: PLANTAS DE ENCOFRADO DE ALIGERADOS Y VIGAS
        for idx, (nom_niv, dat_niv) in enumerate(niveles.items()):
            ox = (idx + 1) * paso_x
            self._dibujar_planta_base(dat_niv, off_x=ox, off_y=0.0)
            self._dibujar_viguetas_y_vacios(dat_niv, off_x=ox, off_y=0.0)
            self._dibujar_marco_titulo(ox - 0.8, -1.2, ancho_planta + 1.6, alto_planta + 2.0, f"ENCOFRADO: {nom_niv}")

        # LÁMINAS E-03 y E-04: CUADROS DE COLUMNAS, PLACAS Y VIGAS
        y_cuadros = -9.5
        self._dibujar_cuadro_columnas(nivel_base, info_proyecto, x0=0.0, y0=y_cuadros)
        self._dibujar_cuadro_vigas(nivel_base, info_proyecto, x0=12.0, y0=y_cuadros)

        self.doc.saveas(self.ruta)
        return self.ruta

    def _dibujar_planta_base(self, nivel: dict, off_x: float, off_y: float):
        for losa in nivel.get("losas", []):
            pts = [(x + off_x, y + off_y) for x, y in losa["vertices"]]
            self.msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "PLN_LOSA_CONTORNO"})

        cont_viga = 0
        for viga in nivel.get("vigas", []):
            p1 = (viga["inicio"][0] + off_x, viga["inicio"][1] + off_y)
            p2 = (viga["fin"][0] + off_x, viga["fin"][1] + off_y)
            self.msp.add_line(p1, p2, dxfattribs={"layer": "PLN_VIGAS"})
            if viga["longitud_m"] >= 2.0:
                cont_viga += 1
                mx, my = (p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0
                self.msp.add_text(f"V-{cont_viga} (.25x.45)", dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.14, "insert": (mx - 0.4, my + 0.08)})

        for idx_c, col in enumerate(nivel.get("columnas", [])):
            cx, cy = col["centroide"][0] + off_x, col["centroide"][1] + off_y
            dx, dy = col["dim_x"] / 2.0, col["dim_y"] / 2.0
            pts = [(cx - dx, cy - dy), (cx + dx, cy - dy), (cx + dx, cy + dy), (cx - dx, cy + dy)]
            self.msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "PLN_COLUMNAS"})
            self.msp.add_text(f"C-{idx_c+1}", dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.15, "insert": (cx + dx + 0.08, cy)})

        for idx_p, placa in enumerate(nivel.get("placas", [])):
            pts = [(x + off_x, y + off_y) for x, y in placa["vertices"]]
            self.msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "PLN_PLACAS"})
            cx, cy = placa["centroide"][0] + off_x, placa["centroide"][1] + off_y
            self.msp.add_text(f"PL-{idx_p+1}", dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.16, "insert": (cx + 0.15, cy)})

        for muro in nivel.get("muros_sotano", []):
            pts = [(x + off_x, y + off_y) for x, y in muro["vertices"]]
            self.msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "PLN_MUROS_SOTANO"})

    def _dibujar_viguetas_y_vacios(self, nivel: dict, off_x: float, off_y: float):
        for vac in nivel.get("vacios", []):
            pts = [(x + off_x, y + off_y) for x, y in vac["vertices"]]
            self.msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "PLN_VACIOS_ASPA"})
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            self.msp.add_line((min(xs), min(ys)), (max(xs), max(ys)), dxfattribs={"layer": "PLN_VACIOS_ASPA"})
            self.msp.add_line((min(xs), max(ys)), (max(xs), min(ys)), dxfattribs={"layer": "PLN_VACIOS_ASPA"})
            self.msp.add_text("VACIO", dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.14, "insert": ((min(xs)+max(xs))/2 - 0.3, (min(ys)+max(ys))/2)})

        # Viguetas paralelas al lado más corto del paño (@ 0.40m)
        for losa in nivel.get("losas", []):
            xs = [p[0] + off_x for p in losa["vertices"]]
            ys = [p[1] + off_y for p in losa["vertices"]]
            x0, x1 = min(xs), max(xs)
            y0, y1 = min(ys), max(ys)
            dx = x1 - x0
            dy = y1 - y0

            if dx <= dy:
                # Lado más corto en X -> viguetas horizontales (paralelas a X)
                y_curr = y0 + 0.40
                while y_curr < y1 - 0.25:
                    self.msp.add_line((x0 + 0.15, y_curr), (x1 - 0.15, y_curr), dxfattribs={"layer": "PLN_VIGUETAS_ALIG"})
                    y_curr += 0.40
            else:
                # Lado más corto en Y -> viguetas verticales (paralelas a Y)
                x_curr = x0 + 0.40
                while x_curr < x1 - 0.25:
                    self.msp.add_line((x_curr, y0 + 0.15), (x_curr, y1 - 0.15), dxfattribs={"layer": "PLN_VIGUETAS_ALIG"})
                    x_curr += 0.40

    def _dibujar_detalle_cimentacion(self, datos_cim: dict, nivel_base: dict, info: dict, off_x: float, off_y: float):
        sistema = datos_cim["sistema_elegido"]
        if sistema == "ZAPATAS_SUPERFICIALES":
            for zap in datos_cim["elementos"]:
                cx, cy = zap["cx"] + off_x, zap["cy"] + off_y
                bx, by = zap["B"] / 2.0, zap["L"] / 2.0
                pts = [(cx - bx, cy - by), (cx + bx, cy - by), (cx + bx, cy + by), (cx - bx, cy + by)]
                self.msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "PLN_CIMENTACION"})
                self.msp.add_text(f"{zap['id']}: {zap['B']}x{zap['L']}m", dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.16, "insert": (cx - bx, cy - by - 0.28)})
        elif sistema == "PLATEA_DE_CIMENTACION":
            xs, ys = [], []
            for losa in nivel_base.get("losas", []):
                pts = [(x + off_x, y + off_y) for x, y in losa["vertices"]]
                self.msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "PLN_CIMENTACION"})
                for px, py in pts:
                    xs.append(px)
                    ys.append(py)
            if xs and ys:
                borde_ext = [(min(xs)-0.25, min(ys)-0.30), (max(xs)+0.25, min(ys)-0.30), (max(xs)+0.25, max(ys)+0.30), (min(xs)-0.25, max(ys)+0.30)]
                self.msp.add_lwpolyline(borde_ext, close=True, dxfattribs={"layer": "PLN_CIMENTACION"})
            esp = datos_cim.get("espesor_m", 0.50)
            self.msp.add_text(
                f"PLATEA DE CIMENTACION e={esp}m | f'c={info['fc']:.0f} kg/cm2 | Malla Doble Ø1/2\" @0.20m a.s.",
                dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.18, "insert": (off_x + 0.15, off_y - 0.95)}
            )

    def _dibujar_cuadro_columnas(self, nivel_base: dict, info: dict, x0: float, y0: float):
        self.msp.add_text("CUADRO DE COLUMNAS Y PLACAS (RNE E.060)", dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.28, "insert": (x0, y0 + 5.8)})
        encabezado = "TIPO   | SECCION (m)   | CONCRETO    | ACERO LONG.     | ESTRIBOS"
        self.msp.add_text(encabezado, dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.18, "insert": (x0, y0 + 5.2)})
        self.msp.add_line((x0, y0 + 5.0), (x0 + 10.5, y0 + 5.0), dxfattribs={"layer": "PLN_MARCOS_LAMINA"})

        y_fila = y0 + 4.5
        for idx, col in enumerate(nivel_base.get("columnas", [])[:6]):
            linea = f"C-{idx+1:<4} | {col['dim_x']:.2f} x {col['dim_y']:.2f}   | f'c={info['fc']:.0f}    | 8 Ø 5/8\"        | Ø3/8\": 1@.05, 4@.10, r@.20"
            self.msp.add_text(linea, dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.16, "insert": (x0, y_fila)})
            y_fila -= 0.45

        for idx, pl in enumerate(nivel_base.get("placas", [])[:3]):
            linea = f"PL-{idx+1:<3} | {pl['dim_x']:.2f} x {pl['dim_y']:.2f}   | f'c={info['fc']:.0f}    | Malla Ø3/8\"@.20 | Nucleo 6 Ø 5/8\""
            self.msp.add_text(linea, dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.16, "insert": (x0, y_fila)})
            y_fila -= 0.45

Usa el código con precaución.
def _dibujar_cuadro_vigas(self, nivel_base: dict, info: dict, x0: float, y0: float):
self.msp.add_text("CUADRO DE VIGAS (RNE E.060)", dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.28, "insert": (x0, y0 + 5.8)})
encabezado = "VIGA   | LUZ (m) | SECCION     | ACERO SUP.   | ACERO INF.   | ESTRIBOS"
self.msp.add_text(encabezado, dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.18, "insert": (x0, y0 + 5.2)})
self.msp.add_line((x0, y0 + 5.0), (x0 + 11.5, y0 + 5.0), dxfattribs={"layer": "PLN_MARCOS_LAMINA"})
y_fila = y0 + 4.5
vigas_principales = [v for v in nivel_base.get("vigas", []) if v["longitud_m"] >= 2.0]
for idx, v in enumerate(vigas_principales[:8]):
linea = f"V-{idx+1:<4} | {v['longitud_m']:<7.2f} | 0.25 x 0.45 | 3 Ø 5/8"     | 2 Ø 5/8"     | Ø3/8": 1@.05, 5@.10, r@.20"
self.msp.add_text(linea, dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.16, "insert": (x0, y_fila)})
y_fila -= 0.45

*(Nota: Asegúrate de que en `app/main.py` la llamada diga `cad_gen.generar_juego_planos(resultado_cimentacion, modelo_con_cargas["niveles"], info_memoria)` tal como lo guardamos en la versión `1.2.0`).*

<FollowUp>
Pega este **`exporters/cad_generator.py`** actualizado en GitHub, espera 1 minuto a que **Railway** despliegue y descarga de nuevo el **`.dxf`** en **CIVIL ESTRUCT** para ver las viguetas orientadas al lado más corto y la **Platea de Cimentación** completa.
</FollowUp>
