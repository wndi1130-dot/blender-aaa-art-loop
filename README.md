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
```
`--mode exterior`는 함선·정거장용입니다. 산출물은 `out/preview_1p.png`, `out/preview_34.png`, `out/compare_side_by_side.jpg`입니다.

## 테스트
```powershell
python -m unittest discover -s tools/blender-aaa-loop/tests -v
```
(프리뷰어 자체는 Blender 4.5의 `bpy`가 필요하고, 테스트 일부는 Blender 없이도 도는지 여부를 이번에 확인하지 않았습니다.)

## 비고
- 스킬 본문의 노드 이름(`oldlap`, `귀제비`)과 워커 명령은 작성자의 로컬 환경 기준이라 본인 환경에 맞게 바꿔 쓰세요.
- 라이선스는 아직 지정하지 않았습니다.