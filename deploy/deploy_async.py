"""Neuro MRXCT 비동기 엔드포인트 배포 (SageMaker Studio에서 실행, boto3만 사용).

1) model.tar.gz (가중치 5개 + code/) 만들어 S3에 올림
2) AWS PyTorch 추론 컨테이너로 Model · 비동기 EndpointConfig · Endpoint 생성
"""
import json
import tarfile
import time
from pathlib import Path

import boto3

REGION = "ap-northeast-2"
NAME = "neuro-mrxct-async"
INSTANCE = "ml.g4dn.xlarge"            # T4 GPU. 추론이 5초 정도라 g5보다 싼 쪽
BUCKET = "sagemaker-neuro-mrxct-755905325544"    # 비공개 버킷 (실행 역할은 이름에 sagemaker가 든 버킷만 쓸 수 있음)
PREFIX = "neuro-mrxct"
ROLE = "arn:aws:iam::755905325544:role/service-role/AmazonSageMaker-ExecutionRole-20261008T162716"
IMAGE = "763104351884.dkr.ecr.ap-northeast-2.amazonaws.com/pytorch-inference:2.5.1-gpu-py311-cu124-ubuntu22.04-sagemaker"
ROOT = Path.home() / "p2-brats" / "deploy"
TAGS = [{"Key": "project", "Value": "neuro-mrxct"}, {"Key": "owner", "Value": "aws-say3-13"}]

s3 = boto3.client("s3", region_name=REGION)
sm = boto3.client("sagemaker", region_name=REGION)

# 1) 패키징
tar = ROOT / "model.tar.gz"
with tarfile.open(tar, "w:gz") as tf:
    for p in sorted((ROOT / "model").glob("*.pt")):
        tf.add(p, arcname=p.name)
    for p in sorted((ROOT / "code").iterdir()):
        if p.is_file():
            tf.add(p, arcname=f"code/{p.name}")
key = f"{PREFIX}/model/model.tar.gz"
s3.upload_file(str(tar), BUCKET, key)
model_s3 = f"s3://{BUCKET}/{key}"
print("model:", model_s3, round(tar.stat().st_size / 1e6, 1), "MB")

# 2) Model · EndpointConfig · Endpoint
stamp = time.strftime("%Y%m%d%H%M%S")
model_name, cfg_name = f"{NAME}-model-{stamp}", f"{NAME}-cfg-{stamp}"
sm.create_model(ModelName=model_name, ExecutionRoleArn=ROLE, Tags=TAGS,
                PrimaryContainer={"Image": IMAGE, "ModelDataUrl": model_s3,
                                  "Environment": {"SAGEMAKER_PROGRAM": "inference.py",
                                                  "SAGEMAKER_MODEL_SERVER_TIMEOUT": "600",
                                                  "TS_MAX_RESPONSE_SIZE": "200000000",
                                                  "TS_MAX_REQUEST_SIZE": "200000000",
                                                  "TS_DEFAULT_RESPONSE_TIMEOUT": "600"}})
sm.create_endpoint_config(
    EndpointConfigName=cfg_name, Tags=TAGS,
    ProductionVariants=[{"VariantName": "AllTraffic", "ModelName": model_name, "InstanceType": INSTANCE,
                         "InitialInstanceCount": 1, "ContainerStartupHealthCheckTimeoutInSeconds": 900}],
    AsyncInferenceConfig={"OutputConfig": {"S3OutputPath": f"s3://{BUCKET}/{PREFIX}/async-output/",
                                           "S3FailurePath": f"s3://{BUCKET}/{PREFIX}/async-failure/"},
                          "ClientConfig": {"MaxConcurrentInvocationsPerInstance": 1}})
names = [e["EndpointName"] for e in sm.list_endpoints(NameContains=NAME)["Endpoints"]]
if NAME in names:
    sm.update_endpoint(EndpointName=NAME, EndpointConfigName=cfg_name)
else:
    sm.create_endpoint(EndpointName=NAME, EndpointConfigName=cfg_name, Tags=TAGS)
print("endpoint:", NAME, "config:", cfg_name)
json.dump({"endpoint": NAME, "bucket": BUCKET, "prefix": PREFIX, "model": model_s3, "image": IMAGE,
           "instance": INSTANCE, "config": cfg_name, "model_name": model_name}, open(ROOT / "deploy_info.json", "w"), indent=1)
