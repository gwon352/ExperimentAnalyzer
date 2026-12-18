# ExperimentAnalyzer · EA

**연속 실험 사진에서 관심 영역의 변화를 측정하고, 변화가 발생한 시점을 찾아보는 Python 데스크톱 도구**

카메라가 조금 흔들리거나 조명이 달라지면 정지한 물체의 픽셀도 변한다. EA는 배경의 특징점으로 사진을 정렬하고 밝기와 색도 변화를 분리해 검출한다. 실험자는 최초 상태와의 차이, 직전 관찰과의 차이를 같은 시간축에서 보고 원본 사진과 검출 영역을 대조할 수 있다.

**최신 통합 구현 V10.4** · [설치 안내](docs/INSTALL.md) · [시스템 구조](docs/ARCHITECTURE.md) · [개발 이력](docs/DEVELOPMENT_HISTORY.md) · [검증 기록](docs/VALIDATION.md)

> 이 저장소는 기존 소스의 이관 상태를 보존한다. 합성 사진 시험에서 분석과 프레임 탐색을 확인했다. Qt 화면 표시 중 발생하는 예외와 실제 실험 재현성 검증이 남아 있어 정식 릴리스는 보류했다.

## 개발 배경과 목표

로봇공학 실험에서 카메라는 실험 대상과 주변 환경을 함께 관찰한다. 장시간 촬영한 사진을 눈으로 비교하면 배경의 흔들림과 대상의 변화를 구분하기 어렵고, 변화가 시작된 구간을 찾기 위해 많은 사진을 반복해서 확인하게 된다.

EA는 이 문제를 세 단계로 다룬다.

| 실험자가 확인할 질문 | 처리 방법 | 확인할 결과 |
|---|---|---|
| 어느 부분이 달라졌는가? | 정렬한 사진에서 밝기·색도 변화 마스크를 결합하고 ROI로 제한 | 원본, 빨간색 오버레이, 이진 마스크 |
| 처음과 얼마나 달라졌는가? | 최초 기준 사진과 비교 | Baseline 변화율 |
| 변화는 언제 발생했는가? | 연속한 두 사진을 비교하고 촬영 순서로 표시 | Previous 변화율, 그래프와 프레임 이력 |

## ExperimentMonitor와 EA

[ExperimentMonitor(EM)](https://github.com/gwon352/ExperimentMonitor)는 Android에서 카메라 촬영, 자동 노출 조절, 원격 실험 모니터링과 Telegram 전송을 담당한다. EA는 지정 채팅으로 받은 사진을 PC에 저장하고 영상처리와 정량 분석을 수행한다. 두 프로젝트의 코드와 버전은 독립적으로 관리한다. 로컬 JPG를 준비하면 EA의 분석 경로만 사용할 수도 있다.

```mermaid
flowchart LR
    subgraph EM["ExperimentMonitor · Android"]
        camera["카메라 촬영과 자동 노출 조절"] --> send["사진 전송"]
    end
    send --> telegram["Telegram 채팅"]
    subgraph EA["ExperimentAnalyzer · PC"]
        receive["사진 수집"] --> analyze["정렬과 ROI 변화 검출"]
        analyze --> output["시계열 분석과 시각화"]
    end
    telegram --> receive
```

## 시스템 아키텍처

```mermaid
flowchart TD
    ui["PySide6 메인 창 · gui_alignment.py"]
    ui -->|수집 시작| collector["collector.py · Telethon"]
    collector --> raw[("images/raw · JPG")]
    ui -->|새 실험| select["analyzer_v6.py · 두 점 선택"]
    raw --> select
    select --> roi[("config · 실험별 ROI")]
    ui -->|기준 ID와 정렬 모드| worker["gui_alignment.py --worker"]
    worker --> monitor["monitor.py · 입력 목록 감시"]
    raw --> monitor
    monitor --> series["analyzer_v8.py · 시간순 처리"]
    roi --> engine["analyzer_v7.py · 정렬과 검출"]
    series --> engine
    engine --> helpers["V2~V5 · 밝기와 색도 처리"]
    engine --> masks[("정렬 사진 · 마스크 · 오버레이")]
    series --> reports[("CSV · 시계열 PNG")]
    reports --> ui
    masks --> ui
    raw --> ui
```

### 사진 수집과 자동 감시

1. Telethon이 지정한 채팅의 새 수신 메시지에서 사진을 선택한다. 메시지 시각을 한국 시간으로 바꾸고 `YYYYMMDD_HHMMSS_<ID>.jpg`로 저장한다. 이 시각은 카메라의 센서 노출 시각과 다를 수 있다.
2. 수집기는 다운로드 중 `.part.jpg`를 사용한다. 분석기는 임시 파일을 제외하고 파일명 시각과 숫자 ID로 정렬한다.
3. 선택한 기준 사진 이후의 목록을 처리한다. 감시기는 한 차례 처리를 마치면 2초를 기다린다. 기존 경로의 순서가 달라지면 기준부터 다시 구성한다.
4. 프레임마다 CSV를 임시 파일로 쓴 뒤 교체하고 그래프를 갱신한다. GUI가 2초마다 결과를 읽는다. 처리 시간에 따라 실제 표시 지연은 달라진다.

### GUI 구성과 전환

한 창에서 수집기, 분석기, 실험 ID와 정렬 모드를 관리한다. 기준 사진, 선택 사진, 기준 대비 검출, 직전 대비 검출을 가로로 배치한다. 아래에는 전체 실험의 그래프와 로그를 표시한다. 사진이나 그래프를 더블클릭하면 OS 기본 뷰어에서 열린다.

```mermaid
flowchart LR
    home["메인 창"] --> new["New Experiment"]
    new --> ref["기준 JPG 선택"] --> roi["ROI 두 점 지정"] --> live["자동 분석과 최신 결과"]
    home --> existing["기존 실험 선택"] --> review["결과 조회"]
    review -->|재구축 확인| live
    live -->|Previous 또는 Next| pin["과거 프레임 고정"]
    review --> pin
    pin -->|Follow Latest| latest["최신 프레임 추적"]
    latest --> pin
    live -->|Stop Analysis| review
```

**Last Valid**는 마지막 유효 비교를 찾는다. **Follow Latest**는 표시할 프레임을 바꾸는 기능이다. 분석을 다시 시작하려면 **Start / Resume Analysis**를 사용한다.

> **기존 결과 보호** — 재시작하면 기준부터 CSV를 다시 쓰며 이후 다른 실험의 사진까지 포함될 수 있다. 동일한 정렬 모드에서는 자동 백업이 없다. 재실행 전에 입력 범위와 결과 보관 상태를 확인한다.

## 영상처리와 정량 분석

```mermaid
flowchart TD
    input["JPG 로딩과 ROI 해상도 확인"] --> align["최초 기준에 맞춰 정렬"]
    align --> pair["기준 또는 직전 정렬 사진과 쌍 구성"]
    pair --> gray["회색조 · 5×5 Gaussian"]
    gray --> hist["전역 히스토그램 매칭"]
    hist --> local["국소 조명 보정"]
    local --> thr["밝기 절대차 > 30"]
    pair --> lab["Lab의 a, b 채널 · 5×5 Gaussian"]
    lab --> color["색도 거리 > 12"]
    thr --> morph1["열기 5×5 · 닫기 7×7"]
    color --> morph2["열기 5×5 · 닫기 7×7"]
    morph1 --> combine["논리합과 ROI 제한"]
    morph2 --> combine
    combine --> rate["변화 픽셀 비율 · 마스크 · 오버레이"]
```

### 1. 배경을 이용한 이미지 정렬

[기본 정렬](src/analyzer_v7.py)과 [모드 선택](src/gui_alignment.py)은 실험 대상이 위치한 ROI와 주변 40픽셀을 특징점 검출에서 제외한다. ORB 특징점을 최대 4,000개 추출하고 Hamming 거리로 가까운 두 후보를 찾는다. 첫 거리값이 두 번째의 0.75배보다 작은 쌍을 남긴다.

최소 15쌍에서 RANSAC으로 이동·회전·균일 배율 변환을 추정한다. 재투영 기준은 3픽셀이다. 인라이어가 12개 이상이면서 비율이 50% 이상이어야 한다. 정렬 후 ROI 전체에 유효한 영상이 있어야 하며, ROI 밖의 무효 테두리는 기준 사진으로 채운다.

| 모드 | 축별 이동 허용 | 회전·배율 | 적용 조건과 주의점 |
|---|---:|---|---|
| Strict | ±60 px | ±2°, 0.97~1.03 | 기본 정렬. 조건을 초과하면 해당 사진을 실패로 기록 |
| Flexible | ±150 px | ±2°, 0.97~1.03 | 이동이 큰 경우. ROI 경계, 변환 행렬과 피복 범위도 검사 |
| Fixed Camera | 정렬 생략 | 단위 변환 | 카메라 고정이 보장된 경우. 흔들림이 변화로 검출될 수 있음 |

### 2. 히스토그램 매칭과 국소 조명 보정

[전역 보정](src/analyzer_v3.py)에서는 평활화한 회색조 기준 영상 $R$과 현재 영상 $C$의 256단계 누적분포 $F_R$, $F_C$를 사용한다. 현재 밝기 $k$를 아래의 기준 밝기로 대응시킨다.

$$
T(k)=\min\{j\in[0,255]\cap\mathbb{Z}\mid F_R(j)\ge F_C(k)\}
$$

[국소 보정](src/analyzer_v4.py)은 전역 보정 결과 $G=T(C)$에 남은 공간적 밝기 차이를 로그 영역에서 추정한다.

$$
D=\log(1+R)-\log(1+G)
$$

$D$를 각 축 1/8 크기로 축소해 표준편차 10의 Gaussian 필터를 적용하고 원래 크기로 확대한다. 이를 $S(D)$라고 하면 보정 영상은 다음과 같다.

$$
L=\operatorname{clip}(S(D),-\ln 2,\ln 2),\qquad
C'=\operatorname{clip}\big(\exp(\log(1+G)+L)-1,0,255\big)
$$

구현은 결과를 8비트로 바꾼 뒤 $|R-C'|>30$인 위치를 선택한다. 공간적으로 넓고 완만한 변화는 조명 변화로 일부 상쇄될 수 있다.

### 3. Lab 색도 차이와 마스크 결합

[색도 경로](src/analyzer_v5.py)는 두 컬러 사진을 OpenCV Lab으로 변환한다. a, b를 각각 5×5 Gaussian 필터로 평활화한 후 두 채널의 유클리드 거리를 계산한다.

$$
d_{ab}=\sqrt{(a_R-a_C)^2+(b_R-b_C)^2}
$$

$d_{ab}>12$인 픽셀을 선택한다. 이 값은 OpenCV 표현에서 두 채널로 계산한 거리다. 두 검출 경로에 각각 타원형 열기와 닫기를 적용한 뒤 논리합을 취해 하나의 픽셀을 중복 집계하지 않는다.

### 4. ROI 변화율과 시계열 해석

두 점으로 지정한 직사각형의 너비와 높이를 $W,H$라 하고, 형태학 처리 후의 두 마스크를 $B,K$라 한다. [최종 변화율](src/analyzer_v7.py)은 관심 영역에서 하나 이상의 마스크가 켜진 픽셀의 백분율이다.

$$
r=\frac{100}{WH}\sum_{p\in\mathrm{ROI}}\mathbf{1}\{B(p)\lor K(p)\}
$$

- **Baseline**은 최초 사진과 현재 정렬 사진을 비교한다. 초기 상태에서 달라진 면적을 보여 준다.
- **Previous**는 동일 좌표계에 있는 직전 사진과 비교한다. 상태가 바뀐 뒤 유지되면 Baseline은 높은 채로 남고 Previous는 낮아질 수 있다.
- **실패 처리**는 누락 구간을 구분한다. 실패한 사진은 `FAILED`, 그 다음 정상 사진은 `NO_VALID_PREVIOUS`로 표시한다. 직전 변화율이 비어 있는 경우 0으로 해석하지 않는다.

CSV에는 시각, ID, 파일명, 경과 초, 두 변화율, 상태와 워커의 정렬 모드가 기록된다. PNG 그래프는 두 계열을 한국 시간으로 표시한다. 오버레이에서 녹색 테두리는 ROI, 빨간색은 검출 영역이다. 변화율은 면적 비율이므로 물리적 변위, 반응 속도나 질량을 직접 나타내지 않는다.

## 기술과 개발 환경

| 영역 | 사용 기술 |
|---|---|
| 개발 환경 | Ubuntu 24.04 x86_64, Python 3.12.3, venv |
| 영상처리와 수치 연산 | opencv-python 5.1.0.95, NumPy 2.5.5 |
| 표와 그래프 | pandas 3.1.1, Matplotlib 3.11.2 |
| GUI와 프로세스 | PySide6 6.12.0, QProcess, QTimer |
| 사진 수신 | Telethon 1.46.0, asyncio, zoneinfo |

## 디렉터리 구조

```text
ExperimentAnalyzer/
├── src/                         Python 모듈 16개
├── config/
│   └── telegram.example.json    형식 예시
├── docs/                        설치·구조·개발 이력·검증
├── requirements.txt             직접 의존성
├── requirements-lock.txt        검증 환경의 패키지 버전
├── .gitignore
└── README.md
```

실제 인증 정보와 ROI는 로컬 `config/`에서만 사용한다. `.venv/`, `images/`, `results/`도 로컬에서 준비한다. 저장소에는 실험 사진과 실행 결과가 없다.

## 설치와 실행

저장소 최상위에서 Python 3.12로 준비한다. 환경이 준비된 경우 마지막 명령만 실행한다.

```bash
python3.12 -I -m venv .venv
.venv/bin/python -I -m pip install -r requirements-lock.txt
.venv/bin/python -I -m pip check
mkdir -p config images/raw images/processed images/archive results/alignment_backups
chmod 700 config
.venv/bin/python -Es src/gui_alignment.py
```

사진을 직접 준비하면 수집기를 켤 필요가 없다. 사진 이름과 ROI 지정 방법, Telegram을 사용할 때의 별도 설정은 [설치 안내](docs/INSTALL.md)에 정리했다.

## 기능 발전 과정

| 단계 | 주요 변화 |
|---|---|
| V1~V2 | 최초·직전 사진의 밝기 차이, 평활화와 형태학적 잡음 제거 |
| V3~V4 | 누적분포 매칭과 국소 조명 보정 |
| V5~V7 | 색도 결합, ROI 정량화, 배경 정렬 |
| V8~V9 | 시계열 일괄 분석과 자동 입력 감시 |
| V10.1~V10.2 | 조회 화면과 수집·분석 프로세스 제어 |
| V10.3~V10.4 | 과거 프레임 탐색, 정렬 모드와 변경 전 백업 |

초기 단계의 명칭과 근거는 [개발 이력](docs/DEVELOPMENT_HISTORY.md)에 기록했다. 하위 버전 모듈의 함수와 GUI 부모 클래스는 현재도 실행 경로에서 사용된다.

## 검증 결과와 한계

| 검증 | 확인한 내용 |
|---|---|
| 보존과 설치 | Python 16개 SHA-256 일치 및 구문 통과. 잠금 파일로 23개 패키지 재설치와 의존성 검사 통과 |
| 합성 사진 | 세 모드에서 동일 사진 0.00%, 색상 사각형을 추가한 사진 22.05%. 마스크 픽셀 수와 변화율 일치 |
| 이동과 복구 | 합성 이동의 모드별 수락·거절, 파일 누락 후 직전 비교 생략, 모드 전환 백업 확인 |
| GUI | offscreen 창, 이미지·그래프 표시 및 탐색 확인. `MonitorWindow.metric()` 인자 예외 재현 |
| 검증 범위 밖 | 실제 Telegram 수신, 장시간 감시, 사용자 데스크톱 상호작용, 실제 실험의 분석 재현성과 정확도 |

[합성 입력 조건과 검증 절차](docs/VALIDATION.md)를 함께 확인한다. 이 구현은 시간순 JPG를 처리한다. 고정 임계값과 배경 특징점에 의존하며, 원근 변화가 크거나 배경이 단조로운 조건에서는 정렬이 어려울 수 있다.

## 향후 검토할 과제

1. Qt의 화면 측정 메서드와 이름이 겹치는 원본 GUI 문제를 별도 변경으로 해결하고 실제 화면을 검증한다.
2. 실험별 종료 경계와 입력 목록을 보존해 재분석할 때 다른 실험 사진이 섞이지 않도록 한다.
3. 조명·카메라 이동·색도 변화를 각각 통제한 검증 세트와 정답 마스크를 준비해 오검출과 누락을 평가한다.
4. Linux 프로세스 검사 의존성을 검토하고 다른 운영체제에서의 설치와 동작 범위를 명시한다.
