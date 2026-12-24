# blender-aaa-art-loop

Blender 3D 에셋(조종석·함선·정거장·소품) 제작을 **아트 단계와 엔지니어링 단계로 분리**하는 에이전트 스킬과 공용 프리뷰어입니다. Claude Code · Codex · Antigravity 공용입니다.

## 포함 내용
| 경로 | 설명 |
|---|---|
| `skills/blender-aaa-art-loop/SKILL.md` | 2단계 Art-First 루프 규칙 (Stage 1 순수 아트 → Stage 2 소켓·익스포트·베이크) |
| `tools/blender-aaa-loop/hero_preview.py` | 레퍼런스 대비 `compare_side_by_side.jpg`를 만드는 Blender 4.5 프리뷰어 (iGPU 보호: 우선순위·스레드 캡·렌더 뮤텍스·RAM 어드미션) |
| `tools/blender-aaa-loop/tests/` | 프리뷰어 단위 테스트와 픽스처 |

## Quick Start
```powershell
# 1) 스킬 설치 (예: Claude Code)
Copy-Item -Recurse skills\blender-aaa-art-loop $HOME\.claude\skills\

# 2) 작업 폴더에 프리뷰어와 레퍼런스(target_ref_1080.jpg) 배치 후 실행
blender -b --factory-startup --python-exit-code 1 out/hero.blend -P hero_preview.py -- --mode cockpit --w 960 --h 540 --samples 32

# Windows 설치판 Blender는 PATH에 없을 수 있으니 전체 경로로 부릅니다
& "C:\Program Files\Blender Foundation\Blender 4.5\blender.exe" -b --factory-startup --python-exit-code 1 out\hero.blend -P tools\blender-aaa-loop\hero_preview.py -- --mode cockpit --out out --ref target_ref_1080.jpg
```

저장소만 받은 직후에는 `out/hero.blend`와 레퍼런스가 없습니다. 아래처럼 작은 시험 장면을 만들어 바로 돌려 볼 수 있습니다 (저장소 뿌리에서 실행).

```powershell
# 작은 시험 장면 + 그라디언트 레퍼런스 만들기: 인자는 <blend_out> <ref_out> <w> <h>
New-Item -ItemType Directory -Force out | Out-Null
& "C:\Program Files\Blender Foundation\Blender 4.5\blender.exe" -b --factory-startup --python-exit-code 1 -P tools\blender-aaa-loop\tests\make_fixture.py -- out\hero.blend out\target_ref_1080.jpg 960 540

# 그 장면으로 프리뷰어 실행 (레퍼런스는 --ref로 직접 지정)
& "C:\Program Files\Blender Foundation\Blender 4.5\blender.exe" -b --factory-startup --python-exit-code 1 out\hero.blend -P tools\blender-aaa-loop\hero_preview.py -- --mode cockpit --out out --ref out\target_ref_1080.jpg --w 960 --h 540 --samples 8
```

`--mode exterior`는 함선·정거장용입니다. 산출물은 `out/preview_1p.png`, `out/preview_34.png`, `out/compare_side_by_side.jpg`입니다.

- 레퍼런스 이미지가 없으면 **렌더하기 전에** 종료 코드 `3`으로 멈춥니다. 비교 보드를 못 만든 실행은 성공이 아닙니다.
- 이전 실행의 결과(보드와 두 프리뷰)는 지우지 않고 `*.prev.*` 이름으로 남습니다(예: `compare_side_by_side.prev.jpg`). 새 보드는 임시 이름으로 저장한 뒤 `os.replace`로 최종 이름이 됩니다.
- 종료 코드: 비교 보드 실패 `3`, 그 밖의 실패(카메라 없음·렌더 실패·잠금/RAM 실패) `1`. `--python-exit-code` 없이도 같은 코드로 끝납니다.

## 테스트
```powershell
python -m unittest discover -s tools/blender-aaa-loop/tests -v
```
단위 시험 5개는 Blender 없이 돕니다(numpy 필요). 통합 시험 5개는 실제 Blender 4.5가 필요하고, 없으면 건너뜁니다. 실행 파일 경로는 `BLENDER_EXE` 환경 변수로 정할 수 있습니다(기본값: `C:\Program Files\Blender Foundation\Blender 4.5\blender.exe`).

## 비고
- 스킬 본문의 노드 이름(`oldlap`, `귀제비`)과 워커 명령은 작성자의 로컬 환경 기준이라 본인 환경에 맞게 바꿔 쓰세요.
- 라이선스는 아직 지정하지 않았습니다.