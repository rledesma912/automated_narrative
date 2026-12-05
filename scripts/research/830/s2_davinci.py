"""Spec-830 S2: el intro como línea de tiempo para DaVinci (gratis, Linux): tomas DNxHR + PCM y un FCPXML."""
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import quoteattr

S = Path(__file__).parent / "salidas/s0v"
D = Path(sys.argv[1]).resolve()
SEM = sys.argv[2]
D.mkdir(parents=True, exist_ok=True)
PLANOS = ["medio", "cerca", "lado", "cerca", "medio"]
FPS = 24


def dura(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)], capture_output=True, text=True, check=True).stdout)


assets, spine, pos = [], [], 0
for i, plano in enumerate(PLANOS, 1):
    voz = S / f"voz_{i}.wav"
    n = round(dura(voz) * FPS)
    mov = D / f"toma_{i}_{plano}.mov"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", S / f"toma_{i}_s{SEM}.mp4", "-i", voz, "-map", "0:v", "-map", "1:a",
         "-vf", "scale=-2:1080:flags=lanczos,crop=1920:1080,fps=24,tpad=stop_mode=clone:stop_duration=1,format=yuv422p",
         "-af", f"apad,atrim=0:{n / FPS:.6f}", "-frames:v", str(n), "-c:v", "dnxhd", "-profile:v", "dnxhr_hq",
         "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", str(mov)], check=True)
    assets.append(
        f'<asset id="a{i}" name="{mov.stem}" start="0s" duration="{n}/24s" hasVideo="1" hasAudio="1" format="r1" '
        f'audioSources="1" audioChannels="2" audioRate="48000"><media-rep kind="original-media" src={quoteattr(mov.as_uri())}/></asset>')
    spine.append(f'<asset-clip ref="a{i}" name="{mov.stem}" offset="{pos}/24s" start="0s" duration="{n}/24s" format="r1" audioRole="dialogue"/>')
    pos += n
(D / "intro.fcpxml").write_text(f'''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE fcpxml>
<fcpxml version="1.9">
<resources><format id="r1" name="FFVideoFormat1080p24" frameDuration="1/24s" width="1920" height="1080"/>
{chr(10).join(assets)}
</resources>
<library><event name="La Calabaza"><project name="Intro El monte prohibido">
<sequence format="r1" duration="{pos}/24s" tcStart="0s" tcFormat="NDF" audioLayout="stereo" audioRate="48k"><spine>
{chr(10).join(spine)}
</spine></sequence></project></event></library>
</fcpxml>
''')
print(pos, pos / FPS)
