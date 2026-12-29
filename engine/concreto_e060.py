import numpy as np

class DisenadorConcretoE060:
    def __init__(self, fc_kgcm2: float = 210.0, fy_kgcm2: float = 4200.0):
        self.fc = fc_kgcm2
        self.fy = fy_kgcm2
        self.beta1 = 0.85 if fc_kgcm2 <= 280 else max(0.65, 0.85 - 0.05 * ((fc_kgcm2 - 280) / 70.0))

    def disenar_flexion_viga(self, Mu_tonm: float, b_cm: float, h_cm: float, recub_cm: float = 4.0) -> dict:
        d = h_cm - recub_cm - 1.5
        phi = 0.90
        Mu_kgcm = abs(Mu_tonm) * 100000.0

        Rn = Mu_kgcm / (phi * b_cm * (d ** 2))
        termino = 1.0 - (2.0 * Rn) / (0.85 * self.fc)

        if termino <= 0:
            return {"estado": "FALLA_SECCION_INSUFICIENTE", "mensaje": "Aumentar peralte"}

        cuantia_req = (0.85 * self.fc / self.fy) * (1.0 - np.sqrt(termino))
        cuantia_min = max(0.7 * np.sqrt(self.fc) / self.fy, 14.0 / self.fy)
        cuantia_max = 0.75 * (0.85 * self.beta1 * (self.fc / self.fy) * (6000.0 / (6000.0 + self.fy)))

        if cuantia_req > cuantia_max:
            return {"estado": "FALLA_SOBRE_REFORZADA", "mensaje": "Mayor sección requerida"}

        cuantia_diseno = max(cuantia_req, cuantia_min)
        As_cm2 = cuantia_diseno * b_cm * d

        return {
            "estado": "OK",
            "As_requerido_cm2": round(As_cm2, 2),
            "cuantia": round(cuantia_diseno, 5),
            "varillas_sugeridas": self._seleccionar_varillas(As_cm2)
        }

    def disenar_muro_sotano(self, altura_total_m: float, n_sotanos: int, gamma_suelo: float, phi_deg: float, sc_vehicular: float = 0.50) -> dict:
        phi_rad = np.radians(phi_deg)
        K0 = 1.0 - np.sin(phi_rad)
        sigma_h_fondo = K0 * (gamma_suelo * altura_total_m + sc_vehicular)
        sigma_u = 1.7 * sigma_h_fondo

        h_entrepiso = altura_total_m / max(n_sotanos, 1)
        Mu_muro_tonm = (sigma_u * (h_entrepiso ** 2)) / 10.0
        espesor_cm = max(25.0, n_sotanos * 10.0)

        diseno_vertical = self.disenar_flexion_viga(Mu_muro_tonm, b_cm=100.0, h_cm=espesor_cm, recub_cm=4.0)
        As_min_horiz = 0.0020 * 100.0 * espesor_cm

        return {
            "espesor_muro_cm": espesor_cm,
            "empuje_ultimo_fondo_tonm2": round(sigma_u, 2),
            "Mu_max_tonm_m": round(Mu_muro_tonm, 2),
            "acero_vertical_cara_ext": diseno_vertical,
            "acero_horizontal_min_cm2_m": round(As_min_horiz, 2)
        }

    def _seleccionar_varillas(self, As_req: float) -> str:
        diametros = {"1/2\"": 1.29, "5/8\"": 1.99, "3/4\"": 2.84, "1\"": 5.10}
        for nombre, area in diametros.items():
            cantidad = int(np.ceil(As_req / area))
            if 2 <= cantidad <= 6:
                return f"{cantidad} Ø {nombre} ({round(cantidad * area, 2)} cm²)"
        return f"{int(np.ceil(As_req / 5.10))} Ø 1\""
