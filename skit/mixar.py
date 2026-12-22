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
    _a = LIN[_k - 1]["t1"] + (0.4 if EP["inserto"].get("corte_seco") else 0.15)
    cards += [_a + EP["inserto"]["troca"] / 30] if EP["inserto"].get("quadros") else [_a + 0.25, _a + 1.3, _a + 2.1]
if EP.get("daltonizar"):   # "vuum" grave quando o quadro vira visão daltônica
    _t = next(l["t1"] + 0.15 for l in LIN if l["n"] == EP["daltonizar"]["desde_linha"])
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "aevalsrc='0.6*sin(2*PI*(520*t-300*t*t))':d=0.6:s=48000", "-af",
                    "afade=t=in:d=0.03,afade=t=out:st=0.2:d=0.4,aecho=0.7:0.4:40:0.3", "audio/sfx_pixel.wav"], check=True)
    PIXEL = _t
elif EP.get("pixelar"):   # estalo digital quando o vídeo pixela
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
fc.append(f"[voz][mud]{''.join(sx)}amix=inputs={2+len(sx)}:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=9,aresample=48000[out]")
subprocess.run(["ffmpeg", "-v", "error", "-y", *inp, "-filter_complex", ";".join(fc), "-map", "[out]", "-t", str(D),
                "-c:a", "pcm_s16le", "out/mix.wav"], check=True)
# 2ª passada: mede o mix e corrige de forma linear pra cair perto de -14 LUFS, pico -1,5 dBTP
_m = subprocess.run(["ffmpeg", "-hide_banner", "-i", "out/mix.wav", "-af", "loudnorm=I=-14:TP=-1.5:LRA=9:print_format=json", "-f", "null", "-"], capture_output=True, text=True).stderr
_j = json.loads(_m[_m.rindex("{"):_m.rindex("}") + 1])
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "out/mix.wav", "-af",
                f"volume={-14 - float(_j['input_i']):.2f}dB,aresample=192000,alimiter=limit=0.80:attack=1:release=60:level=false,aresample=48000",
                "-c:a", "pcm_s16le", "out/mix2.wav"], check=True)
os.replace("out/mix2.wav", "out/mix.wav")
if os.environ.get("SO_AUDIO"):   # prévia de áudio pro Dito ouvir antes do render
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "out/mix.wav", "-b:a", "160k", os.environ["SO_AUDIO"]], check=True); print("ok", os.environ["SO_AUDIO"]); sys.exit()
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "out/video_mudo.mp4", "-i", "out/mix.wav", "-map", "0:v", "-map", "1:a",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-map_metadata", "-1", "-movflags", "+faststart", SAIDA], check=True)
print("ok", SAIDA)
