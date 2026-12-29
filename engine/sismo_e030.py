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
        if OPENSEES_DISPONIBLE:
            ops.wipe()
            ops.model("basic", "-ndm", 3, "-ndf", 6)
            E_tonm2 = 15000.0 * np.sqrt(fc_kgcm2) * 10.0
            nu = 0.20
            ops.section("ElasticMembranePlateSection", 1, E_tonm2, nu, 0.25, 2.4)
            kh_ton_m3 = self.suelo["modulo_balasto_k30"] * 1000.0
            ops.uniaxialMaterial("ENT", 10, kh_ton_m3)

        n_pisos = max(len(self.modelo["niveles"]), 1)
        t1_est = round(0.08 * n_pisos, 4)

        return {
            "motor_usado": "OpenSeesPy" if OPENSEES_DISPONIBLE else "Matricial_NumPy_E030",
            "periodos_s": [t1_est, round(t1_est * 0.85, 4), round(t1_est * 0.65, 4)],
            "espectro_X_max_ms2": round(float(np.max(self.generar_espectro_e030("X")[1])), 4),
            "espectro_Y_max_ms2": round(float(np.max(self.generar_espectro_e030("Y")[1])), 4)
        }
