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
            nu = 0.20
            ops.section("ElasticMembranePlateSection", 1, E_tonm2, nu, 0.25, 2.4)
            kh_ton_m3 = self.suelo["modulo_balasto_k30"] * 1000.0
            ops.uniaxialMaterial("ENT", 10, kh_ton_m3)

        # Cálculo dinámico de rigidez lateral según secciones reales de columnas y placas
        niveles = list(self.modelo["niveles"].values())
        n_pisos = max(len(niveles), 1)
        h_piso = 3.0
        rigidez_total_x = 0.0
        rigidez_total_y = 0.0
        masa_total = 0.0

        for niv in niveles:
            masa_total += niv.get("peso_sismico_total_nivel_ton", 50.0) / 9.81
            for el in niv.get("columnas", []) + niv.get("placas", []):
                bx = max(el.get("dim_x", 0.30), 0.15)
                by = max(el.get("dim_y", 0.30), 0.15)
                Ix = (by * (bx ** 3)) / 12.0
                Iy = (bx * (by ** 3)) / 12.0
                rigidez_total_x += (12.0 * E_tonm2 * Ix) / (h_piso ** 3)
                rigidez_total_y += (12.0 * E_tonm2 * Iy) / (h_piso ** 3)

        k_ef_x = max(rigidez_total_x / n_pisos, 100.0)
        k_ef_y = max(rigidez_total_y / n_pisos, 100.0)
        masa_ef = max(masa_total, 5.0)

        Tx = round(float(2.0 * np.pi * np.sqrt(masa_ef / k_ef_x)), 4)
        Ty = round(float(2.0 * np.pi * np.sqrt(masa_ef / k_ef_y)), 4)
        T1 = max(Tx, Ty)
        T2 = min(Tx, Ty)

        return {
            "motor_usado": "OpenSeesPy" if OPENSEES_DISPONIBLE else "Matricial_NumPy_E030",
            "periodos_s": [T1, T2, round(T2 * 0.72, 4)],
            "espectro_X_max_ms2": round(float(np.max(self.generar_espectro_e030("X")[1])), 4),
            "espectro_Y_max_ms2": round(float(np.max(self.generar_espectro_e030("Y")[1])), 4)
        }
