from shapely.geometry import Polygon, MultiPoint
from shapely.ops import voronoi_diagram, unary_union

class MetradoCargasE020:
    def __init__(self, json_geometria: dict, params_cargas: dict):
        self.geo = json_geometria
        self.params = params_cargas

    def calcular_areas_tributarias_y_pesos(self) -> dict:
        gamma_concreto = 2.40  # ton/m3
        h_entrepiso = 3.00

        for nombre_nivel, datos in self.geo["niveles"].items():
            if not datos["losas"]:
                datos["peso_sismico_total_nivel_ton"] = 0.0
                continue

            # Unir todas las losas cerradas del nivel y descontar vacíos
            polis_losas = [Polygon(l["vertices"]) for l in datos["losas"] if len(l["vertices"]) >= 3]
            poly_losa = unary_union(polis_losas)
            for vacio in datos["vacios"]:
                if len(vacio["vertices"]) >= 3:
                    poly_losa = poly_losa.difference(Polygon(vacio["vertices"]))

            area_neta_losa_m2 = max(poly_losa.area, 0.0)
            cm_m2 = self.params["peso_losa_tonm2"] + self.params["tabiqueria_tonm2"] + self.params["acabados_tonm2"]
            cv_m2 = self.params["sobrecarga_tonm2"]
            pct_cv = self.params["pct_cv_sismo"]

            # Peso propio estructural (columnas + placas + vigas)
            peso_cols = sum(c["area_m2"] * h_entrepiso * gamma_concreto for c in datos["columnas"])
            peso_placas = sum(p["area_m2"] * h_entrepiso * gamma_concreto for p in datos["placas"])
            peso_vigas = sum(v["longitud_m"] * 0.25 * 0.45 * gamma_concreto for v in datos["vigas"])
            peso_propio_elementos = peso_cols + peso_placas + peso_vigas

            # Carga total de losa en el nivel
            cm_losa_total = (area_neta_losa_m2 * cm_m2) + peso_propio_elementos
            cv_losa_total = area_neta_losa_m2 * cv_m2
            peso_sismico_nivel = cm_losa_total + (pct_cv * cv_losa_total)

            # Reparto proporcional exacto por áreas tributarias Voronoi
            apoyos = []
            mapa_elementos = []
            for idx, col in enumerate(datos["columnas"]):
                apoyos.append(tuple(col["centroide"]))
                mapa_elementos.append(("columna", idx))
            for idx, placa in enumerate(datos["placas"]):
                apoyos.append(tuple(placa["centroide"]))
                mapa_elementos.append(("placa", idx))

            areas_asignadas = [0.0] * len(apoyos)
            if len(apoyos) >= 2:
                multipunto = MultiPoint(apoyos)
                regiones = voronoi_diagram(multipunto, envelope=poly_losa.envelope.buffer(20.0))
                for i, (pt, _) in enumerate(zip(apoyos, mapa_elementos)):
                    p_geom = MultiPoint([pt])
                    for region in regiones.geoms:
                        if region.contains(p_geom) or region.touches(p_geom):
                            inter = region.intersection(poly_losa)
                            areas_asignadas[i] = inter.area if not inter.is_empty else 0.0
                            break

            suma_voronoi = sum(areas_asignadas)
            factor_escala = (area_neta_losa_m2 / suma_voronoi) if suma_voronoi > 0 else (1.0 / max(len(apoyos), 1))

            for i, (tipo, idx) in enumerate(mapa_elementos):
                area_real = (areas_asignadas[i] * factor_escala) if suma_voronoi > 0 else (area_neta_losa_m2 / len(apoyos))
                fraccion = (area_real / area_neta_losa_m2) if area_neta_losa_m2 > 0 else (1.0 / len(apoyos))
                p_cm = cm_losa_total * fraccion
                p_cv = cv_losa_total * fraccion
                p_sismo = p_cm + (pct_cv * p_cv)

                destino = datos["columnas"][idx] if tipo == "columna" else datos["placas"][idx]
                destino["area_tributaria_m2"] = round(area_real, 3)
                destino["carga_muerta_ton"] = round(p_cm, 3)
                destino["carga_viva_ton"] = round(p_cv, 3)
                destino["peso_sismico_nodo_ton"] = round(p_sismo, 3)

            datos["area_neta_losa_m2"] = round(area_neta_losa_m2, 2)
            datos["peso_sismico_total_nivel_ton"] = round(peso_sismico_nivel, 2)

        return self.geo
