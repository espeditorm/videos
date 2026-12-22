# Monta a linha do tempo: junta as falas com pausas, aplica o "som de computador" no PC,
# tira os tempos de cada palavra (Whisper) e grava timeline.json + trilhas por personagem.
import json, re, subprocess, unicodedata, numpy as np, soundfile as sf, librosa
from faster_whisper import WhisperModel

SR = 48000
INTRO, OUTRO = 1.5, 1.9
import os, json as _json
EP = _json.load(open(os.environ.get("EPISODIO", "episodio.json")))   # roteiro do episódio
INTRO = EP.get("intro", INTRO); OUTRO = EP.get("outro", OUTRO)   # episódio com gancho na tela começa a falar quase no 1º quadro
ROTEIRO = [(l["plano"], l["legenda"]) for l in EP["linhas"]]
# pausas curtas entre falas (método do Notion: tira o silêncio de cada fala e junta com respiros curtos)
MESMO, TROCA = 0.18, 0.28          # mesma pessoa continua / outra pessoa responde
PAUSA = {l["n"]: l["pausa_antes"] for l in EP["linhas"] if "pausa_antes" in l}   # respiros especiais antes da fala n

def limpar(a, sr, lead=0.12, tail=0.15, max_pausa=0.28, th=0.025):   # folga maior: não come consoante fraca no começo/fim
    """Corta silêncio do começo/fim (pelo volume) e encurta pausas internas longas."""
    hop = int(sr * 0.01); e = np.array([np.sqrt(np.mean(a[i:i + hop] ** 2)) for i in range(0, len(a) - hop, hop)])
    on = np.where(e > e.max() * th)[0]
    if not len(on): return a
    a = a[max(on[0] * hop - int(lead * sr), 0): min((on[-1] + 1) * hop + int(tail * sr), len(a))]
    e = e[max(on[0] - int(lead * 100), 0): on[-1] + 1 + int(tail * 100)]
    quiet = e < e.max() * th; out, i = [], 0
    while i < len(quiet):
        j = i
        while j < len(quiet) and quiet[j] == quiet[i]: j += 1
        seg = a[i * hop: j * hop]
        if quiet[i] and (j - i) / 100 > max_pausa and 0 < i and j < len(quiet):
            k = int(max_pausa * sr / 2); seg = np.concatenate([seg[:k], seg[-k:]])
        out.append(seg); i = j
    out.append(a[len(quiet) * hop:])
    a = np.concatenate(out); f = int(0.01 * sr); a[:f] *= np.linspace(0, 1, f); a[-f:] *= np.linspace(1, 0, f)   # fade curto, sem estalo
    return a
falas = json.load(open("audio/falas.json"))
w = WhisperModel("small", device="cpu", compute_type="int8")
norm = lambda s: re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFD", s.lower()).encode("ascii", "ignore").decode())

# mesma "sala de estúdio" pras duas vozes: corta grave sobrando e caixa, presença igual,
# expansor suave pra secar o rabo de eco, compressão leve e volume igualado por fala
ESTUDIO = ("highpass=f=85,equalizer=f=450:t=q:w=1.2:g=-2,equalizer=f=3000:t=q:w=1.4:g=1.5,"
           "agate=threshold=0.015:range=0.3:attack=2:release=50:ratio=2,"
           "acompressor=threshold=-20dB:ratio=2.5:attack=6:release=90:makeup=2dB,deesser=i=0.2,"
           "loudnorm=I=-18:TP=-2:LRA=7,aresample=48000")
def estudio(src, dst):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-af", ESTUDIO, dst], check=True)

def efeito_pc(src, dst):  # leve timbre digital: comb curto + bitcrush discreto + brilho
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-af",
        "aresample=48000,highpass=f=110,aecho=0.85:0.5:7:0.22,acrusher=bits=10:mix=0.12:mode=log:aa=1,"
        "equalizer=f=3200:t=q:w=1.2:g=2", dst], check=True)

voz = {"dito": [], "pc": []}; cur = INTRO; linhas = []; prev = None
for f, (shot, legenda) in zip(falas, ROTEIRO):
    n, quem = f["n"], f["quem"]
    src = f"audio/{n:02d}_{quem}.wav"
    if quem == "pc":
        efeito_pc(src, f"audio/{n:02d}_pc_fx.wav"); src = f"audio/{n:02d}_pc_fx.wav"
    estudio(src, f"audio/{n:02d}_{quem}_est.wav"); src = f"audio/{n:02d}_{quem}_est.wav"
    a, _ = librosa.load(src, sr=SR); a = limpar(a, SR)
    gap = PAUSA.get(n, TROCA if quem != prev else MESMO)
    if n > 1: cur += gap
    t0, t1 = cur, cur + len(a) / SR
    # tempos das palavras
    segs, _ = w.transcribe(librosa.resample(a, orig_sr=SR, target_sr=16000), language="pt", word_timestamps=True)
    ww = [(x.word.strip(), x.start, x.end) for s in segs for x in s.words]
    disp = legenda.split()
    if ww and len(ww) == len(disp):
        tempos = [(t0 + s, t0 + e) for _, s, e in ww]
    elif ww:  # contagem diferente (ex.: "2023" x "dois mil..."): alinha as palavras iguais e reparte só os trechos diferentes
        import difflib
        sm = difflib.SequenceMatcher(None, [norm(d) for d in disp], [norm(x[0]) for x in ww], autojunk=False)
        tt = [None] * len(disp)
        for op, i1, i2, j1, j2 in sm.get_opcodes():
            if op == "equal":
                for k in range(i2 - i1): tt[i1 + k] = (ww[j1 + k][1], ww[j1 + k][2])
            else:
                s0 = ww[j1][1] if j1 < len(ww) else (ww[-1][2])
                s1 = ww[j2 - 1][2] if j2 > j1 else s0
                if j2 == j1:   # palavra da legenda sem par na fala: encosta no vizinho
                    s0 = ww[j1 - 1][2] if j1 else ww[0][1]; s1 = ww[j1][1] if j1 < len(ww) else ww[-1][2]
                L = np.cumsum([0] + [len(norm(d)) + 2 for d in disp[i1:i2]]); L = L / L[-1]
                for k in range(i2 - i1): tt[i1 + k] = (s0 + (s1 - s0) * L[k], s0 + (s1 - s0) * L[k + 1])
        tempos = [(t0 + x, t0 + y) for x, y in tt]
    else:  # distribui pelo tamanho das palavras entre o início e o fim da fala
        s0, s1 = 0.0, len(a) / SR
        L = np.cumsum([0] + [len(norm(d)) + 2 for d in disp]); L = L / L[-1]
        tempos = [(t0 + s0 + (s1 - s0) * L[i], t0 + s0 + (s1 - s0) * L[i + 1]) for i in range(len(disp))]
    linhas.append({"n": n, "quem": quem, "shot": shot, "texto": legenda, "t0": round(t0, 3), "t1": round(t1, 3),
                   "palavras": [{"w": d, "t0": round(a_, 3), "t1": round(b_, 3)} for d, (a_, b_) in zip(disp, tempos)]})
    voz[quem].append((t0, a)); cur = t1; prev = quem
    print(f"{n:02d} {quem:4s} {shot:4s} {t0:6.2f}-{t1:6.2f} {legenda}")
FINAL = EP.get("final")   # plano mudo depois da última fala (ex.: poker face do Dito)
if FINAL: cur += FINAL["dur"]
total = cur + OUTRO
for quem, partes in voz.items():
    tr = np.zeros(int(total * SR) + SR, np.float32)
    for t0, a in partes:
        i = int(t0 * SR); tr[i:i + len(a)] += a
    sf.write(f"audio/trilha_{quem}.wav", tr[: int(total * SR)], SR)
json.dump({"dur": round(total, 3), "intro": INTRO, "outro": OUTRO, "linhas": linhas,
           **({"final": {"shot": FINAL["plano"], "t0": round(linhas[-1]["t1"] + 0.3, 3), "t1": round(cur, 3)}} if FINAL else {})},
          open("timeline.json", "w"), ensure_ascii=False, indent=1)
print("total", round(total, 2), "s")
