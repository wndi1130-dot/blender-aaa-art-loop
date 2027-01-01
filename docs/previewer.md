# hero_preview.py 자세히

`tools/blender-aaa-loop/hero_preview.py`는 Blender 4.5 안에서 돌리는 비교 프리뷰어임. 지금 열린 `.blend` 장면을 두 각도로 렌더하고, 참고 그림 밑에 첫 번째 렌더를 붙여 비교 보드 한 장으로 만들어 줌.

## 옵션

```
blender -b --factory-startup --python-exit-code 1 <장면.blend> -P hero_preview.py -- \
    [--mode cockpit|exterior] [--ref target_ref_1080.jpg] [--out out] [--w 960] [--h 540] [--samples 32]
```

| 옵션 | 기본값 | 뜻 |
|---|---|---|
| `--mode` | `cockpit` | `cockpit`은 1인칭 조종석, `exterior`는 함선·정거장 겉모습용. 두 번째 3/4 시점 카메라를 놓는 방식이 달라짐 |
| `--out` | `.blend` 파일이 있는 폴더 | 결과를 쓸 폴더 |
| `--ref` | `--out` 폴더 한 단계 위의 `target_ref_1080.jpg` | 참고 그림 |
| `--w`, `--h` | `960`, `540` | 렌더 크기(양의 정수) |
| `--samples` | `32` | EEVEE 샘플 수(양의 정수) |

카메라는 `CAM_EYE`, `CAM_HERO`, 장면 카메라 순서로 찾고, 하나도 없으면 실패함.

## 결과물

결과는 `out/preview_1p.png`, `out/preview_34.png`, `out/compare_side_by_side.jpg` 세 장임. 비교 보드는 위에서부터 머리글 1, 참고 그림, 머리글 2, `preview_1p.png` 렌더 순서로 쌓이고, 두 그림은 같은 크기(`--w`×`--h`)로 맞춰 넣음.

- 레퍼런스 이미지가 없으면 렌더를 시작하기도 전에 종료 코드 `3`으로 멈춤. 비교 보드가 안 나온 실행은 실패로 봄.
- 앞서 돌린 결과(보드와 프리뷰 두 장)는 지우지 않고 `*.prev.*` 이름으로 남겨 둠(예: `compare_side_by_side.prev.jpg`). 새 보드는 임시 이름으로 저장했다가 `os.replace`로 최종 이름으로 바꿈.
- 결과 폴더는 렌더 잠금을 잡은 다음에만 손댐. 잠금을 기다리는 동안 앞선 실행이 쓰고 있는 그림은 그대로 둠.

## 종료 코드

| 코드 | 경우 |
|---|---|
| `0` | 프리뷰 두 장과 비교 보드를 다 만들었을 때 |
| `1` | 그 밖의 실패(카메라 없음·렌더 실패·잠금/RAM 실패) |
| `2` | 잘못된 옵션(argparse가 이유를 먼저 찍어 줌) |
| `3` | 비교 보드 실패(참고 그림 없음·읽기 실패·저장 실패 등) |

Blender는 스크립트에서 난 예외를 삼키고 `0`으로 끝나 버릴 때가 있어서, 도구가 직접 위 코드로 프로세스를 끝냄. 그래서 `--python-exit-code`를 안 줘도 같은 코드가 나옴.

## Windows에서 PC를 지키는 장치

시작하자마자 아래를 걸어 둠. Windows가 아니면 우선순위·코어 지정·잠금은 건너뛰고 스레드 수만 정함.

- 프로세스 우선순위를 `BELOW_NORMAL`로 낮춤(`BLENDER_PRIORITY=idle`이면 `IDLE`).
- 논리 코어가 6개 이상이면 앞쪽 코어 몇 개(12개 이상이면 4개, 아니면 2개)는 화면 쪽에 남겨 둠.
- 렌더 스레드는 기본으로 최대 6개까지만 씀.
- 세션 뮤텍스 `Local\AgyBlenderGpuRenderLock`을 잡아서 렌더는 한 번에 하나만 돌림. 앞선 프로세스가 죽으면서 버려진 잠금(`WAIT_ABANDONED`)은 넘겨받음.
- 남은 물리 RAM이 목표치보다 적으면 잠금을 쥔 채로 잠깐 기다림. 기다린 뒤에도 절대 하한보다 적으면 렌더하지 않고 실패하고, 하한을 넘었으면 그대로 진행함. 남은 RAM을 못 읽어도 실패로 끝냄.

| 환경 변수 | 기본값 | 뜻 |
|---|---|---|
| `BLENDER_RENDER_THREADS` | 2~6 (코어 수 보고 정함) | 렌더 스레드 수 |
| `BLENDER_LOCAL_UNTHROTTLED` | 꺼짐 | 켜면 우선순위·코어 제한을 안 걺 |
| `BLENDER_PRIORITY` | `below_normal` | `idle`로 더 낮출 수 있음 |
| `BLENDER_AFFINITY_MAX_CORES` | `8` | 렌더에 내줄 최대 코어 수 |
| `BLENDER_GPU_LOCK_TIMEOUT` | `600`초 | 렌더 잠금을 기다리는 최대 시간 |
| `BLENDER_MIN_AVAIL_RAM_MB` | `2048` | 목표 가용 RAM(MB). 이보다 적으면 기다림 |
| `BLENDER_HARD_MIN_RAM_MB` | `1024` | 절대 하한(MB). 기다린 뒤에도 이보다 적으면 실패 |
| `BLENDER_RAM_WAIT_SEC` | `60`초 | RAM을 기다리는 최대 시간 |

## 시험

```powershell
python -m unittest discover -s tools/blender-aaa-loop/tests -v
```

단위 시험 6개는 Blender 없이 돌아감(numpy는 필요함). 통합 시험 5개는 실제 Blender 4.5가 있어야 하고, 없으면 건너뜀. Blender 실행 파일 경로는 `BLENDER_EXE` 환경 변수로 바꿀 수 있음(기본값: `C:\Program Files\Blender Foundation\Blender 4.5\blender.exe`). 시험할 도구 파일을 바꾸려면 `HERO_PREVIEW_PATH`를 주면 됨.

통합 시험은 한글과 공백이 섞인 임시 폴더에서 64×36, 1샘플로 돌리고, 도구의 렌더 잠금과 RAM 검사도 그대로 거침. `tests/make_fixture.py`는 작은 시험 장면과 그라디언트 참고 그림을 만들고, `tests/inspect_board.py`는 보드가 입력과 맞는지 재는 값을 뽑아 줌.
