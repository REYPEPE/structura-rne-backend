import numpy as np

class DisenadorConcretoE060:
    def __init__(self, fc_kgcm2: float = 210.0, fy_kgcm2: float = 4200.0):
        self.fc = fc_kgcm2
        self.fy = fy_kgcm2
        self.Ec_tonm2 = 15000.0 * np.sqrt(fc_kgcm2) * 10.0

    def disenar_muro_sotano(self, altura_total_m: float, n_sotanos: int, gamma_suelo: float, phi_deg: float, sc_vehicular_tonm2: float = 0.50) -> dict:
        if n_sotanos == 0 or altura_total_m <= 0:
            return {"espesor_muro_cm": 0, "empuje_ultimo_fondo_tonm2": 0}

        phi_rad = np.radians(phi_deg)
        K0 = 1.0 - np.sin(phi_rad)
        p_suelo_fondo = K0 * gamma_suelo * altura_total_m
        p_sc_constante = K0 * sc_vehicular_tonm2
        p_ult_fondo = 1.6 * (p_suelo_fondo + p_sc_constante)

        h_entrepiso = altura_total_m / n_sotanos
        Mu_max = (p_ult_fondo * (h_entrepiso ** 2)) / 10.0
        Vu_max = 0.5 * p_ult_fondo * h_entrepiso

        espesor_cm = 25.0
        while espesor_cm <= 60.0:
            d_m = (espesor_cm - 5.0) / 100.0
            phi_Vc_ton = 0.85 * 0.53 * np.sqrt(self.fc) * 1.0 * d_m * 10.0
            if phi_Vc_ton >= Vu_max:
                break
            espesor_cm += 5.0

        return {
            "espesor_muro_cm": espesor_cm,
            "empuje_ultimo_fondo_tonm2": round(p_ult_fondo, 2),
            "Mu_diseno_tonm_m": round(Mu_max, 2),
            "Vu_diseno_ton_m": round(Vu_max, 2)
        }

    def calcular_deflexiones_horizontales(self, nivel: dict, params_cargas: dict) -> list[dict]:
        """Calcula deflexión instantánea y diferida (RNE E.060 Cap. 9.6) para vigas y paños de losa."""
        resultados = []
        cm_m2 = params_cargas.get("peso_losa_tonm2", 0.30) + params_cargas.get("tabiqueria_tonm2", 0.15) + params_cargas.get("acabados_tonm2", 0.10)
        cv_m2 = params_cargas.get("sobrecarga_tonm2", 0.20)
        lambda_diferido = 2.0  # Factor a largo plazo (5 años o más) sin acero en compresión (E.060)

        # 1. Vigas principales y secundarias (EST_VIGAS)
        cont_v = 0
        for v in nivel.get("vigas", []):
            L = v["longitud_m"]
            if L < 2.20:
                continue
            cont_v += 1
            b, h = 0.25, (0.50 if L > 5.0 else 0.45)
            Ig = (b * (h ** 3)) / 12.0
            Ie = 0.55 * Ig  # Inercia efectiva agrietada aproximada E.060
            ancho_trib = 2.20
            w_cm = (cm_m2 * ancho_trib) + (b * h * 2.40)
            w_cv = cv_m2 * ancho_trib

            # Flecha elástica viga continua: delta = (2.5 / 384) * w * L^4 / (E * Ie)
            delta_cm_inst = ((2.5 / 384.0) * w_cm * (L ** 4) / (self.Ec_tonm2 * Ie)) * 100.0
            delta_cv_inst = ((2.5 / 384.0) * w_cv * (L ** 4) / (self.Ec_tonm2 * Ie)) * 100.0
            delta_total = delta_cm_inst + delta_cv_inst + (lambda_diferido * (delta_cm_inst + 0.30 * delta_cv_inst))

            lim_L360 = (L * 100.0) / 360.0
            lim_L480 = (L * 100.0) / 480.0
            cumple = (delta_cv_inst <= lim_L360) and (delta_total <= lim_L480)

            resultados.append({
                "elemento": f"Viga V-{cont_v}",
                "tipo": "VIGA_CONCRETO",
                "luz_m": round(L, 2),
                "seccion": f"{b:.2f}x{h:.2f}m",
                "deflexion_cv_cm": round(delta_cv_inst, 3),
                "deflexion_total_diferida_cm": round(delta_total, 3),
                "limite_L480_cm": round(lim_L480, 3),
                "estado": "CUMPLE" if cumple else "EXCEDE_L480"
            })

        # 2. Paños de Losa Aligerada y Maciza
        for idx_l, losa in enumerate(nivel.get("losas", [])):
            verts = losa["vertices"]
            xs = [p[0] for p in verts]
            ys = [p[1] for p in verts]
            L_corta = min(max(xs) - min(xs), max(ys) - min(ys))
            if L_corta < 1.50:
                continue
            # Inercia equivalente vigueta T de h=0.20m por metro de ancho (Ie ~ 0.00018 m4/m)
            Ie_losa = 0.00018
            delta_cm_l = ((2.5 / 384.0) * cm_m2 * (L_corta ** 4) / (self.Ec_tonm2 * Ie_losa)) * 100.0
            delta_cv_l = ((2.5 / 384.0) * cv_m2 * (L_corta ** 4) / (self.Ec_tonm2 * Ie_losa)) * 100.0
            delta_tot_l = delta_cm_l + delta_cv_l + (lambda_diferido * (delta_cm_l + 0.30 * delta_cv_l))
            lim_480_l = (L_corta * 100.0) / 480.0

            resultados.append({
                "elemento": f"Paño Losa L-{idx_l+1}",
                "tipo": "LOSA_ALIGERADA",
                "luz_m": round(L_corta, 2),
                "seccion": "h=0.20m (@0.40m)",
                "deflexion_cv_cm": round(delta_cv_l, 3),
                "deflexion_total_diferida_cm": round(delta_tot_l, 3),
                "limite_L480_cm": round(lim_480_l, 3),
                "estado": "CUMPLE" if delta_tot_l <= lim_480_l else "EXCEDE_L480"
            })
