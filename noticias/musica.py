"""Base musical propia, sintetizada: no necesita licencias. Se crea una vez en media/pulso-rd.wav."""
import wave
import numpy as np
import motor

NOMBRE, HZ, BPM = 'pulso-rd.wav', motor.HZ, 104


def componer():
    """Ocho compases en re menor: bajo, acordes suaves, pulso agudo y percusión discreta."""
    b = 60 / BPM
    n = int(32 * b * HZ)
    y = np.zeros(n + 2 * HZ)
    azar = np.random.default_rng(3)
    midi = lambda m: 440 * 2 ** ((m - 69) / 12)

    def pon(t, s, v):
        i = int(t * HZ)
        y[i:i + len(s)] += v * s[:len(y) - i]

    def nota(f, d, caida, armonicos=(1, .4, .18), ataque=.01):
        t = np.arange(int(d * HZ)) / HZ
        return sum(a * np.sin(2 * np.pi * f * (k + 1) * t) for k, a in enumerate(armonicos)) * np.minimum(1, t / ataque) * np.exp(-t * caida) * np.minimum(1, (d - t) / .03)
    acordes = [(50, 53, 57), (46, 50, 53), (48, 52, 55), (45, 49, 52)]
    for c in range(8):
        ac, t0 = acordes[c // 2], c * 4 * b
        for m in ac:
            for desafine in (-.06, .06):
                pon(t0, nota(midi(m + 12 + desafine), 4 * b, .25, (1, .3, .1), .25), .05)
        for j in range(8):
            pon(t0 + j * b / 2, nota(midi(ac[0] - 12), b * .46, 5, (1, .5, .2)), .2 if j % 4 == 0 else .12)
            pon(t0 + j * b / 2 + b / 4, nota(midi(ac[j % 3] + 24), .22, 16), .045)
        for j in range(4):
            t = np.arange(int(.25 * HZ)) / HZ
            pon(t0 + j * b, np.sin(2 * np.pi * (46 * t + 4 * (1 - np.exp(-t * 30)))) * np.exp(-t * 14), .34)
            r = azar.normal(0, 1, int(.06 * HZ))
            pon(t0 + j * b + b / 2, np.diff(r, prepend=0) * np.exp(-np.arange(len(r)) / HZ * 70), .05)
    y[:2 * HZ] += y[n:n + 2 * HZ]  # la cola de la última nota entra en la primera: el bucle no salta
    y = y[:n]
    return np.tanh(y / np.abs(y).max() * 1.2) * .8


def asegurar():
    f = motor.MEDIA / NOMBRE
    if not f.exists():
        motor.MEDIA.mkdir(exist_ok=True)
        with wave.open(str(f), 'wb') as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(HZ)
            w.writeframes((componer() * 32767).astype(np.int16).tobytes())
    return NOMBRE
