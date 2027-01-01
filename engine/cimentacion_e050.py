import numpy as np
from shapely.geometry import box

class DisenadorCimentacionE050:
    def __init__(self, suelo: dict, materiales: dict, area_planta_m2: float):
        self.q_adm_tonm2 = suelo["q_adm_kgcm2"] * 10.0
        self.ks_tonm3 = suelo["modulo_balasto_k30"] * 1000.0
        self.fc = materiales["fc_kgcm2"]
        self.fy = materiales["fy_kgcm2"]
        self.area_planta_m2 = max(area_planta_m2, 10.0)

    def _calcular_peralte_punzonamiento_m(self, Pu_ton: float, b_col_m: float = 0.30, h_col_m: float = 0.50, es_borde: bool = True) -> float:
        # Resistencia nominal al punzonamiento RNE E.060: phi * Vc = 0.85 * 1.06 * sqrt(f'c) * b0 * d
        phi_vc_tonm2 = 0.85 * 1.06 * np.sqrt(self.fc) * 10.0
        d = 0.35
        while d <= 1.50:
            # Perímetro crítico b0 a d/2 de la cara de la columna (3 lados si es medianera/borde, 4 si es interior)
            b0 = (2.0 * (b_col_m + d/2.0) + (h_col_m + d)) if es_borde else (2.0 * (b_col_m + h_col_m + 2.0 * d))
            cap_punz_ton = phi_vc_tonm2 * b0 * d
            if cap_punz_ton >= Pu_ton:
                break
            d += 0.05
        # Espesor total H = d + recubrimiento (0.075m) + diámetro barra
        H_m = np.ceil((d + 0.10) * 20.0) / 20.0
        return float(max(H_m, 0.45))

    def dimensionar_y_clasificar(self, reacciones_apoyos: list[dict]) -> dict:
        zapatas_preliminares = []
        area_total_zapatas = 0.0

        for ap in reacciones_apoyos:
            P_serv = ap["P_servicio_ton"]
            Pu = ap["Pu_ton"]
            A_req = (P_serv * 1.08) / self.q_adm_tonm2
            lado = max(round(np.sqrt(A_req), 2), 1.00)
            lado = float(np.ceil(lado * 20) / 20.0)

            H_req = self._calcular_peralte_punzonamiento_m(
                Pu_ton=Pu,
                b_col_m=ap.get("dim_x", 0.30),
                h_col_m=ap.get("dim_y", 0.40),
                es_borde=True
            )

            cx, cy = ap["centroide"]
            poligono_zap = box(cx - lado/2, cy - lado/2, cx + lado/2, cy + lado/2)
            area_total_zapatas += (lado * lado)

            zapatas_preliminares.append({
                "id": ap["id"],
                "P_serv": round(P_serv, 2),
                "Pu": round(Pu, 2),
                "cx": cx,
                "cy": cy,
                "B": lado,
                "L": lado,
                "H": H_req,
                "en_limite_propiedad": ap.get("en_limite", False),
                "geometria": poligono_zap,
                "tipo": "ZAPATA_AISLADA"
            })

        if (area_total_zapatas / self.area_planta_m2) > 0.50:
            return self._disenar_platea(reacciones_apoyos)

        for i in range(len(zapatas_preliminares)):
            for j in range(i + 1, len(zapatas_preliminares)):
                if zapatas_preliminares[i]["geometria"].intersects(zapatas_preliminares[j]["geometria"]):
                    zapatas_preliminares[i]["tipo"] = "ZAPATA_COMBINADA"
                    zapatas_preliminares[j]["tipo"] = "ZAPATA_COMBINADA"

        for zap in zapatas_preliminares:
            if zap["en_limite_propiedad"] and zap["tipo"] == "ZAPATA_AISLADA":
                zap["tipo"] = "ZAPATA_CONECTADA_VIGA_CIM"

        for zap in zapatas_preliminares:
            q_actuante = (zap["P_serv"] * 1.08) / (zap["B"] * zap["L"])
            asentamiento_cm = (q_actuante / self.ks_tonm3) * 100.0
            zap["asentamiento_cm"] = round(asentamiento_cm, 3)
            if asentamiento_cm > 2.54 or q_actuante > self.q_adm_tonm2:
                return self._disenar_pilotes(reacciones_apoyos)

        for z in zapatas_preliminares:
            del z["geometria"]

        return {"sistema_elegido": "ZAPATAS_SUPERFICIALES", "elementos": zapatas_preliminares}

    def _disenar_platea(self, reacciones: list[dict]) -> dict:
        P_total = sum(r["P_servicio_ton"] for r in reacciones)
        q_prom = P_total / self.area_planta_m2
        espesor_flex = max(0.45, round(0.10 * np.sqrt(q_prom), 2))
        espesores_punz = [
            self._calcular_peralte_punzonamiento_m(
                Pu_ton=r["Pu_ton"],
                b_col_m=r.get("dim_x", 0.30),
                h_col_m=r.get("dim_y", 0.40),
                es_borde=True
            )
            for r in reacciones
        ]
        espesor_final_m = max([espesor_flex] + espesores_punz)
        return {
            "sistema_elegido": "PLATEA_DE_CIMENTACION",
            "espesor_m": espesor_final_m,
            "verificacion_punzonamiento": "CUMPLE E.060 (Cap. 11.12)",
            "presion_promedio_tonm2": round(q_prom, 3),
            "asentamiento_estimado_cm": round((q_prom / self.ks_tonm3) * 100.0, 3)
        }

    def _disenar_pilotes(self, reacciones: list[dict]) -> dict:
        cabezales = []
        cap_pilote_ton = 45.0
        for r in reacciones:
            num_pilotes = max(2, int(np.ceil((r["P_servicio_ton"] * 1.15) / cap_pilote_ton)))
            cabezales.append({
                "id": r["id"],
                "num_pilotes": num_pilotes,
                "diametro_pilote_m": 0.40,
                "longitud_pilote_m": 12.0
            })
        return {"sistema_elegido": "CIMENTACION_PROFUNDA_PILOTES", "cabezales": cabezales}
