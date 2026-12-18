# EA 설치와 첫 실험

## 검증 환경

Ubuntu 24.04 x86_64, CPython 3.12.3 기준이다. GUI에는 Qt 6를 실행할 그래픽 세션과 시스템 라이브러리, ROI 선택에는 Matplotlib 대화형 백엔드가 필요하다. 중복 프로세스 검사에는 Linux의 `pgrep`, 사진 시각 변환에는 `Asia/Seoul` 시간대 데이터가 필요하다. 기본 이미지 뷰어가 있어야 더블클릭으로 원본을 열 수 있다.

## 새 PC에서 준비

저장소 접근 권한이 있는 계정으로 복제한다. 이미 작업 폴더와 가상환경이 준비되어 있다면 **GUI 실행**으로 이동한다.

```bash
git clone https://github.com/gwon352/ExperimentAnalyzer.git
cd ExperimentAnalyzer
python3.12 -I -m venv .venv
.venv/bin/python -I -m pip install -r requirements-lock.txt
.venv/bin/python -I -m pip check
mkdir -p config images/raw images/processed images/archive results/alignment_backups
chmod 700 config
command -v pgrep
```

- `requirements.txt`는 원본에서 직접 사용하는 패키지 6개를 고정한다.
- `requirements-lock.txt`는 이관 시 새로 설치한 실행 패키지 23개를 고정한다. pip 자체는 제외한다. 별도 임시 환경에서도 이 파일로 설치한 후 버전 일치를 확인했다. 다른 OS에서의 설치는 검증하지 않았다.
- ROS 등 다른 도구가 설정한 `PYTHONPATH`가 가상환경에 섞일 수 있다. 패키지 검사에는 격리 모드 `-I`를 사용한다. 앱은 같은 폴더에 있는 모듈을 불러오므로 스크립트 폴더를 유지하는 `-Es`로 실행한다.
- 빈 런타임 폴더는 Git이 보존하지 않는다. 특히 `config/`에는 ROI를 저장할 쓰기 권한이 필요하다.

## GUI 실행

저장소 최상위에서 실행한다. 첫 화면은 저장된 실험이 없으면 비어 있다. 단순히 화면을 여는 단계에는 Telegram 인증이 필요 없다.

```bash
.venv/bin/python -Es src/gui_alignment.py
```

**알려진 문제** — PySide6 6.12.0의 offscreen 시험에서 창과 프레임 탐색은 동작했으나 Qt가 `MonitorWindow.metric()`을 호출할 때 `title` 인자가 없다는 예외가 반복됐다. 원형 보존을 위해 이 구현을 유지했다. [검증 범위](VALIDATION.md)를 참고한다.

## 오프라인으로 사진 비교

1. 새 실험용 JPG 파일만 `images/raw/`에 준비한다. 예를 들어 `20000101_120000_7001.jpg`, `20000101_120100_7002.jpg`처럼 한국 시간과 중복되지 않는 숫자 ID를 사용한다. 이 예시는 가상의 파일명이다. 동일 해상도와 방향을 유지한다.
2. 수집기를 시작하지 않고 정렬 모드를 선택한다. 기본값은 Strict이다. 고정 촬영을 보장할 때만 Fixed Camera를 사용한다.
3. **New Experiment**에서 기준 사진을 고르고 별도 창에서 사각형 양쪽 모서리를 클릭한다. 가로와 세로가 각각 10픽셀 이상이어야 한다. 대화형 창이 나타나지 않으면 그래픽 환경과 Matplotlib 백엔드를 확인한다.
4. ROI를 저장하면 분석 프로세스가 시작된다. 기준 사진 다음부터 변화를 계산한다. 종료할 때 **Stop Analysis**를 누른다.
5. **Open Results**에서 시계열 CSV와 그래프를 확인한다. 처리 이미지는 `images/processed/timeline_<ID>/`에 있다.

**재분석 주의** — Start / Resume Analysis는 기준 사진부터 CSV를 다시 만든다. 기준 이후의 다른 실험 사진도 포함될 수 있다. 같은 모드로 실행하면 자동 백업이 없다. 이전 결과를 보존하려면 원본 사진, ROI, 처리 이미지와 결과를 한 세트로 별도 비공개 공간에 보관하고 실험마다 입력 범위를 분리한다.

## Telegram 수집을 사용할 때만

이 과정에는 해당 계정의 인증과 허용된 채팅 설정이 필요하다. 설정 예시는 키의 형식만 보여 주며 0으로 채운 값은 사용할 수 없다.

```bash
umask 077
cp -n config/telegram.example.json config/telegram.json
chmod 600 config/telegram.json
git check-ignore config/telegram.json config/experiment.session
```

로컬 편집기에서 `api_id`는 정수, `api_hash`는 문자열, `chat_id`는 정수로 설정한다. 기존 인증 세션은 이관하지 않는다. 최초 인증 입력이 필요하면 GUI 수집기를 중지한 상태에서 직접 터미널로 `.venv/bin/python -Es src/collector.py`를 실행한다. 인증 이후 터미널 수집기를 종료한 다음 GUI의 **Start Collector**를 사용한다. 실행 시 실제 수신 사진이 저장될 수 있다.

- 수집기는 지정 채팅의 새 수신 사진만 처리한다. 과거 메시지 전체를 동기화하지 않는다.
- 기존 프로젝트와 새 프로젝트의 수집기 또는 분석기를 동시에 실행하지 않는다. 중복 검사 패턴이 프로젝트의 절대 경로를 구분하지 않는다.
- `telegram_test.py`는 import 시에도 연결을 시작하며 채팅 정보를 출력한다. `collector.py`도 import 시 설정을 읽고 클라이언트를 만든다. 일반 검증에서 둘을 import하지 않는다.
- 설정, 세션과 저널, 사진, 처리 결과, 로그를 커밋하거나 이슈에 첨부하지 않는다. 예시 JSON에 실제 값을 입력하지 않는다.
