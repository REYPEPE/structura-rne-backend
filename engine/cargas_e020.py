from shapely.geometry import Polygon, MultiPoint
from shapely.ops import voronoi_diagram, unary_union

class MetradoCargasE020:
    def __init__(self, json_geometria: dict, params_cargas: dict):
        self.geo = json_geometria
        self.params = params_cargas

    def calcular_areas_tributarias_y_pesos(self) -> dict:
        gamma_concreto = 2.40  # ton/m3
        h_p1 = self.params.get("altura_piso1_m", 3.20)
        h_tip = self.params.get("altura_tipico_m", 3.00)

        for idx_niv, (nombre_nivel, datos) in enumerate(self.geo["niveles"].items()):
            polis_alig = [Polygon(l["vertices"]) for l in datos.get("losas", []) if len(l["vertices"]) >= 3]
            polis_mac = [Polygon(l["vertices"]) for l in datos.get("losas_macizas", []) if len(l["vertices"]) >= 3]

            if not polis_alig and not polis_mac:
                datos["peso_sismico_total_nivel_ton"] = 0.0
                continue

            poly_alig = unary_union(polis_alig) if polis_alig else Polygon()
            poly_mac = unary_union(polis_mac) if polis_mac else Polygon()

            # Descontar vacíos y huecos de escalera
            huecos_totales = datos.get("vacios", []) + datos.get("escaleras_hueco", [])
            for h in huecos_totales:
                if len(h["vertices"]) >= 3:
                    p_h = Polygon(h["vertices"])
                    if not poly_alig.is_empty:
                        poly_alig = poly_alig.difference(p_h)
                    if not poly_mac.is_empty:
                        poly_mac = poly_mac.difference(p_h)

            area_alig_m2 = max(poly_alig.area, 0.0) if not poly_alig.is_empty else 0.0
            area_mac_m2 = max(poly_mac.area, 0.0) if not poly_mac.is_empty else 0.0
            area_escalera_m2 = sum(e["area_m2"] for e in datos.get("escaleras_hueco", []))
            area_neta_total_m2 = area_alig_m2 + area_mac_m2

            # Cargas unitarias E.020
            tab_acab = self.params["tabiqueria_tonm2"] + self.params["acabados_tonm2"]
            cm_alig_m2 = self.params["peso_losa_tonm2"] + tab_acab
            cm_mac_m2 = 0.48 + tab_acab  # Losa maciza h=0.20m (2.40 * 0.20)
            cv_m2 = self.params["sobrecarga_tonm2"]
            pct_cv = self.params["pct_cv_sismo"]

            # Altura real del nivel (primer piso vs pisos típicos)
            es_primer_piso = ("PRIMER" in nombre_nivel or "PISO_1" in nombre_nivel or "PISO 1" in nombre_nivel)
            h_nivel = h_p1 if es_primer_piso else h_tip

            # Peso propio de elementos verticales y vigas
            peso_cols = sum(c["area_m2"] * h_nivel * gamma_concreto for c in datos["columnas"])
            peso_placas = sum(p["area_m2"] * h_nivel * gamma_concreto for p in datos["placas"])
            peso_vigas = sum(v["longitud_m"] * 0.25 * 0.45 * gamma_concreto for v in datos["vigas"])
            peso_escalera_cm = area_escalera_m2 * 0.55  # Garganta + pasos + acabados escalera
            peso_escalera_cv = area_escalera_m2 * 0.40  # Sobrecarga escaleras E.020

            cm_total_nivel = (area_alig_m2 * cm_alig_m2) + (area_mac_m2 * cm_mac_m2) + peso_cols + peso_placas + peso_vigas + peso_escalera_cm
            cv_total_nivel = (area_neta_total_m2 * cv_m2) + peso_escalera_cv
            peso_sismico_nivel = cm_total_nivel + (pct_cv * cv_total_nivel)

            # Reparto por áreas tributarias Voronoi
            poly_total_losa = unary_union([p for p in [poly_alig, poly_mac] if not p.is_empty])
            apoyos = []
            mapa_elementos = []
            for idx, col in enumerate(datos["columnas"]):
                apoyos.append(tuple(col["centroide"]))
                mapa_elementos.append(("columna", idx))
            for idx, placa in enumerate(datos["placas"]):
                apoyos.append(tuple(placa["centroide"]))
                mapa_elementos.append(("placa", idx))

            areas_asignadas = [0.0] * len(apoyos)
            if len(apoyos) >= 2 and not poly_total_losa.is_empty:
                multipunto = MultiPoint(apoyos)
                regiones = voronoi_diagram(multipunto, envelope=poly_total_losa.envelope.buffer(25.0))
                for i, (pt, _) in enumerate(zip(apoyos, mapa_elementos)):
                    p_geom = MultiPoint([pt])
                    for region in regiones.geoms:
                        if region.contains(p_geom) or region.touches(p_geom):
                            inter = region.intersection(poly_total_losa)
                            areas_asignadas[i] = inter.area if not inter.is_empty else 0.0
                            break

            suma_voronoi = sum(areas_asignadas)
            for i, (tipo, idx) in enumerate(mapa_elementos):
                fraccion = (areas_asignadas[i] / suma_voronoi) if suma_voronoi > 0 else (1.0 / max(len(apoyos), 1))
                area_real = area_neta_total_m2 * fraccion
                p_cm = cm_total_nivel * fraccion
                p_cv = cv_total_nivel * fraccion
                p_sismo = p_cm + (pct_cv * p_cv)

                destino = datos["columnas"][idx] if tipo == "columna" else datos["placas"][idx]
                destino["area_tributaria_m2"] = round(area_real, 3)
                destino["carga_muerta_ton"] = round(p_cm, 3)
                destino["carga_viva_ton"] = round(p_cv, 3)
                destino["peso_sismico_nodo_ton"] = round(p_sismo, 3)

            datos["area_neta_losa_m2"] = round(area_neta_total_m2, 2)
            datos["area_losa_maciza_m2"] = round(area_mac_m2, 2)
            datos["peso_sismico_total_nivel_ton"] = round(peso_sismico_nivel, 2)

        return self.geo
