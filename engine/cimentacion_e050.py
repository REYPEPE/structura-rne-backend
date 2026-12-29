import numpy as np
from shapely.geometry import box

class DisenadorCimentacionE050:
    def __init__(self, suelo: dict, materiales: dict, area_planta_m2: float):
        self.q_adm_tonm2 = suelo["q_adm_kgcm2"] * 10.0
        self.ks_tonm3 = suelo["modulo_balasto_k30"] * 1000.0
        self.fc = materiales["fc_kgcm2"]
        self.fy = materiales["fy_kgcm2"]
        self.area_planta_m2 = max(area_planta_m2, 10.0)

    def dimensionar_y_clasificar(self, reacciones_apoyos: list[dict]) -> dict:
        zapatas_preliminares = []
        area_total_zapatas = 0.0

        for ap in reacciones_apoyos:
            P_serv = ap["P_servicio_ton"]
            A_req = (P_serv * 1.08) / self.q_adm_tonm2
            lado = max(round(np.sqrt(A_req), 2), 1.00)
            lado = float(np.ceil(lado * 20) / 20.0)

            cx, cy = ap["centroide"]
            poligono_zap = box(cx - lado/2, cy - lado/2, cx + lado/2, cy + lado/2)
            area_total_zapatas += (lado * lado)

            zapatas_preliminares.append({
                "id": ap["id"],
                "P_serv": round(P_serv, 2),
                "Pu": round(ap["Pu_ton"], 2),
                "cx": cx,
                "cy": cy,
                "B": lado,
                "L": lado,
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
        espesor_m = max(0.45, round(0.10 * np.sqrt(q_prom), 2))
        return {
            "sistema_elegido": "PLATEA_DE_CIMENTACION",
            "espesor_m": espesor_m,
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
