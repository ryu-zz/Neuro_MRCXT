# 🧠 Neuro MRXCT 🧠

**MR·CT 통합 3D 뇌종양 분할 플랫폼**

4종의 뇌 MRI(T1, T1c, T2, FLAIR)를 입력하면 AI가 뇌종양을 WT·TC·ET 세 영역으로 자동 분할하고,  
주변 위험 장기(OAR)와의 거리 및 치료 계획용 마진을 분석하는 의료영상 플랫폼입니다!


**주요 기능**
1. 3D 종양 분할: MRI 기반 WT·TC·ET 자동 분할 및 3D 시각화
2. 합성 CT 생성: MRI로부터 AI 기반 합성 CT(sCT) 생성 및 MR·sCT·Fusion 영상 제공
3. 위험 구조물 분석: 주변 OAR과의 거리 및 치료 계획용 마진 분석
4. 불확실성 기반 검토: 3개 AI 모델의 예측 차이를 분석해 검토가 필요한 환자와 불일치 영역 표시

> 연구·포트폴리오용 데모이며 진단에 쓰지 않습니다. 의료기기 허가를 받지 않았습니다.

## 시연 영상

[![Neuro MRXCT 시연](docs/demo/neuro_mrxct_demo.gif)](docs/demo/neuro_mrxct_demo.mp4)

위 그림은 앞부분 12초입니다.  
전체 영상은 [docs/demo/neuro_mrxct_demo.mp4](docs/demo/neuro_mrxct_demo.mp4)에서 확인하실 수 있습니다!

![MR 화면](docs/images/viewer_mr.png)

## 목차
- [시연 영상](#시연-영상)

- [배경](#배경)
- [주요 기능](#주요-기능)
- [결과](#결과)
- [구성](#구성)
- [AWS 구성](#aws-구성)
- [평가 원칙](#평가-원칙)
- [노트북 순서](#노트북-순서)
- [실행 방법](#실행-방법)
- [한계](#한계)
- [데이터와 도구](#데이터와-도구)

## 배경

방사선 수술·치료 계획을 세울 떄에는 MRI에서 종양이 어디까지인지 직접 그리고,  
뇌간이나 시신경처럼 방사선이 닿으면 안 되는 **위험 장기(OAR)** 부위도 따로 표시해야 합니다. 
이후 종양과 위험 장기 사이의 거리를 확인해야 합니다.

Brainlab Elements는 AI Tumor Segmentation(종양 자동 분할)과 Anatomical Mapping(위험 장기 자동 분할) 기능을 통해 이러한 작업을 지원합니다.  
따라서 본 프로젝트는, **Brainlab의 의료영상 분석 워크플로를 참고해 공개 데이터를 기반으로 3D 뇌종양 분석 플랫폼을 구현**했습니다.  
기본적인 종양 분할에 더해 다음 두 가지 기능도 추가해보았습니다.

- **AI 합성 CT (Synthetic CT):** MRI 영상으로부터 CT 영상을 생성하는 모델을 별도로 학습했습니다.
  실제 CT를 추가 촬영하지 않고도 MR·sCT·Fusion 영상을 비교할 수 있도록 구현했습니다. (SynthRAD2023)
- **AI 불확실성 분석:** 독립적으로 학습한 3개 모델의 예측 결과를 비교합니다.
  모델마다 결과가 다른 환자와 영역을 표시해 추가 확인이 필요한 부분을 찾을 수 있도록 지원합니다.

### 데이터 전환 배경

초기에는 SARTAJ와 BRISC의 2D MRI 데이터를 활용했는데, 
이미지로는 종양의 전체 부피와 3차원적인 위치를 분석하는 데 한계가 있었습니다.  
이에 따라 **BraTS 2023 성인 신경교종 데이터셋(1,251명)을 활용한 3D MRI 기반 분할 모델로 확장**했습니다.

## 주요 기능

| 기능 | 내용 |
|---|---|
| **3D 종양 분할** | MR 4종(T1, T1 Gd, T2, FLAIR)입력 → WT(전체 종양), TC(종양 중심), ET(조영증강) 자동 분할 |
| **뇌 해부 구조 분할** | FastSurfer + HypVINN을 이용해 18개 구조(뇌간, 뇌실, 엽, 심부 회백질, 시삭 등등) 분할 |
| **병변 분석** | 위치, 병변 수, 부피, 괴사 분율 및 ET 크기 측정 |
| **OAR 근접도** | TC, WT에서 뇌간, 뇌실, 시삭, 심부 회백질까지 최소 거리 계산 |
| **RT(치료계획) 참고 정보 제공** | TC 기준 +5·10·20 mm 확장 영역 부피와 해당 영역에 포함되는 위험 장기 확인 |
| **AI 불확실 영역 분석** | 3개의 모델(앙상블) 예측이 서로 다른 영역 표시 및 모델 간 일치도 확인 |
| **합성 CT 및 영상 융합** | MRI 기반 합성 CT(sCT) 생성 및 MR·sCT Fusion 영상 제공 (MR 위에 sCT 창을 겹쳐 보는 것) |
| **화면 구성** | MPR 4분할(Axial·Coronal·Sagittal·3D)을 한 화면에 동시에 제공, 십자선을 통해 위치 동기화 |
| **업로드** | MR 4개 업로드 후 → 서버에서 전처리부터 분석까지 자동 실행 (약 1분 40초, NVIDIA A10G 기준) |

| sCT | Fusion |
|---|---|
| ![sCT](docs/images/viewer_sct.png) | ![Fusion](docs/images/viewer_fusion.png) |

![업로드](docs/images/upload.png)

ET·TC·WT 영역의 뜻은 [이 그림](docs/images/et_tc_wt.png)에 정리했습니다!

## 결과

### 종양 분할: 실험 비교 (검증 127건, 평균 Dice)


| 실험 | 변경 사항 | WT | TC | ET | 평균 | 결정 |
|---|---|---:|---:|---:|---:|---|
| E0 | 직접 구현한 3D U-Net, BCE + Dice | 0.879 | 0.822 | 0.755 | 0.819 | 기준 모델 |
| E1 | 손실함수 Focal Tversky | 0.874 | 0.821 | 0.747 | 0.814 | 미채택 |
| E2 | 모델 SegResNet (MONAI) | 0.911 | 0.885 | 0.812 | 0.869 | 채택 (+0.050, 95% CI [0.039, 0.063]) |
| E2 seed 43 | 시작값 변경 | 0.904 | 0.895 | 0.812 | 0.870 | 최종 모델 |
| E2 seed 44 | 시작값 변경 | 0.905 | 0.874 | 0.804 | 0.861 | 재현성 확인 |
| 앙상블 3개 | 세 모델 예측 평균 | 0.912 | 0.892 | 0.817 | 0.873 | 미채택 (향상 0.0033 < 사전 기준 0.005) |

### 종양 분할 최종 성능

모델: SegResNet seed 43 (30 epoch).  
내부 Test 데이터와 Train에 사용되지 않은 외부 기관 Test 데이터를 이용해 최종 성능을 평가했습니다.

| Test 데이터 | WT | TC | ET | 평균 Dice (95% CI) | 병변 검출률 |
|---|---:|---:|---:|---:|---:|
| 내부 Test (127건) | 0.877 | 0.847 | 0.791 | **0.838** (0.809–0.865) | 99.2% |
| 외부 기관 (382건, 264명) | 0.864 | 0.860 | 0.829 | **0.851** (0.833–0.868) | 98.0% |

- 외부 기관 데이터 = 학습에 사용하지 않은 18번 기관의 데이터
- 두 시험 데이터 모두 평균 Dice 0.83 이상을 기록함
- 95% 신뢰구간은 환자 단위 Bootstrap 10,000회로 계산

### AI 불확실성으로 실패 찾기

독립적으로 학습한 모델 3개의 예측 차이를 이용해 불확실성 점수를 계산했습니다.  
평균. Dice 0.7 미만인 경우를 실패로 정의하고, 불확실성이 높은 환자를 우선 검토하는 방식으로 평가했습니다.

| Test 데이터 | 오류 판별 AUROC | 상위 20%애서 찾은 실패 비율 |
|---|---:|---:|
| 내부 Test | 0.975 | 94.4% |
| 외부 Test | 0.937 | 79.5% |

### 추가 실험: 500 epoch 학습

기존 30 Epoch 모델의 학습을 500 Epoch까지 연장해 추가 실험을 진행했습니다.  
시험 데이터 평가 이후 진행한 실험이므로 공식 성능과 구분해 표시합니다.

| 구분 | 검증 평균 Dice | 내부 Test | 외부 Test |
|---|---:|---:|---:|
| 30 epoch (공식 모델) | 0.870 | 0.838 | 0.851 |
| 500 epoch | **0.910** | **0.873** | **0.889** |
| 차이 (95% CI) | +0.040 [+0.030, +0.051] | +0.035 [+0.025, +0.046] | +0.038 [+0.030, +0.046] |

- 학습 시간: 약 8시간
- 학습 환경: NVIDIA A10G
- 기존 30 Epoch 대비 검증 및 시험 데이터에서 Dice 상승
- 가장 낮은 성능을 보였던 ET 영역도 0.812에서 0.870으로 개선

웹 플랫폼의 종양 분할에는 500 Epoch 모델을 적용했습니다.

![정답과 AI 비교](docs/images/compare_gt_ai.png)

### AI 합성 CT 성능   
### 데이터셋: SynthRAD2023 / 외부 Test :병원 C, 60명 / 평가영역: 뇌 실질)

MRI를 이용해 생성한 합성 CT(sCT)의 영상 품질을 평가하였습니다


| 지표 | 결과 (95% CI) |
|---|---|
| 평균 절대 오차 (MAE) | **26.7 HU (25.2–28.5)** |
| 뇌 평균 HU 단일값 대체 기준 MAE | 71.6 HU |
| PSNR | 33.0 dB |
| SSIM | 0.966 |

## 🧠 프로젝트 구성

```text
[학습 · 평가: AWS SageMaker Studio (T4 → A10G)]
BraTS 2023 GLI (1,251명) ─ 전처리 ─ SegResNet 학습 ─ 공식 시험
SynthRAD2023 (MR·CT 120명) ─ HD-BET 두개골 제거 ─ sCT 모델 학습 ─ 외부 시험
FastSurfer + HypVINN (사전학습 모델) ─ 해부 구조 18개 분할

[웹 플랫폼: SageMaker Studio + S3 + SageMaker 비동기 엔드포인트]
MR 4종 업로드 → S3 저장 → 비동기 엔드포인트 추론
                                  │
                 ┌────────────────┼────────────────┐
                 ▼                ▼                ▼
              종양 분할       불확실성 분석       sCT 생성
                                  │
                                  ▼
                        Studio에서 해부 구조 분할
                                  │
                                  ▼
                           거리 · 부피 계측
                                  │
                                  ▼
                  NiiVue 뷰어 (MPR · 3D · Fusion)
```

### 프로젝트 폴더 구조

| 폴더 | 내용 |
|---|---|
| `notebooks/` | 00~14번 실험 및 실행 결과가 포함된 Jupyter Notebook |
| `app/` | MRI 업로드 서버(`server.py`)와 분석 파이프라인(`pipeline.py`) |
| `web_viewer/` | 웹 뷰어 화면(`index.html`, `style.css`, `app.js`) |
| `deploy/` | SageMaker 비동기 엔드포인트 추론 코드 및 배포·자동 확장·호출 스크립트 |
| `results/` | 사전 등록 파일, 시험 결과, 실험 비교표 |
| `docs/images/` | 플랫폼 화면 캡처 및 실험 결과 비교 이미지 |

---

## ☁️ AWS 구성 및 배포

학습부터 추론 배포까지 AWS 환경에서 진행했습니다.  
모델 학습과 성능 평가는 SageMaker Studio의 GPU 노트북에서 수행하고,  
웹 플랫폼에서 사용하는 AI 추론 기능은 **Amazon S3와 SageMaker 비동기 추론 엔드포인트**를 이용해 별도로 배포했습니다.

### 아키텍처

```mermaid
flowchart LR
    U["의료진 브라우저<br/>(SageMaker Studio 로그인)"] -->|"MR 4종 업로드"| S["SageMaker Studio<br/>FastAPI 서버 + NiiVue<br/>FastSurfer 해부 구조 분할"]

    S -->|"① 입력 tar 업로드"| I[("Amazon S3<br/>input/")]
    S -->|"② invoke_endpoint_async"| E["SageMaker 비동기 엔드포인트<br/>neuro-mrxct-async<br/>ml.g4dn.xlarge (T4)"]

    I -->|"③ 입력 데이터 읽기"| E
    E -->|"④ 추론 결과 저장"| O[("Amazon S3<br/>async-output/")]
    O -->|"⑤ 결과 다운로드"| S
    S --> U

    T["학습 노트북<br/>SageMaker Studio GPU"] -->|"model.tar.gz 업로드"| M[("Amazon S3<br/>model/")]
    M --> E
```

### 사용한 AWS 서비스

| 서비스 | 역할 |
|---|---|
| **Amazon SageMaker Studio** | 데이터 전처리, 모델 학습 및 평가, FastAPI 서버와 FastSurfer 실행 |
| **Amazon S3** | MRI 입력 데이터, 모델 패키지, 추론 결과 저장, 비공개 버킷으로 운영 |
| **SageMaker 비동기 추론 엔드포인트** | 종양 분할(500 epoch), 3개 모델의 예측 불일치 분석, sCT 생성 및 치료 마진 계산 |
| **Application Auto Scaling** | 대기 중인 추론 요청 수에 따라 엔드포인트 인스턴스를 0~1대 사이에서 자동 조절 |
| **Amazon CloudWatch** | 엔드포인트 요청 상태와 대기 요청 수 모니터링 및 자동 확장 트리거 |
| **AWS IAM** | SageMaker 실행 역할을 통한 S3 및 엔드포인트 접근 권한 관리 |

### 비동기 추론을 선택한 이유

MRI 4종을 한 번에 처리하고 해부 구조 분할까지 수행하면 전체 분석이 약 2분 소요됩니다.  
따라서 일반적인 실시간 추론 방식보다 S3를 통해 입력과 결과를 주고받는 비동기 추론 방식이 적합하다고 판단했습니다.

- **대용량 입력 처리**: MRI 4종을 하나의 tar 파일로 묶어 S3에 업로드하고, 엔드포인트가 해당 파일을 읽어 추론합니다.
- **비동기 결과 처리**: 추론이 끝나면 결과 파일을 S3에 저장하고, FastAPI 서버가 결과를 가져와 뷰어에 전달합니다.
- **비용 최적화**: 요청이 없을 때 엔드포인트 인스턴스를 0대로 축소하도록 설정했습니다. 요청이 들어오면 자동 확장을 통해 인스턴스를 다시 실행합니다.

추론 모델은 A10G 대신 T4 GPU가 탑재된 `ml.g4dn.xlarge` 인스턴스에서 실행하도록 구성했습니다.  
실제 엔드포인트 추론 시간은 약 5초 수준이었습니다.

### 추론 컨테이너 구성

별도의 Docker 이미지를 직접 빌드하는 대신 AWS에서 제공하는 PyTorch 추론 이미지를 사용했습니다.

- **이미지**: `pytorch-inference:2.5.1-gpu-py311`
- **모델 패키지 크기**: 약 87 MB

```text
model.tar.gz
├── seg_e500_seed43.pt     # 종양 분할 모델 (500 epoch)
├── seg_seed42.pt          # 불확실성 분석용 모델 1 (30 epoch)
├── seg_seed43.pt          # 불확실성 분석용 모델 2 (30 epoch)
├── seg_seed44.pt          # 불확실성 분석용 모델 3 (30 epoch)
├── sct.pt                 # MRI → 합성 CT 모델
└── code/
    ├── inference.py       # model_fn · input_fn · predict_fn · output_fn
    └── requirements.txt  # monai, nibabel, scikit-image
```

**추론 처리 과정**

| 구분 | 내용 |
|---|---|
| 입력 | MRI 4종(`t1n`, `t1c`, `t2w`, `t2f`)을 하나로 묶은 tar 파일 |
| 종양 분할 | 500 epoch SegResNet으로 WT, TC, ET 분할 |
| 불확실성 분석 | 독립적으로 학습한 3개 모델의 예측 결과 비교 |
| sCT 생성 | MRI 기반 합성 CT 생성 |
| 출력 | `tumor_ai.nii.gz`, `uncertain.nii.gz`, `sct.nii.gz`, `margin.nii.gz`, `result.json`을 포함한 ZIP 파일 |

### 처리 시간

<text>데모 환자 1건 기준 측정 결과</text>

| 처리 구간 | 소요 시간 |
|---|---:|
| 엔드포인트 내부 추론 (종양 분할 · 불일치 분석 · sCT 생성) | 4.7~5.4초 |
| 요청부터 결과 수신까지 (인스턴스가 실행 중인 경우) | 약 10초 |
| 전체 업로드 및 분석 (FastSurfer 포함) | 128.5초 |

### 배포 및 실행

SageMaker Studio 터미널 또는 Jupyter Notebook에서 아래 스크립트를 실행합니다.

```bash
# 모델 패키지 생성 및 S3 업로드, SageMaker 엔드포인트 생성
python deploy/deploy_async.py

# 엔드포인트 자동 확장 설정
python deploy/autoscale_zero.py

# MRI 입력 및 추론 결과 확인
python deploy/invoke_async.py <MR 4종 폴더> <결과 폴더>
```

업로드 서버(`app/pipeline.py`)는 기본적으로 비동기 엔드포인트를 호출합니다.  
엔드포인트를 사용하지 않고 SageMaker Studio GPU에서 직접 추론하려면 `NMX_MODE=local`로 설정합니다.

**엔드포인트 종료**

**사용하지 않을 때는 엔드포인트를 삭제해 GPU 인스턴스 비용이 발생하지 않도록 합니다!!**

```bash
aws sagemaker delete-endpoint \
  --endpoint-name neuro-mrxct-async \
  --region ap-northeast-2
```

### 보안 및 현재 한계

- **접근 제한**: S3 버킷은 비공개로 운영하며, 웹 화면은 SageMaker Studio에 로그인한 사용자만 접근할 수 있도록 구성했습니다.
- **외부 공개 미지원**: 교육용 AWS 계정의 CloudFront 및 API Gateway 권한이 없어 별도의 외부 공개 주소는 구성하지 않았습니다.
- **해부 구조 분할 위치**: FastSurfer는 설치 및 실행 환경이 무거워 추론 엔드포인트에 포함하지 않고 SageMaker Studio GPU에서 실행합니다.
  추후 전용 컨테이너로 구성해 엔드포인트에 통합할 수 있습니다.

---

## 📊 평가 원칙

- **환자 단위 데이터 분할**: 동일 환자의 반복 검사 영상이 Train/Test 데이터에 나뉘어 포함되지 않도록 분할했습니다.
  반복 검사 이력이 있는 118명의 데이터가 모두 18번 기관에 포함되어 있어, 해당 기관 전체를 외부 TestSet으로 분리했습니다.
  나머지 기관 데이터는 Train/Validation/내부 Test용으로 70/15/15 비율로 나눴습니다.
- **실험 사전 등록**: 실험 계획, 모델 채택 기준, 시험 계획을 결과 확인 전에 파일로 저장하고 해시값을 기록했습니다.
- **공식 시험셋 1회 평가**: 모델과 실험 조건을 결정한 뒤 공식 시험셋을 평가했습니다.
  이후 진행한 500 epoch 학습 및 평가는 사후 탐색 결과로 별도 구분했습니다.
- **검토 기준 설정**: 추가 확인이 필요한 환자를 표시하는 불일치 상위 20% 경계값(0.104)은 검증셋에서 정했습니다.

## 📓 노트북 실행 순서

| 번호 | 내용 |
|---|---|
| 00–01 | 환경 준비 및 BraTS 데이터 다운로드 (Synapse) |
| 02 | 데이터 구조 및 분포 확인 |
| 03 | 환자 단위 데이터 분할 및 실험 사전 등록 |
| 04 | 영상 전처리 (Z-score 정규화, Crop) |
| 05–06 | 해부 구조 분할 및 3D 화면 데이터 준비 |
| 07 | 3D U-Net 직접 구현 및 학습 (E0) |
| 07A | 검증 결과 및 실패 사례 분석 |
| 07B–07E | Focal Tversky, SegResNet, Seed 43·44, 앙상블 검증 |
| 07F | 500 epoch 학습 (사후 탐색) |
| 08, 08A | 공식 시험 및 환자 단위 신뢰구간 계산 |
| 08B | 500 epoch 모델 시험 평가 (사후 탐색) |
| 09 | 웹 뷰어 구현 |
| 10–11 | SynthRAD2023 데이터 준비, sCT 모델 학습 및 외부 시험 |
| 12–13 | 뷰어 sCT·Fusion 기능 및 의료진 화면 데이터 구성 |
| 14 | MRI 업로드 서버 및 분석 파이프라인 구현 |

## 🚀 실행 방법

### 실행 환경

- **Cloud**: AWS SageMaker Studio
- **Notebook**: JupyterLab
- **GPU**: NVIDIA T4 / A10G
- **Environment**: SageMaker Distribution 4.7

데이터와 모델 가중치는 용량 및 데이터 사용 조건으로 인해 저장소에 포함하지 않았습니다.

### 실행 순서

1. **BraTS 데이터 다운로드**  
   Synapse에서 BraTS 2023 GLI 데이터 사용 약관에 동의한 뒤 `01`번 노트북에서 데이터를 다운로드합니다.

2. **노트북 실행**  
   `00`~`14`번 노트북을 순서대로 실행합니다.
   학습 노트북은 먼저 `RUN_FULL_TRAINING = False`로 짧게 실행해 환경을 확인한 뒤, `True`로 변경해 전체 학습을 진행합니다.

4. **웹 서버 실행**  
   `14`번 노트북의 서버 실행 셀을 실행한 뒤 아래 주소로 접속합니다.

   ```text
   …/jupyterlab/default/proxy/8766/index.html
   ```

---

## ⚠️ 한계 및 향후 개선

- **눈·시신경·시교차 분할 불가**: BraTS 데이터는 두개골 제거가 적용된 영상으로, 눈과 시신경, 시교차 영역이 포함되어 있지 않습니다.
  따라서 해당 구조는 분할하지 못하며, 시삭까지만 표시합니다.
- **해부 구조 분할 정확도 미검증**: FastSurfer와 HypVINN의 사전학습 모델 결과를 사용했습니다.
  해부 구조별 분할 정확도를 별도로 검증하지는 못했습니다.
- **sCT의 뼈 표현 한계**: 두개골이 제거된 MRI로 학습했기 때문에 sCT에 뼈 구조가 표현되지 않습니다.
  따라서 선량 계산용으로 사용할 수 없으며, 영상 확인용으로만 제공합니다. BraTS 환자 데이터에는 실제 CT가 없어 해당 환자의 sCT 오차를 직접 평가할 수 없습니다.
- **입력 영상 조건**: 두개골 제거와 정합이 완료된 NIfTI 파일만 업로드할 수 있습니다. DICOM 변환, 영상 정합, 두개골 제거 기능은 아직 구현하지 않았습니다.
- **Brainlab과 직접적인 성능 비교 불가**: 사용한 데이터셋과 평가 조건이 달라 두 시스템의 Dice 점수를 직접 비교하기 어렵습니다.
- **신경교종에 한정된 학습**: 신경교종 데이터로 학습했으며, 전이암이나 수막종에 대한 성능은 검증하지 않았습니다.
- **외부 서비스 배포 미지원**: 현재 웹 플랫폼은 SageMaker Studio 내부에서 실행하는 방식입니다. 별도의 인증 및 외부 공개 환경은 아직 구성하지 않았습니다.

## 📚 데이터 및 사용 도구

### 데이터셋

- **BraTS 2023 Adult Glioma (GLI)**: Synapse에서 사용 약관에 동의한 뒤 다운로드할 수 있습니다. 원본 영상은 저장소에 포함하지 않았습니다.
- **SynthRAD2023**: Thummerer et al., *Medical Physics* (2023), [Zenodo 7260705](https://doi.org/10.5281/zenodo.7260705), CC BY-NC 4.0


### 참고 제품
  - [Brainlab Elements](https://www.brainlab.com/radiosurgery-products/elements/)
  : AI 종양 분할, 위험 장기 자동 분할, 방사선 수술 계획
  - [Philips MRCAT Brain](https://www.usa.philips.com/healthcare/product/HCNMRF320/mrcatbrainmrrtclinicalapplication)
  : MRI 한 번으로 CT와 같은 밀도 정보(Pseudo CT)를 만들어, CT 촬영 없이 뇌종양 방사선 치료 계획을 세우는 제품. 본 프로젝트의 sCT · Fusion 기능의 참고 대상 
  ([MR-only 방사선 치료 계획 소개](https://www.usa.philips.com/healthcare/procedure/mr-radiotherapy-planning))


### AI 도구 활용

코드 초안 작성과 오류 수정 과정에서 AI 코딩 도구인 Kiro를 활용 / 데이터 선택, 실험 설계, 모델 채택 기준 설정 및 결과 해석은 직접 진행함
