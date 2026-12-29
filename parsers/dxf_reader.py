import ezdxf
from shapely.geometry import Polygon, Point, LineString
from shapely.affinity import translate

class DXFMultiPlanParser:
    def __init__(self, dxf_paths: list[str], tolerancia_snap: float = 0.02):
        self.dxf_paths = dxf_paths
        self.tolerancia_snap = tolerancia_snap
        self.niveles_procesados = {}

    def _extraer_poligonos(self, msp, layer: str) -> list[Polygon]:
        poligonos = []
        for entity in msp.query(f'LWPOLYLINE[layer=="{layer}"]'):
            if entity.closed:
                puntos = [(p[0], p[1]) for p in entity.get_points()]
                if len(puntos) >= 3:
                    poly = Polygon(puntos)
                    if poly.is_valid:
                        poligonos.append(poly)
        return poligonos

    def _extraer_lineas(self, msp, layer: str) -> list[LineString]:
        lineas = []
        for entity in msp.query(f'LINE[layer=="{layer}"]'):
            p1 = (entity.dxf.start.x, entity.dxf.start.y)
            p2 = (entity.dxf.end.x, entity.dxf.end.y)
            lineas.append(LineString([p1, p2]))
        return lineas

    def procesar_laminas(self) -> dict:
        errores_validacion = []
        for path in self.dxf_paths:
            doc = ezdxf.readfile(path)
            msp = doc.modelspace()

            contornos = self._extraer_poligonos(msp, "EST_CONTORNO_NIVEL")
            textos = [
                (Point(e.dxf.insert.x, e.dxf.insert.y), e.dxf.text.strip().upper())
                for e in msp.query('TEXT[layer=="EST_CONTORNO_NIVEL"]')
            ]
            puntos_base = [
                Point(e.dxf.location.x, e.dxf.location.y)
                for e in msp.query('POINT[layer=="EST_PUNTO_BASE"]')
            ]

            columnas = self._extraer_poligonos(msp, "EST_COLUMNAS")
            placas = self._extraer_poligonos(msp, "EST_PLACAS")
            muros_sotano = self._extraer_poligonos(msp, "EST_MUROS_SOTANO")
            losas = self._extraer_poligonos(msp, "EST_LOSAS")
            vacios = self._extraer_poligonos(msp, "EST_VACIOS")
            vigas = self._extraer_lineas(msp, "EST_VIGAS")

            if not contornos:
                errores_validacion.append(f"Falta polilínea cerrada en capa 'EST_CONTORNO_NIVEL' en {path}.")

            for idx, contorno in enumerate(contornos):
                nombre_nivel = f"NIVEL_SIN_NOMBRE_{idx}"
                for pt_txt, txt in textos:
                    if contorno.contains(pt_txt):
                        nombre_nivel = txt
                        break

                pb_nivel = None
                for pb in puntos_base:
                    if contorno.contains(pb):
                        pb_nivel = pb
                        break

                if not pb_nivel:
                    errores_validacion.append(
                        f"ERROR CRÍTICO en {nombre_nivel}: Falta 'EST_PUNTO_BASE' dentro del contorno."
                    )
                    continue

                dx, dy = -pb_nivel.x, -pb_nivel.y

                def filtrar_y_mover_polys(lista_polys):
                    resultado = []
                    for p in lista_polys:
                        if contorno.contains(p.centroid):
                            p_mov = translate(p, xoff=dx, yoff=dy)
                            minx, miny, maxx, maxy = p_mov.bounds
                            resultado.append({
                                "centroide": [round(p_mov.centroid.x, 4), round(p_mov.centroid.y, 4)],
                                "area_m2": round(p_mov.area, 4),
                                "dim_x": round(maxx - minx, 4),
                                "dim_y": round(maxy - miny, 4),
                                "vertices": [[round(x, 4), round(y, 4)] for x, y in p_mov.exterior.coords]
                            })
                    return resultado

                vigas_nivel = []
                for v in vigas:
                    if contorno.contains(v.centroid):
                        v_mov = translate(v, xoff=dx, yoff=dy)
                        coords = list(v_mov.coords)
                        vigas_nivel.append({
                            "inicio": [round(coords[0][0], 4), round(coords[0][1], 4)],
                            "fin": [round(coords[1][0], 4), round(coords[1][1], 4)],
                            "longitud_m": round(v_mov.length, 4)
                        })

                self.niveles_procesados[nombre_nivel] = {
                    "es_sotano": "SOTANO" in nombre_nivel,
                    "columnas": filtrar_y_mover_polys(columnas),
                    "placas": filtrar_y_mover_polys(placas),
                    "muros_sotano": filtrar_y_mover_polys(muros_sotano),
                    "losas": filtrar_y_mover_polys(losas),
                    "vacios": filtrar_y_mover_polys(vacios),
                    "vigas": vigas_nivel
                }

        return {
            "estado": "OK" if not errores_validacion else "ERROR",
            "errores": errores_validacion,
            "niveles": self.niveles_procesados
        }
