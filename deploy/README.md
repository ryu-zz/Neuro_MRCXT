# 배포: S3 + SageMaker 비동기 엔드포인트

```
브라우저 (SageMaker Studio 로그인 필요)
   │  MR 4종 업로드
   ▼
FastAPI 서버 (Studio, app/server.py)
   │ ① MR 4종 tar → s3://sagemaker-neuro-mrxct-755905325544/neuro-mrxct/input/
   │ ② invoke_endpoint_async
   ▼
SageMaker 비동기 엔드포인트 neuro-mrxct-async (ml.g4dn.xlarge, T4)
   종양 분할(500 epoch) · 모델 3개 불일치 · AI CT · 치료 여유 범위
   │ ③ 결과 zip → s3://.../neuro-mrxct/async-output/
   ▼
FastAPI 서버: 결과 받기 → 뇌 구조 분할(FastSurfer, Studio GPU) → 거리 계산 → 뷰어
```

| 파일 | 역할 |
|---|---|
| `code/inference.py` | 엔드포인트 추론 코드. `app/pipeline.py`와 같은 규칙. 플랫폼 결과와 복셀 단위로 100% 같음을 확인 |
| `code/requirements.txt` | 컨테이너에 추가로 설치할 패키지 |
| `deploy_async.py` | model.tar.gz 만들기 · S3 업로드 · Model / 비동기 EndpointConfig / Endpoint 생성 |
| `autoscale_zero.py` | 요청이 없으면 0대, 요청이 들어오면 1대 |
| `invoke_async.py` | 엔드포인트 단독 호출 예시 |

- 컨테이너: AWS PyTorch 추론 이미지 `pytorch-inference:2.5.1-gpu-py311` (직접 이미지 빌드 없음)
- 가중치 5개(약 19 MB씩)는 저장소에 올리지 않는다. Studio의 `outputs/models`에서 묶는다.
- 서버를 엔드포인트 없이 돌리려면 `NMX_MODE=local`.

## 시험 결과 (2026-12-03, UP-DEMO01)

- 엔드포인트 안 처리 4.7~5.4초, 요청부터 결과까지 약 10초 (인스턴스가 켜져 있을 때)
- 업로드 전체 128.5초 (대부분 FastSurfer 뇌 구조 분할)
- 0대에서 첫 요청은 인스턴스가 켜지는 몇 분이 더 걸린다.

## 끄기 (비용 정리)

```bash
aws sagemaker delete-endpoint --endpoint-name neuro-mrxct-async --region ap-northeast-2
```
엔드포인트를 지우면 GPU 요금이 멈춘다. S3 파일은 남는다.
