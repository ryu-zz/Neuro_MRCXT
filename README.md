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

## 구성

```text
[학습 · 평가: SageMaker Studio (T4 → A10G)]
BraTS 2023 GLI (1,251명) ─ 전처리 ─ SegResNet 학습 ─ 공식 시험
SynthRAD2023 (MR·CT 120명) ─ HD-BET 두개골 제거 ─ sCT 모델 학습 ─ 외부 시험
FastSurfer + HypVINN (사전학습 모델) ─ 해부 구조 18개 분할

[웹 플랫폼: SageMaker Studio 내 FastAPI 서버 + S3 · SageMaker 비동기 엔드포인트]
MR 4개 업로드 → S3 → 엔드포인트: 종양 분할 · 불확실성 분석(모델 3개) · sCT 생성
                                                        ↓
                         (Studio) 해부 구조 분할 → 거리·부피 계측
                                                        ↓
                         NiiVue 뷰어 (MPR 4분할 · 3D · Fusion)
```

| 폴더 | 내용 |
|---|---|
| `notebooks/` | 00~14번 실험 및 실행 결과가 포함된 노트북 |
| `app/` | 업로드 서버(`server.py`)와 분석 파이프라인(`pipeline.py`) |
| `web_viewer/` | 뷰어 화면(`index.html`, `style.css`, `app.js`) |
| `deploy/` | SageMaker 비동기 엔드포인트 추론 코드와 배포·자동 확장·호출 스크립트 |
| `results/` | 사전 등록 파일, 시험 결과, 실험 비교표 |
| `docs/images/` | 플랫폼 화면 캡처 및 결과 비교 이미지 |

## AWS 구성

학습부터 추론 배포까지 AWS 안에서 진행했습니다.  
학습과 평가는 SageMaker Studio GPU 노트북에서 하고, AI 추론(종양 분할 · 불확실성 분석 · sCT 생성)은 **S3 + SageMaker 비동기 엔드포인트**로 배포했습니다.

```mermaid
flowchart LR
    U["의료진 브라우저<br/>(Studio 로그인)"] -->|MR 4종 업로드| S["SageMaker Studio<br/>FastAPI 서버 + NiiVue<br/>FastSurfer 해부 구조 분할"]
    S -->|"① tar 업로드"| I[("S3<br/>input/")]
    S -->|"② invoke_endpoint_async"| E["SageMaker 비동기 엔드포인트<br/>neuro-mrxct-async<br/>ml.g4dn.xlarge (T4)"]
    I -->|"③ 입력 읽기"| E
    E -->|"④ 결과 zip 저장"| O[("S3<br/>async-output/")]
    O -->|"⑤ 결과 받기"| S
    S --> U
    T["학습 노트북<br/>Studio GPU"] -->|model.tar.gz| M[("S3<br/>model/")]
    M --> E
```

### 사용한 서비스

| 서비스 | 역할 |
|---|---|
| **SageMaker Studio** | 데이터 전처리, 모델 학습·평가 노트북 실행 (ml.g4dn.xlarge → ml.g5.xlarge), FastAPI 서버와 FastSurfer 실행 |
| **Amazon S3** | 업로드한 MRI(`input/`), 모델 패키지(`model/`, 87 MB), 추론 결과(`async-output/`) 저장. 비공개 버킷 |
| **SageMaker 비동기 엔드포인트** | `neuro-mrxct-async`, ml.g4dn.xlarge. 종양 분할(500 epoch) · 모델 3개 불일치 · sCT · 치료 마진 계산 |
| **Application Auto Scaling + CloudWatch** | 대기 요청 수로 인스턴스를 0~1대 사이에서 조절. 0대일 때 요청이 들어오면 경보로 1대를 켬 |
| **IAM** | SageMaker 실행 역할로 S3와 엔드포인트에 접근 |

### 왜 비동기 엔드포인트인가

- MR 4종을 묶으면 한 건이 약 10 MB이고, 해부 구조 분할까지 하면 2분 가까이 걸립니다. 바로 응답해야 하는 일반 엔드포인트는 요청 크기와 응답 시간 제한에 걸릴 수 있어, 입력과 결과를 S3로 주고받는 비동기 방식을 골랐습니다.
- 요청이 없으면 인스턴스가 **0대**로 줄어 GPU 요금이 나오지 않습니다. 대신 0대에서 첫 요청은 인스턴스가 켜지는 몇 분이 더 걸립니다.
- 추론 자체는 5초 정도라 A10G 대신 더 저렴한 T4(ml.g4dn.xlarge)를 사용했습니다.

### 컨테이너

이미지를 직접 빌드하지 않고 AWS PyTorch 추론 이미지(`pytorch-inference:2.5.1-gpu-py311`)에 추론 코드와 가중치를 넣었습니다.

```text
model.tar.gz
├── seg_e500_seed43.pt     # 종양 분할 (500 epoch)
├── seg_seed42.pt          # 불확실성 분석용 3개 (30 epoch)
├── seg_seed43.pt
├── seg_seed44.pt
├── sct.pt                 # MRI → CT
└── code/
    ├── inference.py       # model_fn · input_fn · predict_fn · output_fn
    └── requirements.txt   # monai, nibabel, scikit-image
```

- 입력: MR 4종(`t1n`, `t1c`, `t2w`, `t2f`)을 묶은 tar
- 출력: `tumor_ai.nii.gz` · `uncertain.nii.gz` · `sct.nii.gz` · `margin.nii.gz` · `result.json`이 든 zip

### 처리 시간 (데모 환자 1건)

| 구간 | 시간 |
|---|---|
| 엔드포인트 안 추론 (분할 · 불일치 · sCT) | 4.7~5.4초 |
| 요청부터 결과 수신까지 (인스턴스가 켜져 있을 때) | 약 10초 |
| 업로드 전체 (엔드포인트 사용, FastSurfer 포함) | 128.5초 |

엔드포인트 결과는 Studio에서 직접 실행한 결과와 종양 · 불확실 영역 · sCT 모두 **복셀 단위로 100% 같았습니다**.

### 배포 방법

```bash
# SageMaker Studio 터미널 또는 노트북에서
python deploy/deploy_async.py     # model.tar.gz 생성 → S3 업로드 → Model · EndpointConfig · Endpoint 생성
python deploy/autoscale_zero.py   # 0~1대 자동 확장 설정
python deploy/invoke_async.py <MR 4종 폴더> <결과 폴더>   # 단독 호출 시험
```

업로드 서버(`app/pipeline.py`)는 기본값으로 엔드포인트를 사용합니다. 엔드포인트 없이 Studio GPU에서 직접 실행하려면 `NMX_MODE=local`로 설정합니다.

```bash
# 끄기 (GPU 요금 정지)
aws sagemaker delete-endpoint --endpoint-name neuro-mrxct-async --region ap-northeast-2
```

### 보안과 한계

- S3 버킷은 공개하지 않았고, 화면은 Studio에 로그인한 사용자만 쓸 수 있는 내부용입니다. 환자 영상을 다루기 때문에 주소만 알면 누구나 접속하는 형태로 열지 않았습니다.
- 교육용 계정에 CloudFront · API Gateway 권한이 없어 외부 공개 주소는 만들지 않았습니다. 로그인(Cognito 등)을 붙인 뒤 화면을 공개하는 것이 다음 단계입니다.
- 해부 구조 분할(FastSurfer)은 설치가 무거워 엔드포인트에 넣지 않고 Studio GPU에서 실행합니다. 전용 컨테이너로 만들어 함께 올리는 것이 다음 단계입니다.

## 평가 원칙

- **환자 단위 분할**: 동일 환자의 반복 검사 영상이 섞이지 않도록 분할했습니다.
  반복 검사 이력이 있는 118명의 데이터가 모두 18번 기관에 포함되어 있어, 해당 기관 전체를 **외부 TestSet**으로 분리했습니다.
  나머지 기관 데이터는 학습·검증·내부 시험용으로 70/15/15 비율로 나눴습니다.
- **사전 등록**: 실험 계획, 모델 채택 기준, 시험 계획을 결과 확인 전에 파일로 저장하고 해시값을 기록했습니다(`results/`).
- **공식 시험셋 평가**: 모델과 실험 조건을 결정한 뒤 공식 시험셋을 평가했습니다. 이후 진행한 500 epoch 학습 및 평가는 사후 탐색 결과로 별도 구분했습니다.
- **검토 기준 설정**: 추가 확인이 필요한 환자를 표시하는 기준인 불일치 상위 20% 경계값(0.104)은 검증셋에서 정했습니다.

## 노트북 순서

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

## 실행 방법

AWS SageMaker Studio JupyterLab(GPU, SageMaker Distribution 4.7) 환경에서 노트북을 순서대로 실행합니다.  
데이터와 모델 가중치는 저장소에 포함하지 않았습니다.

1. Synapse에서 BraTS 2023 GLI 데이터 사용 약관에 동의한 뒤 `01`번 노트북에서 데이터를 다운로드합니다.
2. `00`~`14`번 노트북을 순서대로 실행합니다. 학습 노트북은 먼저 `RUN_FULL_TRAINING = False`로 짧게 실행해 환경을 확인한 뒤, `True`로 변경해 전체 학습을 진행합니다.
3. `14`번 노트북의 서버 실행 셀을 실행한 뒤, 다음 주소로 접속합니다.

   `…/jupyterlab/default/proxy/8766/index.html`

## 한계

- **눈·시신경·시교차 분할 불가**: BraTS 데이터는 두개골 제거가 적용된 영상으로, 눈과 시신경, 시교차 영역이 포함되어 있지 않습니다.
  따라서 해당 구조는 분할하지 못하며, 시삭까지만 표시합니다.
- **해부 구조 정확도 미검증**: FastSurfer와 HypVINN 사전학습 모델의 결과를 사용했습니다. 해부 구조별 분할 정확도를 별도로 검증하지는 못했습니다.
- **sCT의 뼈 표현 한계**: 두개골이 제거된 MRI로 학습했기 때문에 sCT에 뼈 구조가 표현되지 않습니다.
  따라서 선량 계산용으로 사용할 수 없으며, 영상 확인용으로만 제공합니다. BraTS 환자 데이터에는 실제 CT가 없어 해당 환자의 sCT 오차를 직접 평가할 수 없습니다.
- **입력 영상 조건**: 두개골 제거와 정합이 완료된 NIfTI 파일만 업로드할 수 있습니다. DICOM 변환, 영상 정합, 두개골 제거 기능은 아직 구현하지 않았습니다.
- **Brainlab과 직접적인 성능 비교 불가**: 사용한 데이터셋, 평가 대상 및 평가 조건이 달라 두 시스템의 Dice 점수를 직접 비교하기 어렵습니다.
- **신경교종에 한정된 학습**: 신경교종 데이터로 학습했으며, 전이암이나 수막종에 대한 성능은 검증하지 않았습니다.

## 데이터와 도구

- **BraTS 2023 Adult Glioma (GLI)**: Synapse에서 사용 약관에 동의한 뒤 다운로드하면 됩니다. 원본 영상은 저장소에 포함하지 않았습니다.
- **SynthRAD2023**: Thummerer et al., *Medical Physics* (2023), [Zenodo 7260705](https://doi.org/10.5281/zenodo.7260705), CC BY-NC 4.0
- **주요 도구**: FastSurfer, HypVINN (Deep-MI), HD-BET, MONAI (SegResNet), NiiVue (BSD-2), FastAPI
- **참고 제품**: [Brainlab Elements](https://www.brainlab.com/radiosurgery-products/elements/). 이 프로젝트는 Brainlab과 무관한 독립 프로젝트입니다.
- **AI 도구 활용**: 코드 초안 작성과 오류 수정 과정에서 AI 코딩 도구인 Kiro를 사용했습니다. 데이터 선택, 실험 설계, 모델 채택 기준 및 결과 해석은 직접 진행했습니다.
