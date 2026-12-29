from shapely.geometry import Polygon, MultiPoint
from shapely.ops import voronoi_diagram

class MetradoCargasE020:
    def __init__(self, json_geometria: dict, params_cargas: dict):
        self.geo = json_geometria
        self.params = params_cargas

    def calcular_areas_tributarias_y_pesos(self) -> dict:
        for nombre_nivel, datos in self.geo["niveles"].items():
            if not datos["losas"]:
                datos["peso_sismico_total_nivel_ton"] = 0.0
                continue

            poly_losa = Polygon(datos["losas"][0]["vertices"])
            for vacio in datos["vacios"]:
                poly_losa = poly_losa.difference(Polygon(vacio["vertices"]))

            apoyos = []
            mapa_elementos = []
            for idx, col in enumerate(datos["columnas"]):
                apoyos.append(tuple(col["centroide"]))
                mapa_elementos.append(("columna", idx))

            for idx, placa in enumerate(datos["placas"]):
                apoyos.append(tuple(placa["centroide"]))
                mapa_elementos.append(("placa", idx))

            cm_m2 = self.params["peso_losa_tonm2"] + self.params["tabiqueria_tonm2"] + self.params["acabados_tonm2"]
            cv_m2 = self.params["sobrecarga_tonm2"]
            pct_cv = self.params["pct_cv_sismo"]
            peso_sismico_nivel = 0.0

            if len(apoyos) >= 2:
                multipunto = MultiPoint(apoyos)
                regiones = voronoi_diagram(multipunto, envelope=poly_losa.envelope.buffer(5.0))
                for region in regiones.geoms:
                    area_trib_poly = region.intersection(poly_losa)
                    if area_trib_poly.is_empty:
                        continue
                    area_m2 = area_trib_poly.area
                    for pt, (tipo, idx) in zip(apoyos, mapa_elementos):
                        if region.contains(MultiPoint([pt])):
                            p_cm = area_m2 * cm_m2
                            p_cv = area_m2 * cv_m2
                            p_sismo = p_cm + (pct_cv * p_cv)
                            peso_sismico_nivel += p_sismo
                            destino = datos["columnas"][idx] if tipo == "columna" else datos["placas"][idx]
                            destino["area_tributaria_m2"] = round(area_m2, 3)
                            destino["carga_muerta_ton"] = round(p_cm, 3)
                            destino["carga_viva_ton"] = round(p_cv, 3)
                            destino["peso_sismico_nodo_ton"] = round(p_sismo, 3)
                            break
            elif len(apoyos) == 1:
                area_m2 = poly_losa.area
                p_cm = area_m2 * cm_m2
                p_cv = area_m2 * cv_m2
                peso_sismico_nivel = p_cm + (pct_cv * p_cv)

            datos["peso_sismico_total_nivel_ton"] = round(peso_sismico_nivel, 3)

        return self.geo
