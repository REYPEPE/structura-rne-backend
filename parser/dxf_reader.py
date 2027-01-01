import ezdxf
from shapely.geometry import Polygon, Point, LineString
import numpy as np

class DXFMultiPlanParser:
    def __init__(self, rutas_archivos: list[str]):
        self.rutas = rutas_archivos
        self.niveles = {}
        self.errores = []

    def procesar_laminas(self) -> dict:
        for ruta in self.rutas:
            try:
                doc = ezdxf.readfile(ruta)
                msp = doc.modelspace()
                self._extraer_plantas_de_archivo(msp, ruta)
            except Exception as e:
                self.errores.append(f"Error al abrir {ruta}: {str(e)}")

        if not self.niveles and not self.errores:
            self.errores.append("No se encontró ninguna polilínea cerrada en la capa 'EST_CONTORNO_NIVEL'.")

        return {
            "estado": "ERROR" if self.errores else "OK",
            "errores": self.errores,
            "niveles": self.niveles
        }

    def _obtener_poligono_cerrado(self, ent, tolerancia_cierre: float = 0.05) -> Polygon | None:
        pts = [(p[0], p[1]) for p in ent.get_points()]
        if len(pts) < 3:
            return None
        es_cerrada = ent.closed
        if not es_cerrada:
            dist = np.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1])
            if dist <= tolerancia_cierre:
                es_cerrada = True
        if not es_cerrada:
            return None
        poly = Polygon(pts)
        if not poly.is_valid:
            poly = poly.buffer(0)
        return poly if (not poly.is_empty and poly.area > 0.005) else None

    def _extraer_plantas_de_archivo(self, msp, nombre_archivo: str):
        contornos = []
        for ent in msp.query('LWPOLYLINE[layer=="EST_CONTORNO_NIVEL"]'):
            poly = self._obtener_poligono_cerrado(ent, tolerancia_cierre=0.10)
            if poly:
                contornos.append(poly)
            else:
                self.errores.append(f"[{nombre_archivo}] Contorno de nivel abierto o inválido en 'EST_CONTORNO_NIVEL'.")

        textos_nivel = []
        for txt in msp.query('TEXT[layer=="EST_CONTORNO_NIVEL"]'):
            textos_nivel.append({
                "texto": txt.dxf.text.strip().upper(),
                "punto": Point(txt.dxf.insert.x, txt.dxf.insert.y)
            })

        puntos_base = []
        for pt in msp.query('POINT[layer=="EST_PUNTO_BASE"]'):
            puntos_base.append(Point(pt.dxf.location.x, pt.dxf.location.y))

        for idx, poly_contorno in enumerate(contornos):
            nombre_nivel = None
            for t in textos_nivel:
                if poly_contorno.contains(t["punto"]):
                    nombre_nivel = t["texto"]
                    break
            if not nombre_nivel:
                self.errores.append(f"[{nombre_archivo}] El contorno #{idx+1} no tiene un TEXT dentro en 'EST_CONTORNO_NIVEL'.")
                continue

            origen = None
            for pb in puntos_base:
                if poly_contorno.contains(pb):
                    origen = (pb.x, pb.y)
                    break
            if not origen:
                self.errores.append(f"[{nombre_archivo}] El nivel '{nombre_nivel}' no tiene un POINT dentro en 'EST_PUNTO_BASE'.")
                continue

            self.niveles[nombre_nivel] = self._extraer_elementos_en_zona(msp, poly_contorno, origen, nombre_nivel)

    def _extraer_elementos_en_zona(self, msp, zona: Polygon, origen: tuple, nivel: str) -> dict:
        ox, oy = origen
        datos = {
            "columnas": [],
            "placas": [],
            "muros_sotano": [],
            "vigas": [],
            "losas": [],
            "losas_macizas": [],
            "vacios": [],
            "escaleras_hueco": []
        }

        def norm_pts(coords):
            return [(round(x - ox, 4), round(y - oy, 4)) for x, y in coords]

        # 1. Columnas (EST_COLUMNAS)
        for ent in msp.query('LWPOLYLINE[layer=="EST_COLUMNAS"]'):
            poly = self._obtener_poligono_cerrado(ent, tolerancia_cierre=0.02)
            if poly and zona.contains(poly.centroid):
                minx, miny, maxx, maxy = poly.bounds
                datos["columnas"].append({
                    "centroide": (round(poly.centroid.x - ox, 4), round(poly.centroid.y - oy, 4)),
                    "dim_x": round(maxx - minx, 3),
                    "dim_y": round(maxy - miny, 3),
                    "area_m2": round(poly.area, 4),
                    "vertices": norm_pts(poly.exterior.coords)
                })

        # 2. Placas / Muros de Corte (EST_PLACAS) - soporta rectángulos, "L" y "U"
        for ent in msp.query('LWPOLYLINE[layer=="EST_PLACAS"]'):
            poly = self._obtener_poligono_cerrado(ent, tolerancia_cierre=0.05)
            if poly and zona.contains(poly.centroid):
                minx, miny, maxx, maxy = poly.bounds
                datos["placas"].append({
                    "centroide": (round(poly.centroid.x - ox, 4), round(poly.centroid.y - oy, 4)),
                    "dim_x": round(maxx - minx, 3),
                    "dim_y": round(maxy - miny, 3),
                    "area_m2": round(poly.area, 4),
                    "vertices": norm_pts(poly.exterior.coords)
                })

        # 3. Muros de Sótano (EST_MUROS_SOTANO)
        for ent in msp.query('LWPOLYLINE[layer=="EST_MUROS_SOTANO"]'):
            poly = self._obtener_poligono_cerrado(ent, tolerancia_cierre=0.05)
            if poly and zona.contains(poly.centroid):
                datos["muros_sotano"].append({
                    "area_m2": round(poly.area, 4),
                    "vertices": norm_pts(poly.exterior.coords)
                })

        # 4. Vigas (EST_VIGAS)
        for ent in msp.query('LINE[layer=="EST_VIGAS"]'):
            p1 = (ent.dxf.start.x, ent.dxf.start.y)
            p2 = (ent.dxf.end.x, ent.dxf.end.y)
            linea = LineString([p1, p2])
            if zona.contains(linea.centroid) and linea.length >= 0.30:
                datos["vigas"].append({
                    "inicio": (round(p1[0] - ox, 4), round(p1[1] - oy, 4)),
                    "fin": (round(p2[0] - ox, 4), round(p2[1] - oy, 4)),
                    "longitud_m": round(linea.length, 3)
                })

        # 5. Losas Aligeradas (EST_LOSAS)
        for ent in msp.query('LWPOLYLINE[layer=="EST_LOSAS"]'):
            poly = self._obtener_poligono_cerrado(ent, tolerancia_cierre=0.05)
            if poly and zona.contains(poly.centroid):
                datos["losas"].append({
                    "area_m2": round(poly.area, 3),
                    "vertices": norm_pts(poly.exterior.coords)
                })

        # 6. Losas Macizas (EST_LOSAS_MACIZAS)
        for ent in msp.query('LWPOLYLINE[layer=="EST_LOSAS_MACIZAS"]'):
            poly = self._obtener_poligono_cerrado(ent, tolerancia_cierre=0.05)
            if poly and zona.contains(poly.centroid):
                datos["losas_macizas"].append({
                    "area_m2": round(poly.area, 3),
                    "vertices": norm_pts(poly.exterior.coords)
                })

        # 7. Vacíos generales (EST_VACIOS)
        for ent in msp.query('LWPOLYLINE[layer=="EST_VACIOS"]'):
            poly = self._obtener_poligono_cerrado(ent, tolerancia_cierre=0.05)
            if poly and zona.contains(poly.centroid):
                datos["vacios"].append({
                    "area_m2": round(poly.area, 3),
                    "vertices": norm_pts(poly.exterior.coords)
                })

        # 8. Huecos de Escalera (EST_ESCALERA_HUECO)
        for ent in msp.query('LWPOLYLINE[layer=="EST_ESCALERA_HUECO"]'):
            poly = self._obtener_poligono_cerrado(ent, tolerancia_cierre=0.05)
            if poly and zona.contains(poly.centroid):
                datos["escaleras_hueco"].append({
                    "area_m2": round(poly.area, 3),
                    "vertices": norm_pts(poly.exterior.coords)
                })

        return datos
