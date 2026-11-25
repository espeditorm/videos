# Mixagem final: vozes + música baixinha (com ducking) + "plim" nos cards, -14 LUFS. Junta com o vídeo.
import json, subprocess, sys
TL = json.load(open("timeline.json")); D = TL["dur"]
MUS = "assets/musica.wav"   # trilha original (musica.py), gerada com a duração do vídeo
subprocess.run([sys.executable, "musica.py", str(D + 0.5)], check=True)
SFX = "../work/assets/sfx/pino.ogg"
import os
EP = json.load(open(os.environ.get("EPISODIO", "episodio.json")))
CL = [c["linha"] for c in EP.get("cards", [])]
cards = [l["t0"] - 0.05 for l in TL["linhas"] if l["n"] in CL]
LIN = TL["linhas"]
if EP.get("inserto"):   # "plim" quando aparecem ANTES / DEPOIS / redução no inserto (mesmos tempos do render.py)
    _k = next(k for k, l in enumerate(LIN) if l["n"] == EP["inserto"]["antes_da_linha"])
    _a = LIN[_k - 1]["t1"] + 0.15; cards += [_a + 0.25, _a + 1.3, _a + 2.1]
if EP.get("pixelar"):   # estalo digital quando o vídeo pixela
    _t = next(l["t1"] + 0.08 for l in LIN if l["n"] == EP["pixelar"]["desde_linha"])
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anoisesrc=d=0.5:c=pink:a=0.5", "-af",
                    "acrusher=bits=4:samples=40:mix=1,lowpass=f=5000,afade=t=out:st=0.05:d=0.45", "audio/sfx_pixel.wav"], check=True)
    PIXEL = _t
else: PIXEL = None
SAIDA = EP.get("saida", "out/video.mp4")
inp = ["-i", "audio/trilha_dito.wav", "-i", "audio/trilha_pc.wav", "-i", MUS] + sum([["-i", SFX] for _ in cards], []) + (["-i", "audio/sfx_pixel.wav"] if PIXEL else [])
fc = ["[0][1]amix=inputs=2:normalize=0,volume=1.0,asplit=2[voz][sc]",
      f"[2]atrim=0:{D},asetpts=PTS-STARTPTS,volume=0.30,afade=t=in:d=1.0,afade=t=out:st={D-2.2}:d=2.2[mu]",
      "[mu][sc]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=350[mud]"]
sx = []
for i, t in enumerate(cards):
    fc.append(f"[{3+i}]adelay={int(t*1000)}|{int(t*1000)},volume=0.5[s{i}]"); sx.append(f"[s{i}]")
if PIXEL:
    j = 3 + len(cards); fc.append(f"[{j}]adelay={int(PIXEL*1000)}|{int(PIXEL*1000)},volume=0.35[px]"); sx.append("[px]")
fc.append(f"[voz][mud]{''.join(sx)}amix=inputs={2+len(sx)}:normalize=0,loudnorm=I=-14:TP=-1.0:LRA=9,aresample=48000[out]")
subprocess.run(["ffmpeg", "-v", "error", "-y", *inp, "-filter_complex", ";".join(fc), "-map", "[out]", "-t", str(D),
                "-c:a", "pcm_s16le", "out/mix.wav"], check=True)
if os.environ.get("SO_AUDIO"):   # prévia de áudio pro Dito ouvir antes do render
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "out/mix.wav", "-b:a", "160k", os.environ["SO_AUDIO"]], check=True); print("ok", os.environ["SO_AUDIO"]); sys.exit()
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "out/video_mudo.mp4", "-i", "out/mix.wav", "-map", "0:v", "-map", "1:a",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", SAIDA], check=True)
print("ok", SAIDA)
