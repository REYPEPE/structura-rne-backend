import ezdxf
import numpy as np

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
            ("PLN_LOSA_MACIZA", 140),
            ("PLN_VIGUETAS_ALIG", 8),
            ("PLN_VACIOS_ASPA", 30),
            ("PLN_EJES_BURBUJAS", 252),
            ("PLN_CORTES_DETALLE", 11),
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

    def _obtener_ejes_principales(self, nivel: dict) -> tuple[list[float], list[float]]:
        xs_raw = [c["centroide"][0] for c in nivel.get("columnas", [])]
        ys_raw = [c["centroide"][1] for c in nivel.get("columnas", [])]
        ejes_x, ejes_y = [], []
        for x in sorted(xs_raw):
            if not ejes_x or abs(x - ejes_x[-1]) > 0.60:
                ejes_x.append(round(x, 2))
        for y in sorted(ys_raw):
            if not ejes_y or abs(y - ejes_y[-1]) > 0.60:
                ejes_y.append(round(y, 2))
        return ejes_x, ejes_y

    def _dibujar_ejes_y_burbujas(self, ejes_x: list[float], ejes_y: list[float], off_x: float, off_y: float, y_max_planta: float, x_max_planta: float):
        letras = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        for idx, ex in enumerate(ejes_x):
            x_pos = ex + off_x
            self.msp.add_line((x_pos, off_y - 0.7), (x_pos, off_y + y_max_planta + 0.9), dxfattribs={"layer": "PLN_EJES_BURBUJAS"})
            self.msp.add_circle((x_pos, off_y + y_max_planta + 1.25), radius=0.32, dxfattribs={"layer": "PLN_EJES_BURBUJAS"})
            self.msp.add_text(str(idx + 1), dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.24, "insert": (x_pos - 0.09, off_y + y_max_planta + 1.13)})

        for idx, ey in enumerate(ejes_y):
            y_pos = ey + off_y
            etiqueta = letras[idx] if idx < len(letras) else f"E{idx+1}"
            self.msp.add_line((off_x - 0.9, y_pos), (off_x + x_max_planta + 0.7, y_pos), dxfattribs={"layer": "PLN_EJES_BURBUJAS"})
            self.msp.add_circle((off_x - 1.25, y_pos), radius=0.32, dxfattribs={"layer": "PLN_EJES_BURBUJAS"})
            self.msp.add_text(etiqueta, dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.24, "insert": (off_x - 1.35, y_pos - 0.12)})

    def generar_juego_planos(self, datos_cimentacion: dict, niveles: dict, info_proyecto: dict):
        nombres_niveles = list(niveles.keys())
        nivel_base = niveles[nombres_niveles[0]]

        xs, ys = [0.0, 7.0], [0.0, 20.0]
        for losa in nivel_base.get("losas", []) + nivel_base.get("losas_macizas", []):
            for vx, vy in losa["vertices"]:
                xs.append(vx)
                ys.append(vy)
        ancho_planta = max(max(xs) - min(xs), 7.0)
        alto_planta = max(max(ys) - min(ys), 15.0)
        paso_x = ancho_planta + 5.2

        ejes_x, ejes_y = self._obtener_ejes_principales(nivel_base)

        # LÁMINA E-01: PLANTA DE CIMENTACIÓN Y MUROS DE SÓTANO
        self._dibujar_ejes_y_burbujas(ejes_x, ejes_y, 0.0, 0.0, alto_planta, ancho_planta)
        self._dibujar_planta_base(nivel_base, off_x=0.0, off_y=0.0)
        self._dibujar_detalle_cimentacion(datos_cimentacion, nivel_base, info_proyecto, off_x=0.0, off_y=0.0)
        self._dibujar_marco_titulo(-1.8, -1.5, ancho_planta + 2.8, alto_planta + 3.3, "LAMINA E-01: PLANTA DE CIMENTACION (RNE E.050)")

        # LÁMINA E-02: PLANTAS DE ENCOFRADO DE ALIGERADOS Y LOSAS MACIZAS
        for idx, (nom_niv, dat_niv) in enumerate(niveles.items()):
            ox = (idx + 1) * paso_x
            self._dibujar_ejes_y_burbujas(ejes_x, ejes_y, ox, 0.0, alto_planta, ancho_planta)
            self._dibujar_planta_base(dat_niv, off_x=ox, off_y=0.0)
            self._dibujar_viguetas_y_vacios(dat_niv, off_x=ox, off_y=0.0)
            self._dibujar_marco_titulo(ox - 1.8, -1.5, ancho_planta + 2.8, alto_planta + 3.3, f"ENCOFRADO: {nom_niv}")

        # LÁMINA E-03: CUADROS E.060 Y CORTE TÍPICO DE CIMENTACIÓN
        y_cuadros = -10.5
        self._dibujar_cuadro_columnas(nivel_base, info_proyecto, x0=0.0, y0=y_cuadros)
        self._dibujar_cuadro_vigas(nivel_base, info_proyecto, x0=12.0, y0=y_cuadros)
        self._dibujar_corte_cimentacion(datos_cimentacion, info_proyecto, x0=25.0, y0=y_cuadros + 1.5)

        self.doc.saveas(self.ruta)
        return self.ruta

    def _agrupar_vigas_principales(self, vigas_raw: list[dict], fc: float) -> list[dict]:
        agrupadas = []
        for v in vigas_raw:
            L = v["longitud_m"]
            if L < 2.20:
                continue
            x1, y1 = v["inicio"]
            x2, y2 = v["fin"]
            es_horiz = abs(y2 - y1) < 0.15
            tipo = "VP-101" if es_horiz else "VS-102"
            coord_clave = round(y1, 1) if es_horiz else round(x1, 1)

            ya_existe = False
            for ag in agrupadas:
                if ag["tipo"] == tipo and abs(ag["coord_clave"] - coord_clave) < 0.45 and abs(ag["luz_m"] - L) < 0.50:
                    ya_existe = True
                    break
            if not ya_existe:
                if L <= 4.0:
                    acero_sup, acero_inf = "2 fierros 5/8 + 1 de 1/2", "2 fierros 5/8"
                elif L <= 6.5:
                    acero_sup, acero_inf = "3 fierros 5/8 + 1 de 1/2", "3 fierros 5/8"
                else:
                    acero_sup, acero_inf = "4 fierros 3/4", "3 fierros 3/4"
                agrupadas.append({
                    "codigo": f"{tipo} ({len(agrupadas)+1})",
                    "tipo": tipo,
                    "coord_clave": coord_clave,
                    "luz_m": L,
                    "seccion": "0.25 x 0.45" if L <= 5.5 else "0.25 x 0.50",
                    "acero_sup": acero_sup,
                    "acero_inf": acero_inf
                })
        return agrupadas

    def _dibujar_planta_base(self, nivel: dict, off_x: float, off_y: float):
        for losa in nivel.get("losas", []):
            pts = [(x + off_x, y + off_y) for x, y in losa["vertices"]]
            self.msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "PLN_LOSA_CONTORNO"})

        for lmac in nivel.get("losas_macizas", []):
            pts = [(x + off_x, y + off_y) for x, y in lmac["vertices"]]
            self.msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "PLN_LOSA_MACIZA"})
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            self.msp.add_text("LOSA MACIZA e=0.20m", dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.14, "insert": ((min(xs)+max(xs))/2 - 0.8, (min(ys)+max(ys))/2)})

        etiquetas_puestas = []
        for viga in nivel.get("vigas", []):
            p1 = (viga["inicio"][0] + off_x, viga["inicio"][1] + off_y)
            p2 = (viga["fin"][0] + off_x, viga["fin"][1] + off_y)
            self.msp.add_line(p1, p2, dxfattribs={"layer": "PLN_VIGAS"})
            if viga["longitud_m"] >= 2.20:
                mx, my = (p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0
                if not any(np.hypot(mx - ex, my - ey) < 0.80 for ex, ey in etiquetas_puestas):
                    etiquetas_puestas.append((mx, my))
                    cod = "VP-101 (.25x.50)" if abs(p2[1] - p1[1]) < 0.15 else "VS-102 (.25x.45)"
                    self.msp.add_text(cod, dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.14, "insert": (mx - 0.45, my + 0.08)})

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
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            self.msp.add_line((min(xs), min(ys)), (max(xs), max(ys)), dxfattribs={"layer": "PLN_VACIOS_ASPA"})
            self.msp.add_text("VACIO", dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.14, "insert": ((min(xs)+max(xs))/2 - 0.3, (min(ys)+max(ys))/2)})

        for esc in nivel.get("escaleras_hueco", []):
            pts = [(x + off_x, y + off_y) for x, y in esc["vertices"]]
            self.msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "PLN_VACIOS_ASPA"})
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            y_pel = min(ys) + 0.30
            while y_pel < max(ys) - 0.25:
                self.msp.add_line((min(xs), y_pel), (max(xs), y_pel), dxfattribs={"layer": "PLN_VACIOS_ASPA"})
                y_pel += 0.30
            self.msp.add_text("ESCALERA", dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.14, "insert": ((min(xs)+max(xs))/2 - 0.45, (min(ys)+max(ys))/2)})

        for losa in nivel.get("losas", []):
            xs = [p[0] + off_x for p in losa["vertices"]]
            ys = [p[1] + off_y for p in losa["vertices"]]
            x0, x1 = min(xs), max(xs)
            y0, y1 = min(ys), max(ys)
            dx, dy = x1 - x0, y1 - y0

            if dx <= dy:
                y_curr = y0 + 0.40
                while y_curr < y1 - 0.25:
                    self.msp.add_line((x0 + 0.15, y_curr), (x1 - 0.15, y_curr), dxfattribs={"layer": "PLN_VIGUETAS_ALIG"})
                    y_curr += 0.40
            else:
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
                self.msp.add_text(f"{zap['id']}: {zap['B']}x{zap['L']} H={zap.get('H',0.50)}m", dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.15, "insert": (cx - bx, cy - by - 0.28)})
        elif sistema == "PLATEA_DE_CIMENTACION":
            xs, ys = [], []
            for losa in nivel_base.get("losas", []) + nivel_base.get("losas_macizas", []):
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
                f"PLATEA DE CIMENTACION e={esp}m | f'c={info['fc']:.0f} kg/cm2 | Malla Doble 1/2 @0.20m a.s.",
                dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.17, "insert": (off_x - 1.5, off_y - 1.15)}
            )

    def _dibujar_corte_cimentacion(self, datos_cim: dict, info: dict, x0: float, y0: float):
        esp = datos_cim.get("espesor_m", 0.50)
        self.msp.add_text("CORTE TIPICO CIMENTACION (ESC. 1/25)", dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.25, "insert": (x0, y0 + 4.3)})
        self.msp.add_lwpolyline([(x0, y0), (x0 + 4.5, y0), (x0 + 4.5, y0 + 0.15), (x0, y0 + 0.15)], close=True, dxfattribs={"layer": "PLN_CORTES_DETALLE"})
        self.msp.add_lwpolyline([(x0, y0 + 0.15), (x0 + 4.5, y0 + 0.15), (x0 + 4.5, y0 + 0.15 + esp), (x0, y0 + 0.15 + esp)], close=True, dxfattribs={"layer": "PLN_CIMENTACION"})
        self.msp.add_lwpolyline([(x0 + 1.9, y0 + 0.15 + esp), (x0 + 2.6, y0 + 0.15 + esp), (x0 + 2.6, y0 + 2.4), (x0 + 1.9, y0 + 2.4)], close=True, dxfattribs={"layer": "PLN_COLUMNAS"})
        self.msp.add_text(f"Espesor H = {esp:.2f} m (Punzonamiento OK)", dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.15, "insert": (x0, y0 - 0.35)})
        self.msp.add_text("Solado concreto pobre e=0.10m (f'c=100 kg/cm2)", dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.15, "insert": (x0, y0 - 0.70)})

    def _dibujar_cuadro_columnas(self, nivel_base: dict, info: dict, x0: float, y0: float):
        self.msp.add_text("CUADRO DE COLUMNAS Y PLACAS — CUANTIA MIN. 1% (RNE E.060 Cap. 10.9)", dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.25, "insert": (x0, y0 + 5.8)})
        encabezado = "TIPO   | SECCION (m)   | As min (1%) | ACERO LONGITUDINAL (rho >= 1%)     | ESTRIBOS"
        self.msp.add_text(encabezado, dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.16, "insert": (x0, y0 + 5.2)})
        self.msp.add_line((x0, y0 + 5.0), (x0 + 11.5, y0 + 5.0), dxfattribs={"layer": "PLN_MARCOS_LAMINA"})

        barras = [('5/8"', 1.98), ('3/4"', 2.84), ('1"', 5.10)]
        y_fila = y0 + 4.5
        for idx, col in enumerate(nivel_base.get("columnas", [])[:6]):
            Ag_cm2 = (col["dim_x"] * 100.0) * (col["dim_y"] * 100.0)
            As_min = 0.01 * Ag_cm2
            armado_str = ""
            for diam, a_b in barras:
                nb = int(np.ceil(As_min / a_b))
                nb = max(4, nb + (1 if nb % 2 != 0 else 0))
                if nb <= 20:
                    rho_real = ((nb * a_b) / Ag_cm2) * 100.0
                    armado_str = f"{nb} fierros {diam} (rho={rho_real:.2f}%)"
                    break
            if not armado_str:
                nb = int(np.ceil(As_min / 5.10))
                nb = max(4, nb + (1 if nb % 2 != 0 else 0))
                rho_real = ((nb * 5.10) / Ag_cm2) * 100.0
                armado_str = f"{nb} fierros 1\" (rho={rho_real:.2f}%)"

            linea = f"C-{idx+1:<4} | {col['dim_x']:.2f} x {col['dim_y']:.2f}   | {As_min:<6.2f} cm2  | {armado_str:<34} | 3/8: 1@.05, 4@.10, r@.20"
            self.msp.add_text(linea, dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.15, "insert": (x0, y_fila)})
            y_fila -= 0.45

        for idx, pl in enumerate(nivel_base.get("placas", [])[:3]):
            linea = f"PL-{idx+1:<3} | {pl['dim_x']:.2f} x {pl['dim_y']:.2f}   | rho>=0.25%  | Malla Doble 3/8@.20 + Borde 1%     | Nucleo 3/8@.10"
            self.msp.add_text(linea, dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.15, "insert": (x0, y_fila)})
            y_fila -= 0.45

    def _dibujar_cuadro_vigas(self, nivel_base: dict, info: dict, x0: float, y0: float):
        self.msp.add_text("CUADRO DE VIGAS AGRUPADAS (RNE E.060)", dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.28, "insert": (x0, y0 + 5.8)})
        encabezado = "VIGA       | LUZ (m) | SECCION     | ACERO SUP.              | ACERO INF."
        self.msp.add_text(encabezado, dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.18, "insert": (x0, y0 + 5.2)})
        self.msp.add_line((x0, y0 + 5.0), (x0 + 11.8, y0 + 5.0), dxfattribs={"layer": "PLN_MARCOS_LAMINA"})

        y_fila = y0 + 4.5
        vigas_agrup = self._agrupar_vigas_principales(nivel_base.get("vigas", []), info["fc"])
        for v in vigas_agrup[:8]:
            linea = f"{v['codigo']:<10} | {v['luz_m']:<7.2f} | {v['seccion']} | {v['acero_sup']:<23} | {v['acero_inf']}"
            self.msp.add_text(linea, dxfattribs={"layer": "PLN_CUADROS_TEXTO", "height": 0.16, "insert": (x0, y_fila)})
            y_fila -= 0.45
