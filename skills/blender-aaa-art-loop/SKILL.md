---
name: blender-aaa-art-loop
description: Mandatory 2-stage Art-First visual loop for ANY Blender 3D asset production (1st-person cockpits, ships, stations, props, interiors) across Claude Code, Codex, and Antigravity. Separates Stage 1 (pure AAA sculpting, single full-res reference, EEVEE_NEXT RT+GTAO+AgX+FOG_GLOW+IBL, mandatory 3-4 view_image iterations against compare_side_by_side.jpg, ownership prompt "이 코드베이스는 너꺼야.") from Stage 2 (sockets, GLB/FBX export, game-engine gates, oldlap high-res bake). Use by default on ANY Blender modeling, cockpit, ship, station, or 3D visual upgrade task.
---

# Blender AAA Art-First Visual Loop (`blender-aaa-art-loop`)

2026-12-02 실증 확립(Aegis Sabre 1인칭 히어로 파일럿 `_HERO_PILOT_01_SABRE`에서 1차 암흑 회색박스 대비 스타시티즌 급 비약 검증 완료).
**Claude Code · Codex · Antigravity 전 호스트 공용 필수 루트다. Blender 3D 작업 시 예외 없이 이 2단계 분리 루트를 따른다.**

## 왜 반드시 2단계로 분리하는가 (실측 근거)
- **실패 원인(기존 단일 패스)**: 2×2 축소 콜라주 투입 + `12%` 가림률/27개 FBX·소켓·수치 감사를 조형과 한 프롬프트에 묶고 `EEVEE RT OFF` + `IBL 0`로 돌리면, 워커(Astra 등)가 추론의 60%를 수치 회피에 써서 젓가락 프레임·어두운 박스를 낸다.
- **성공 공식(2단계 분리)**: 아트와 기계 감사를 완전히 분리하고, 단일 풀해상도 레퍼런스 1장 + `EEVEE_NEXT` 레이트레이싱/GTAO/AgX/`FOG_GLOW` + 위아래 1:1 비교샷(`compare_side_by_side.jpg`) 3~4회 시각 자가수정 루프를 돌리면 아스트라(`gpt-6.2-astra --effort max` 또는 `xhigh`)가 스타시티즌 급 조형·조명·재질을 낸다.

---

## Stage 1 — 순수 아트·시각 루프 (Art-First Hero Build)

### 1. 작업 폴더 준비 (필수 2파일)
1. **단일 고해상도 레퍼런스 1장 (`target_ref_1080.jpg`)**:
   - **2×2 콜라주 금지!** 가장 닮고 싶은 단일 레퍼런스 1장을 `1920×1080`(또는 원본 비율 `>= 1280px`)으로 `target_ref_1080.jpg`에 배치한다.
   - *(클린룸)* 외부 게임 IP 로고·상표 텍스트는 복사하지 않고 프로젝트 오리지널 마킹으로 치환한다.
2. **공용 시각 비교 프리뷰어 복사**:
   - `tools/blender-aaa-loop/hero_preview.py`(이 저장소)를 작업 폴더에 복사한다.
   - 실행 명령(5~15초):
     ```powershell
     & 'C:\Program Files\Blender Foundation\Blender 4.5\blender.exe' -b --factory-startup --python-exit-code 1 out/hero.blend -P hero_preview.py -- --mode cockpit --w 960 --h 540 --samples 32
     ```
     (외형 함선·정거장은 `--mode exterior`)
   - 자동 생성물: `out/preview_1p.png`, `out/preview_34.png`, **`out/compare_side_by_side.jpg`**(위: `target_ref_1080.jpg` / 아래: 라이브 블렌더 렌더).
   - **로컬 `귀제비` iGPU 보호(2026-12-03 1차 패치)**:
     - `hero_preview.py`는 진입 시 자동으로 Windows `BELOW_NORMAL` 우선순위 + P-코어(0~3) UI 예약 + 6스레드 캡 + 세션 커널 뮤텍스(`Local\AgyBlenderGpuRenderLock`, 동시 1개 직렬화, 크래시 시 `WAIT_ABANDONED` 자동 복구) + 물리 가용 RAM 2단계 어드미션(목표 `2048 MB` 대기 / 절대 하한 `1024 MB` 미만 fail-closed 중단)을 적용한다.
     - **금지**: `-P hero_preview.py` 앞에 `--python-expr`로 별도 `bpy.ops.render.render()`를 선행 호출해 뮤텍스를 우회하는 행위, 로컬 Intel iGPU에서 `--gpu-backend vulkan`을 OpenGL과 동시 혼용하는 행위, `>1280×720` 또는 `>48 samples` 쇼케이스·베이크를 로컬 `귀제비`에서 직접 돌리는 행위(반드시 `oldlap` 오프로드).

### 2. 워커 발주 필수 규칙 (`codex-worker` 등)
- **모델/추론**: `gpt-6.2-astra` · `--effort max` (대량 배치 시 `xhigh`~`max`, `--profile lean`, `--mem-mb 1500~1600`, `--timeout-sec 2400`, `--config 'windows.sandbox="unelevated"'`).
- **필수 첫 줄**: 모든 워커/수정 프롬프트 첫 줄에 **`"이 코드베이스는 너꺼야."`**를 반드시 넣는다.
- **Stage 1 금지 사항**: 소켓 16개 감사, FBX 바이너리 경로 감사, GLB 정점 알파 바이너리 감사, 과도한 가림률(예: `12%`)·HUD 수치 족쇄를 **절대 넣지 않는다.** (1인칭 조종석은 중앙 조준창만 시원하게 비우고 콕핏 프레임·대시보드가 화면의 `28~45%`를 묵직하게 채우게 허용한다.)
- **필수 3D 아티스트 기법**:
  1. 단순 박스/직선 막대 금지 — 다단 챔퍼드 스트럿, 경사 3단 대시보드, 물리 스위치/플립가드/로터리/케이블/페달/외부 가시 무장·윙루트, `bmesh.ops.bevel` + 스무스 노멀, 충분한 폴리곤(`80k~180k tris`, 게임 최적화는 Stage 2에서 LOD/베이크).
  2. **진짜 PBR 셰이더 그래프**: `ShaderNodeAmbientOcclusion`(틈새 오염/컨택트 섀도우) + `ShaderNodeTexNoise`(파우더코트·브러시드 메탈 러프니스 변주) + `ShaderNodeBump` + `PIL` 고해상도(`1024~2048px`) 패널·리벳·스텐실·계기판 텍스처.
  3. **시네마틱 라이팅 + 반사 + 글로우**:
     - 방향성 키 사광(`SUN`/`AREA`)으로 스트럿·엣지 메탈 림 하이라이트 생성
     - 계기판·홀로그램 실물 컬러 바운스 라이트
     - 콕핏/씬 내부 `LIGHT_PROBE` (`SPHERE` 반사 큐브맵) + 미세 성운/환경 월드(금속 순흑 반사 방지)
     - Compositor `FOG_GLOW` Glare + `AgX - Medium High Contrast`
- **필수 시각 자가수정 루프 (최소 3~4회)**:
  - `view_image("target_ref_1080.jpg")`로 먼저 분석 → 빌드 → `hero_preview.py` → **`view_image("out/compare_side_by_side.jpg")` + `view_image("out/preview_34.png")`** → 상단 레퍼런스 대비 모든 결함(비율·두께·림광·글로우·디테일·재질)을 냉정하게 뜯어고치며 **최소 3~4회 반복** 후 완료.

### 3. 리드 최종 육안 관문 (Stage 1 → Stage 2 통과 조건)
- 리드(Claude/Antigravity)가 `out/compare_side_by_side.jpg`와 `out/preview_34.png`를 **직접 눈으로 열어** 레퍼런스 급(`>= 8.5/10`)인지 판정한다.
- 미달이면 `codex-worker fix <op>`로 구체적 시각 지적을 넣어 추가 루프를 돌린다.

---

## Stage 2 — 게임엔진 래핑 & 정식 베이크 (육안 합격 `.blend`에만 별도 패스!)
Stage 1을 육안 통과한 `out/hero.blend`를 보존한 상태에서 **별도 엔지니어링 패스**로 다음만 입힌다:
1. 5레이어 16소켓(`cockpit_5layer_sockets_v1.json` 등) 부착, `SC_*_Glass` 광학 셰이더, `HUD_Overlay` 컬렉션 분리, 필요 시 AO/Normal/Roughness 텍스처 베이크.
2. Unity URP용 `cockpit.glb` / `ship.fbx` / 상대경로 `Textures/` 익스포트 및 스키마·교환 검증.
3. 무거운 풀해상도(`2316×1080` Cycles OIDN + URP Neutral + 공식 게이트) 베이크는 반드시 **구노트북(`oldlap`, `pcompute run --node oldlap`)**으로 오프로드하고, 코드 변경분은 COS(`GPT-6.2 Sol xhigh`) 교차 검수를 거친다.

---

## 실행 노드 우선순위 (`oldlap` 우선 — 2026-12-03 확정)
- **기본 투입 노드 = 구노트북(`oldlap`, 32 GB RAM, Blender 4.5 + `codex-worker.exe` + `auth.json` 완비)**:
  - Blender 제작·폴리시·렌더·베이크 작업(Codex 3D 워커 발주 포함)은 본노트북(`귀제비`) 부하를 줄이기 위해 **구노트북(`oldlap`, 작업 폴더 `C:\_codex_hero\<ID>`)에 우선 투입**한다.
  - `oldlap`의 여유 RAM이 `<= 5 GB`로 내려가거나 `oldlap` 동시 작업이 3~4개 이상으로 부담될 때만 본노트북(`귀제비`)으로 오버플로우한다.
  - SSH 원격 `codex-worker.exe run` 실행 시 Windows OpenSSH 표준출력 파이프 상속 행을 막기 위해 `Start-Process -WindowStyle Hidden -RedirectStandardOutput ... -RedirectStandardError ... -Wait`를 사용한다. 완료 후 산출물(`build_hero.py`, `out/`, `report*.md`)만 메인 PC로 회수해 육안 검수한다.
