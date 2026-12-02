"""Red neuronal pequeña escrita con numpy: sin PyTorch, sin nada que instalar, entrenable en el i5.

Arquitectura (la de fastText con una capa oculta): cada ejemplo es una bolsa de rasgos dispersos
(palabras, trozos de palabra, vecinos…), convertidos en números con un hash. Cada rasgo tiene un
vector aprendido; la media de esos vectores, opcionalmente junto a un vector denso (el «sentido»
de la frase), pasa por una capa oculta ReLU y termina en probabilidades por clase (softmax).
Se entrena con Adam; los vectores de rasgos se actualizan solo en las filas usadas (Adam perezoso),
así que entrenar con miles de frases tarda segundos.
"""
import json
import zlib

import numpy as np

F = np.float32


def rasgo(texto, dim):
    """Índice de un rasgo de texto (hash estable entre ejecuciones)."""
    return zlib.crc32(texto.encode("utf-8")) % dim


class Red:
    def __init__(self, n_clases, dim=1 << 16, emb=48, oculta=96, denso=0, semilla=0):
        rng = np.random.default_rng(semilla)
        self.dim, self.emb, self.denso, self.n_clases = dim, emb, denso, n_clases
        entrada = emb + denso
        self.p = {
            "E": rng.normal(0, 0.1, (dim, emb)).astype(F),
            "W1": (rng.normal(0, 1, (entrada, oculta)) * np.sqrt(2 / entrada)).astype(F),
            "b1": np.zeros(oculta, F),
            "W2": (rng.normal(0, 1, (oculta, n_clases)) * np.sqrt(2 / oculta)).astype(F),
            "b2": np.zeros(n_clases, F),
        }

    # --- cálculo ---------------------------------------------------------------
    def _bolsa(self, lote):
        """Media de los vectores de los rasgos de cada ejemplo."""
        largos = np.array([max(len(r), 1) for r in lote])
        planos = np.concatenate([np.asarray(r, dtype=np.int64) for r in lote]) if any(len(r) for r in lote) \
            else np.zeros(0, np.int64)
        seg = np.repeat(np.arange(len(lote)), [len(r) for r in lote])
        if all(len(r) for r in lote):                   # sumas por segmento: mucho más rápido que add.at
            inicios = np.concatenate([[0], np.cumsum([len(r) for r in lote])[:-1]])
            bolsa = np.add.reduceat(self.p["E"][planos], inicios, axis=0).astype(F)
        else:
            bolsa = np.zeros((len(lote), self.emb), F)
            np.add.at(bolsa, seg, self.p["E"][planos])
        return bolsa / largos[:, None], planos, seg, largos

    def _adelante(self, lote, densos=None, apagar=0.0, rng=None):
        bolsa, planos, seg, largos = self._bolsa(lote)
        x = bolsa if not self.denso else np.hstack([bolsa, densos.astype(F)])
        z1 = x @ self.p["W1"] + self.p["b1"]
        a1 = np.maximum(z1, 0)
        mascara = None
        if apagar and rng is not None:                  # dropout: aprende sin depender de una neurona
            mascara = (rng.random(a1.shape) >= apagar).astype(F) / (1 - apagar)
            a1 = a1 * mascara
        z2 = a1 @ self.p["W2"] + self.p["b2"]
        z2 -= z2.max(1, keepdims=True)
        prob = np.exp(z2)
        prob /= prob.sum(1, keepdims=True)
        return prob, (x, z1, a1, mascara, planos, seg, largos)

    def probabilidades(self, lote, densos=None):
        if not lote:
            return np.zeros((0, self.n_clases), F)
        salida = []
        for i in range(0, len(lote), 512):
            d = densos[i:i + 512] if densos is not None else None
            salida.append(self._adelante(lote[i:i + 512], d)[0])
        return np.vstack(salida)

    # --- aprendizaje -----------------------------------------------------------
    def entrenar(self, lote, y, densos=None, epocas=12, tam=64, ritmo=0.01, apagar=0.2, pesos=None,
                 decaimiento=1e-5, semilla=0, al_epoca=None):
        """lote: lista de listas de índices de rasgos; y: clase de cada ejemplo (enteros)."""
        rng = np.random.default_rng(semilla)
        y = np.asarray(y)
        pesos = np.ones(self.n_clases, F) if pesos is None else np.asarray(pesos, F)
        m = {k: np.zeros_like(v) for k, v in self.p.items()}
        v = {k: np.zeros_like(v) for k, v in self.p.items()}
        paso_e = np.zeros(self.dim, np.int32)           # pasos de Adam por fila de E (perezoso)
        b1, b2, eps = 0.9, 0.999, 1e-8
        t = 0
        for epoca in range(epocas):
            orden = rng.permutation(len(lote))
            for i in range(0, len(orden), tam):
                idx = orden[i:i + tam]
                sub = [lote[j] for j in idx]
                d = densos[idx] if densos is not None else None
                prob, (x, z1, a1, mascara, planos, seg, largos) = self._adelante(sub, d, apagar, rng)
                yy = y[idx]
                w = pesos[yy]
                g2 = prob.copy()
                g2[np.arange(len(idx)), yy] -= 1
                g2 *= (w / w.sum())[:, None]
                grads = {"W2": a1.T @ g2, "b2": g2.sum(0)}
                ga1 = g2 @ self.p["W2"].T
                if mascara is not None:
                    ga1 *= mascara
                gz1 = ga1 * (z1 > 0)
                grads["W1"] = x.T @ gz1
                grads["b1"] = gz1.sum(0)
                gx = gz1 @ self.p["W1"].T
                gbolsa = gx[:, :self.emb] / largos[:, None]
                t += 1
                for k in ("W1", "b1", "W2", "b2"):
                    g = grads[k] + decaimiento * self.p[k]
                    m[k] = b1 * m[k] + (1 - b1) * g
                    v[k] = b2 * v[k] + (1 - b2) * g * g
                    mh = m[k] / (1 - b1 ** t)
                    vh = v[k] / (1 - b2 ** t)
                    self.p[k] -= (ritmo * mh / (np.sqrt(vh) + eps)).astype(F)
                if len(planos):
                    filas, inv = np.unique(planos, return_inverse=True)
                    orden_inv = np.argsort(inv, kind="stable")
                    cortes = np.concatenate([[0], np.flatnonzero(np.diff(inv[orden_inv])) + 1])
                    gE = np.add.reduceat(gbolsa[seg][orden_inv], cortes, axis=0)
                    paso_e[filas] += 1
                    te = paso_e[filas][:, None]
                    m["E"][filas] = b1 * m["E"][filas] + (1 - b1) * gE
                    v["E"][filas] = b2 * v["E"][filas] + (1 - b2) * gE * gE
                    mh = m["E"][filas] / (1 - b1 ** te)
                    vh = v["E"][filas] / (1 - b2 ** te)
                    self.p["E"][filas] -= (ritmo * mh / (np.sqrt(vh) + eps)).astype(F)
            if al_epoca:
                al_epoca(epoca)
        return self

    # --- guardar -----------------------------------------------------------------
    def guardar(self, ruta, **extra):
        meta = {"dim": self.dim, "emb": self.emb, "denso": self.denso, "n_clases": self.n_clases}
        # Los datos extra van como texto JSON, no como objetos de Python: así cargar un .npz nunca
        # ejecuta código (pickle), aunque alguien lo cambie en el disco NTFS, que no guarda permisos.
        np.savez_compressed(ruta, **self.p, **{f"meta_{k}": v for k, v in meta.items()},
                            extra_json=np.array(json.dumps(extra, ensure_ascii=False)))

    @classmethod
    def cargar(cls, ruta):
        """La red y sus datos extra. Un .npz del formato antiguo (con pickle) da ValueError: quien
        llama la vuelve a entrenar."""
        with np.load(ruta, allow_pickle=False) as z:
            if "extra_json" not in z.files:
                raise ValueError(f"{ruta}: formato antiguo, hay que reentrenar")
            r = cls.__new__(cls)
            r.dim, r.emb, r.denso, r.n_clases = (int(z[f"meta_{k}"]) for k in ("dim", "emb", "denso", "n_clases"))
            r.p = {k: z[k] for k in ("E", "W1", "b1", "W2", "b2")}
            extra = json.loads(str(z["extra_json"]))
        return r, extra
