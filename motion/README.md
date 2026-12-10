# One Shape — UI 모션그래픽 루프 (2026-12-10)

- 사양: 1440×1440, 60fps, 14.000 s (120 BPM × 7마디 = 28박), 무한 루프 가능
- 결과물: `out/20261210_UI모션그래픽_원쉐이프루프.mp4`
- 음악: `audio.py`로 직접 합성(F장조, 120 BPM). 제3자 저작권이 없음. 비트그리드: 120.001 BPM, 첫 다운비트 0.1 ms
- 폰트: Geist (SIL OFL 1.1, `fonts/`)

## 빌드
```bash
python3 audio.py            # music.wav, mix.wav, beatgrid.json
node render.mjs loopcheck   # seek(0) == seek(14) 픽셀 비교
node render.mjs beats       # 박자당 1프레임 점검
node render.mjs full        # 840프레임 × 4 서브프레임
ffmpeg -framerate 240 -i out/sub/s_%05d.png -i out/mix.wav \
  -filter_complex "[0:v]tmix=frames=4,select='eq(mod(n\,4)\,3)',setpts=N/(60*TB),format=yuv420p[v]" \
  -map "[v]" -map 1:a -r 60 -c:v libx264 -crf 16 -c:a aac -t 14 out.mp4
```
`index.html#play`로 열면 브라우저에서 실시간 재생됨.
