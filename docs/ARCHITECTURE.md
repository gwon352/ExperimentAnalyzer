# EA V10.4 실행 구조

## 진입점과 창 구성

[gui_alignment.py](../src/gui_alignment.py)는 인수가 없으면 Qt 애플리케이션과 메인 창을 생성한다. 같은 파일에 `--worker`와 유효한 모드를 전달하면 GUI를 만들지 않고 분석 경로로 들어간다. GUI 파일 네 개는 하나의 창을 단계별로 확장한다.

```mermaid
classDiagram
    QMainWindow <|-- MonitorWindow
    MonitorWindow <|-- ControlWindow
    ControlWindow <|-- FinalWindow
    FinalWindow <|-- AlignmentWindow
    MonitorWindow *-- ImagePanel
    class MonitorWindow {
        update_sessions()
        refresh()
    }
    class ControlWindow {
        new_experiment()
        start_monitor()
        launch()
        sync_controls()
    }
    class FinalWindow {
        step_frame()
        last_valid()
        follow_latest()
        refresh()
    }
    class AlignmentWindow {
        launch()
        resume_analysis()
        refresh()
    }
```

- [gui.py](../src/gui.py)에서 `timeline_*.csv` 목록을 만들고 숫자 ID로 정렬한다. 첫 선택은 가장 큰 ID이며 이후에는 기존 선택을 유지한다.
- [gui_control.py](../src/gui_control.py)가 QProcess 세 개와 500ms 제어 타이머를 소유한다. 현재 Python 실행 파일을 사용하고 자식의 작업 디렉터리는 프로젝트 루트로 지정한다.
- [gui_final.py](../src/gui_final.py)는 선택된 사진의 ID 또는 최신 추적 상태를 기억한다. 선택된 프레임과 전체 세션 그래프를 함께 표시한다.
- [gui_alignment.py](../src/gui_alignment.py)는 분석용 `launch`에 전달된 인수를 자신의 워커 호출로 교체한다. 다음 실행에 선택한 모드와 저장된 결과의 모드를 구분한다.

## 새 실험에서 파일이 이동하는 경로

```mermaid
sequenceDiagram
    actor User as 실험자
    participant GUI as Qt 메인 창
    participant ROI as ROI 선택 프로세스
    participant Worker as V10.4 워커
    participant FS as 로컬 파일
    User->>GUI: 정렬 모드와 기준 JPG 선택
    GUI->>ROI: analyzer_v6 선택 함수 실행
    ROI->>User: 기준 사진에 두 점 요청
    User->>ROI: 사각형 양쪽 모서리
    ROI->>FS: 실험 ID별 ROI 저장
    ROI-->>GUI: 프로세스 종료
    GUI->>Worker: 기준 ID 환경변수와 모드 전달
    Worker->>FS: ROI와 기준 사진 읽기
    loop 감시 프로세스 실행 중
        Worker->>FS: 사진 목록 확인
        opt 미처리 사진 존재
            Worker->>Worker: 정렬과 두 번의 비교
            Worker->>FS: 이미지와 CSV 및 그래프 기록
        end
        GUI->>FS: 타이머로 결과 조회
    end
```

수집기는 별도 프로세스에서 `images/raw/`에 완성된 JPG를 공급한다. 분석기는 Telegram API를 직접 호출하지 않는다. 별도 스레드에서 UI 위젯으로 분석 결과를 전달하는 대신 디스크의 파일을 통해 상태를 공유한다.

## 분석 모듈 의존성

| 모듈 | 실행 경로에서 필요한 이유 |
|---|---|
| [collector.py](../src/collector.py) | 수집 버튼으로 시작한다. 설정·세션과 Telethon이 필요하다. |
| [analyzer_v2.py](../src/analyzer_v2.py) | V6 등의 ID별 사진 로딩, V3 임계값과 평가용 함수 제공 |
| [analyzer_v3.py](../src/analyzer_v3.py) | V2를 참조하며 누적분포 매칭과 밝기 마스크를 제공 |
| [analyzer_v4.py](../src/analyzer_v4.py) | V2·V3을 참조하며 국소 조명 보정을 제공 |
| [analyzer_v5.py](../src/analyzer_v5.py) | V2~V4를 참조하며 색도 마스크를 제공 |
| [analyzer_v6.py](../src/analyzer_v6.py) | 신규 실험에서 GUI가 Python 명령 문자열로 실행한다. V2 로더와 대화형 ROI 선택을 사용한다. |
| [analyzer_v7.py](../src/analyzer_v7.py) | V2~V5를 참조한다. 기준 정렬, 검출, ROI 비율과 오버레이를 제공한다. |
| [analyzer_v8.py](../src/analyzer_v8.py) | V7 함수를 가져와 사진 목록, 입력 검사, 쌍별 저장과 그래프를 구성한다. |
| [monitor.py](../src/monitor.py) | V8 함수를 호출하고 기준·직전 상태와 대기 루프를 관리한다. |

[analyzer.py](../src/analyzer.py), [evaluate.py](../src/evaluate.py), [telegram_test.py](../src/telegram_test.py)는 각각 초기 비교, 과거 평가, 연결 진단용 독립 스크립트다. 연결 진단 파일은 import 자체가 실제 네트워크 동작을 일으킬 수 있다.

## 설정과 상태의 수명

- 경로는 각 모듈 파일을 기준으로 상위 두 단계에서 결정한다. 단순히 분석 파일을 다른 패키지 폴더로 옮기면 경로와 모듈 검색에 영향을 준다.
- GUI가 분석 자식에 `EXPERIMENT_REFERENCE_ID`를 설정한다. V7은 import 시 `config/roi_<ID>.json`을 읽는다. 변수를 생략하면 V7은 `roi.json`, V8은 코드에 정해진 과거 기준 ID를 사용한다. 신규 실험은 GUI를 통해 설정한다.
- 워커가 `monitor.v8.align_image`를 선택 모드로 바꾸고 `monitor.update_results`를 감싸 CSV 각 행에 모드를 추가한다. 이 교체는 해당 프로세스에서만 유효하다.
- 초기화 시 직전 사진은 기준 사진이다. 정상 처리 후 현재 정렬 사진을 직전 사진으로 보관한다. 처리 실패 시 직전 참조를 비우고 다음 유효 프레임에서는 기준 비교만 수행한다.
- 이전 모드와 다르면 `results/alignment_backups/`에 이전 CSV, PNG와 처리 폴더를 복사한다. 원본 JPG와 ROI는 이 백업에 포함되지 않는다.
- 일부 분석 모듈은 import 시 출력 폴더를 만든다. 검증에는 별도 복사한 소스와 합성 입력만 사용했다.

## 파일 계약

| 경로 | 생산자 | 소비자 |
|---|---|---|
| `images/raw/YYYYMMDD_HHMMSS_<ID>.jpg` | 수집기 또는 사용자 | ROI 선택기, 분석 워커, GUI |
| `config/roi_<ID>.json` | ROI 선택기 | V7, V8 |
| `images/processed/timeline_<ID>/<stem>/` | 워커 | GUI와 사용자 |
| `results/timeline_<ID>.csv` | 워커 | 실험 목록, 지표, 이력, 백업 판단 |
| `results/timeline_<ID>.png` | 그래프 생성 함수 | GUI, 외부 뷰어 |

정상 비교 폴더에는 `aligned.jpg`와 `baseline`, `previous` 각각의 `_mask.png`, `_overlay.jpg`가 있다. `NO_VALID_PREVIOUS`에서는 직전 비교 파일을 새로 만들지 않는다. 화면 표시 여부는 CSV 상태를 기준으로 판단한다.
