"""Intro movie: grades and joins the frames that -BlyskuchCine=Tools/intro/intro_cine.txt rendered into
Saved/Cine/<clip>/f_%04d.png and encodes Content/Movies/Intro.mp4 (1920x1080, 30 fps, H.264, no audio:
the intro soundtrack is a separate sound so the game can mix it).

Render the frames first:
  UnrealEditor.exe Blyskuch.uproject /Game/Maps/World -game -RenderOffScreen -ResX=1920 -ResY=1080 -windowed
     -BlyskuchCine=<repo>/Tools/intro/intro_cine.txt -BlyskuchHour=18.3 -BlyskuchScenario=fair
     -BlyskuchWeatherSeed=7 -BlyskuchWeatherWarp=60 "-ExecCmds=r.VolumetricRenderTarget.Mode 3"
then: python Tools/intro/make_intro.py
"""
import os
import shutil
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
CINE = os.path.join(ROOT, 'Saved', 'Cine')
OUT = os.path.join(ROOT, 'Content', 'Movies', 'Intro.mp4')
CLIPS = ['a_lagoon', 'b_chase', 'c_drone', 'd_wide']
FPS = 30

FFMPEG = shutil.which('ffmpeg') or os.path.expandvars(r'%LOCALAPPDATA%\Microsoft\WinGet\Links\ffmpeg.exe')

# cinematic grade: a touch of contrast, teal shadows / warm highlights, gentle highlight roll-off,
# 2.39:1 letterbox (the intro's logo and title sit inside the picture)
GRADE = ','.join([
    'eq=contrast=1.07:saturation=1.08:gamma=0.97',
    'colorbalance=rs=-0.04:gs=0.0:bs=0.05:rh=0.05:gh=0.01:bh=-0.04',
    "curves=master='0/0.02 0.25/0.22 0.75/0.79 1/0.97'",
    'vignette=angle=PI/5',
    'drawbox=x=0:y=0:w=iw:h=138:color=black:t=fill',
    'drawbox=x=0:y=ih-138:w=iw:h=138:color=black:t=fill',
])


def main():
    inputs = []
    for c in CLIPS:
        d = os.path.join(CINE, c)
        if not os.path.isdir(d) or not os.listdir(d):
            sys.exit(f'missing frames: {d}')
        inputs += ['-framerate', str(FPS), '-i', os.path.join(d, 'f_%04d.png')]
    n = len(CLIPS)
    chain = ''.join(f'[{i}:v]' for i in range(n)) + f'concat=n={n}:v=1:a=0[cat];[cat]{GRADE},format=yuv420p[v]'
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    cmd = [FFMPEG, '-y', '-loglevel', 'error', *inputs, '-filter_complex', chain, '-map', '[v]',
           '-c:v', 'libx264', '-preset', 'slow', '-crf', '18', '-profile:v', 'high', '-pix_fmt', 'yuv420p',
           '-movflags', '+faststart', '-r', str(FPS), OUT]
    subprocess.run(cmd, check=True)
    print(OUT, os.path.getsize(OUT) // 1024, 'KB')


if __name__ == '__main__':
    main()
