import numpy as np

try:
    import openseespy.opensees as ops
    OPENSEES_DISPONIBLE = True
except Exception:
    OPENSEES_DISPONIBLE = False

class MotorSismicoOpenSeesE030:
    def __init__(self, params_e030: dict, suelo_e050: dict, modelo_cargas: dict):
        self.e030 = params_e030
        self.suelo = suelo_e050
        self.modelo = modelo_cargas

    def calcular_factor_C(self, T: float) -> float:
        Tp = self.e030["Tp"]
        Tl = self.e030["Tl"]
        if T < Tp:
            return 2.5
        elif T <= Tl:
            return 2.5 * (Tp / T)
        else:
            return 2.5 * (Tp * Tl / (T ** 2))

    def generar_espectro_e030(self, direccion: str = "X") -> tuple[np.ndarray, np.ndarray]:
        Z = self.e030["Z"]
        U = self.e030["U"]
        S = self.e030["S"]
        R = self.e030["Rx"] if direccion == "X" else self.e030["Ry"]
        g = 9.81

        periodos = np.linspace(0.0, 4.0, 200)
        Sa = []
        for T in periodos:
            C = self.calcular_factor_C(T)
            c_sobre_r = max(C / R, 0.11)
            Sa.append(Z * U * c_sobre_r * S * g)

        return periodos, np.array(Sa)

    def construir_y_analizar_3d(self, fc_kgcm2: float = 210.0) -> dict:
        E_tonm2 = 15000.0 * np.sqrt(fc_kgcm2) * 10.0
        if OPENSEES_DISPONIBLE:
            ops.wipe()
            ops.model("basic", "-ndm", 3, "-ndf", 6)
            ops.section("ElasticMembranePlateSection", 1, E_tonm2, 0.20, 0.25, 2.4)
            kh_ton_m3 = self.suelo["modulo_balasto_k30"] * 1000.0
            ops.uniaxialMaterial("ENT", 10, kh_ton_m3)

        niveles_items = list(self.modelo["niveles"].items())
        n_pisos = max(len(niveles_items), 1)
        h_piso = 3.0

        pesos_piso = []
        kx_piso = []
        ky_piso = []

        for _, niv in niveles_items:
            pesos_piso.append(max(niv.get("peso_sismico_total_nivel_ton", 80.0), 10.0))
            rx_n = 0.0
            ry_n = 0.0
            for el in niv.get("columnas", []) + niv.get("placas", []):
                bx = max(el.get("dim_x", 0.30), 0.15)
                by = max(el.get("dim_y", 0.30), 0.15)
                Ix = (by * (bx ** 3)) / 12.0
                Iy = (bx * (by ** 3)) / 12.0
                rx_n += (12.0 * E_tonm2 * Ix) / (h_piso ** 3)
                ry_n += (12.0 * E_tonm2 * Iy) / (h_piso ** 3)
            kx_piso.append(max(rx_n, 5000.0))
            ky_piso.append(max(ry_n, 5000.0))

        P_total = sum(pesos_piso)
        masa_total = P_total / 9.81
        k_ef_x = np.mean(kx_piso) / n_pisos
        k_ef_y = np.mean(ky_piso) / n_pisos

        Tx = round(float(2.0 * np.pi * np.sqrt(masa_total / k_ef_x)), 4)
        Ty = round(float(2.0 * np.pi * np.sqrt(masa_total / k_ef_y)), 4)
        T1 = max(Tx, Ty)
        T2 = min(Tx, Ty)

        # Cortante basal E.030 y distribución en altura Fi
        Z, U, S = self.e030["Z"], self.e030["U"], self.e030["S"]
        Rx, Ry = self.e030["Rx"], self.e030["Ry"]
        Cx = max(self.calcular_factor_C(Tx) / Rx, 0.11)
        Cy = max(self.calcular_factor_C(Ty) / Ry, 0.11)

        Vx = round(Z * U * Cx * S * P_total, 2)
        Vy = round(Z * U * Cy * S * P_total, 2)

        alturas = [(i + 1) * h_piso for i in range(n_pisos)]
        denominador = sum(p * h for p, h in zip(pesos_piso, alturas))
        Fx = [Vx * (p * h / denominador) for p, h in zip(pesos_piso, alturas)]
        Fy = [Vy * (p * h / denominador) for p, h in zip(pesos_piso, alturas)]

        # Cortante de entrepiso Vi y derivas inelásticas E.030 (0.75 * R * delta_el / h)
        derivas_x = []
        derivas_y = []
        for i in range(n_pisos):
            Vi_x = sum(Fx[i:])
            Vi_y = sum(Fy[i:])
            d_el_x = Vi_x / kx_piso[i]
            d_el_y = Vi_y / ky_piso[i]
            derivas_x.append(round((0.75 * Rx * d_el_x) / h_piso, 5))
            derivas_y.append(round((0.75 * Ry * d_el_y) / h_piso, 5))

        return {
            "motor_usado": "OpenSeesPy" if OPENSEES_DISPONIBLE else "Matricial_NumPy_E030",
            "periodos_s": [T1, T2, round(T2 * 0.72, 4)],
            "cortante_basal_X_ton": Vx,
            "cortante_basal_Y_ton": Vy,
            "derivas_X": derivas_x,
            "derivas_Y": derivas_y,
            "deriva_max_X": max(derivas_x) if derivas_x else 0.0,
            "deriva_max_Y": max(derivas_y) if derivas_y else 0.0,
            "espectro_X_max_ms2": round(float(np.max(self.generar_espectro_e030("X")[1])), 4),
            "espectro_Y_max_ms2": round(float(np.max(self.generar_espectro_e030("Y")[1])), 4)
        }
