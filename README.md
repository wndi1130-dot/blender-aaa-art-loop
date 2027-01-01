<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/brand/hero-dark.svg">
  <img src=".github/brand/hero-light.svg" alt="blender-aaa-art-loop. 참고 그림과 렌더를 맞대고 어긋난 곳부터 고침. 상자형 우주선의 참고 윤곽(점선) 위에 만든 모델을 겹쳐 놓았고, 짧게 만든 앞코 모서리 하나만 호박색으로 칠해 둠." width="100%">
</picture>

# blender-aaa-art-loop

[English](README.en.md) · [스킬 본문](skills/blender-aaa-art-loop/SKILL.md) · [프리뷰어 자세히](docs/previewer.md)

에이전트에게 Blender 3D 에셋(조종석·함선·정거장·소품)을 맡기면서 모양 다듬기와 소켓·익스포트 점검을 한꺼번에 시켰더니 형태가 자꾸 무너졌음. 그래서 아트 단계와 엔지니어링 단계를 아예 나눠 버리는 에이전트 스킬을 만들었고, 참고 그림과 렌더를 위아래로 붙여 보여 주는 프리뷰어도 같이 넣었음. Claude Code, Codex, Antigravity에서 똑같이 쓸 수 있음.

## 들어 있는 것

| 경로 | 설명 |
|---|---|
| `skills/blender-aaa-art-loop/SKILL.md` | 두 단계로 나눈 Art-First 루프 규칙. Stage 1은 아트만, Stage 2에서 소켓·익스포트·베이크 |
| `tools/blender-aaa-loop/hero_preview.py` | 참고 그림과 렌더를 붙인 `compare_side_by_side.jpg`를 만드는 Blender 4.5 프리뷰어. 내장 GPU PC가 멈추지 않게 우선순위를 낮추고 스레드 수를 묶고, 렌더는 한 번에 하나만 돌리고, 남은 RAM이 모자라면 기다림 |
| `tools/blender-aaa-loop/tests/` | 프리뷰어 단위 시험 6개, 통합 시험 5개와 픽스처 |

## 시작하기

Blender 4.5가 있어야 함. 시험까지 돌리려면 Python과 numpy도 필요함.

```powershell
# 1) 스킬 설치 (예: Claude Code)
Copy-Item -Recurse skills\blender-aaa-art-loop $HOME\.claude\skills\

# 2) 작업 폴더에 프리뷰어와 레퍼런스(target_ref_1080.jpg)를 두고 실행
blender -b --factory-startup --python-exit-code 1 out/hero.blend -P hero_preview.py -- --mode cockpit --w 960 --h 540 --samples 32

# Windows 설치판 Blender는 PATH에 없을 수 있어서 전체 경로로 부름
& "C:\Program Files\Blender Foundation\Blender 4.5\blender.exe" -b --factory-startup --python-exit-code 1 out\hero.blend -P tools\blender-aaa-loop\hero_preview.py -- --mode cockpit --out out --ref target_ref_1080.jpg
```

저장소를 막 받았을 때는 `out/hero.blend`도 레퍼런스도 없음. 저장소 뿌리에서 아래 명령으로 작은 시험 장면을 만들면 바로 돌려 볼 수 있음.

```powershell
# 작은 시험 장면 + 그라디언트 레퍼런스 만들기: 인자는 <blend_out> <ref_out> <w> <h>
New-Item -ItemType Directory -Force out | Out-Null
& "C:\Program Files\Blender Foundation\Blender 4.5\blender.exe" -b --factory-startup --python-exit-code 1 -P tools\blender-aaa-loop\tests\make_fixture.py -- out\hero.blend out\target_ref_1080.jpg 960 540

# 그 장면으로 프리뷰어 실행 (레퍼런스는 --ref로 직접 지정)
& "C:\Program Files\Blender Foundation\Blender 4.5\blender.exe" -b --factory-startup --python-exit-code 1 out\hero.blend -P tools\blender-aaa-loop\hero_preview.py -- --mode cockpit --out out --ref out\target_ref_1080.jpg --w 960 --h 540 --samples 8
```

함선이나 정거장은 `--mode exterior`로 돌리면 됨. 결과는 `out/preview_1p.png`, `out/preview_34.png`, `out/compare_side_by_side.jpg` 세 장이고, 앞서 돌린 결과는 지우지 않고 `*.prev.*` 이름으로 남겨 둠.

레퍼런스 이미지가 없으면 렌더를 시작하기도 전에 종료 코드 `3`으로 멈춤. 비교 보드가 안 나온 실행은 실패로 봄. 다른 종료 코드와 환경 변수는 [docs/previewer.md](docs/previewer.md)에 정리했음.

## 어떻게 움직이나

```mermaid
flowchart LR
  A[참고 그림 1장] --> B[Stage 1 조형·조명·재질]
  B --> C[hero_preview.py]
  C --> D[비교 보드 compare_side_by_side.jpg]
  D -->|어긋난 곳을 고쳐 다시| B
  D -->|육안 합격| E[Stage 2 소켓·익스포트·베이크]
```

Stage 1에서는 숫자로 따지지 않고 모양만 봄. 에이전트가 비교 보드를 직접 열어 위쪽 참고 그림과 아래쪽 렌더를 견주면서 적어도 3~4번은 고침. 리드가 보드를 눈으로 보고 통과시킨 `.blend`만 Stage 2로 넘어가서 소켓을 달고 GLB/FBX로 익스포트하고 베이크함.

## 못 하는 것

- 합격 여부는 사람이나 에이전트가 눈으로 보고 정함. 프리뷰어는 보드만 만들고 점수는 매기지 않음.
- 우선순위 낮추기, 코어 지정, 렌더 잠금은 Windows에서만 켜짐. 다른 OS에서는 스레드 수만 정함.
- 프리뷰어는 Blender 4.5(EEVEE Next)에 맞춰 만들었고 통합 시험도 4.5로 돌림.
- 스킬 본문에 나오는 노드 이름(`oldlap`, `귀제비`)과 워커 명령은 내 PC 기준임. 각자 환경에 맞게 바꿔 써야 함.
- CI는 없음. 시험은 직접 돌려야 함.

## 시험

```powershell
python -m unittest discover -s tools/blender-aaa-loop/tests -v
```

단위 시험 6개는 Blender 없이 돌아감(numpy는 필요함). 통합 시험 5개는 실제 Blender 4.5가 있어야 하고, 없으면 건너뜀. Blender 실행 파일 경로는 `BLENDER_EXE` 환경 변수로 바꿀 수 있음.

## 더 보기

- [docs/previewer.md](docs/previewer.md): 옵션, 결과물, 종료 코드, PC 보호 장치와 환경 변수, 시험 구성
- [skills/blender-aaa-art-loop/SKILL.md](skills/blender-aaa-art-loop/SKILL.md): 두 단계 규칙 전문

## 라이선스

[MIT 라이선스](LICENSE)를 따름.

<sub>[귀제비](https://wndi1130-dot.github.io/)가 만들었음</sub>
