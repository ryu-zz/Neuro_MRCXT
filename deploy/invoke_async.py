"""비동기 엔드포인트 호출 예시: MR 4종 → S3 input/ → 엔드포인트 → S3 async-output/ 결과 zip.

사용: python invoke_async.py <폴더: t1n/t1c/t2w/t2f .nii.gz 4개> [결과 저장 폴더]
"""
import io
import json
import sys
import tarfile
import time
import uuid
import zipfile
from pathlib import Path

import boto3

REGION, ENDPOINT = "ap-northeast-2", "neuro-mrxct-async"
BUCKET, PREFIX = "sagemaker-neuro-mrxct-755905325544", "neuro-mrxct"
s3 = boto3.client("s3", region_name=REGION)
rt = boto3.client("sagemaker-runtime", region_name=REGION)


def run(case_dir, out_dir=None, timeout=1200):
    case_dir = Path(case_dir); job = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tf:
        for k in ["t1n", "t1c", "t2w", "t2f"]:
            p = next(case_dir.glob(f"{k}.nii*"))
            tf.add(p, arcname=p.name)
    key = f"{PREFIX}/input/{job}.tar"
    s3.put_object(Bucket=BUCKET, Key=key, Body=buf.getvalue())
    t0 = time.time()
    r = rt.invoke_endpoint_async(EndpointName=ENDPOINT, InputLocation=f"s3://{BUCKET}/{key}",
                                 ContentType="application/x-tar", Accept="application/zip",
                                 InvocationTimeoutSeconds=1200)
    out, fail = r["OutputLocation"], r.get("FailureLocation")
    print("요청:", job, "→", out)
    def exists(uri):
        b, k = uri.replace("s3://", "").split("/", 1)
        try: s3.head_object(Bucket=b, Key=k); return b, k
        except s3.exceptions.ClientError: return None
    while time.time() - t0 < timeout:
        if exists(out):
            b, k = exists(out); data = s3.get_object(Bucket=b, Key=k)["Body"].read()
            z = zipfile.ZipFile(io.BytesIO(data)); res = json.loads(z.read("result.json"))
            if out_dir:
                Path(out_dir).mkdir(parents=True, exist_ok=True); z.extractall(out_dir)
            print(f"완료 {time.time() - t0:.0f}초 (서버 안 처리 {res['seconds']}초)")
            return res
        if fail and exists(fail):
            b, k = exists(fail); raise RuntimeError(s3.get_object(Bucket=b, Key=k)["Body"].read().decode()[:2000])
        time.sleep(5)
    raise TimeoutError("결과가 아직 없습니다. 인스턴스가 0대에서 켜지는 중이면 몇 분 더 걸립니다.")


if __name__ == "__main__":
    res = run(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
    print(json.dumps({k: res[k] for k in ["tumor_ml", "uncertainty", "flag", "timings_s", "device"]}, ensure_ascii=False, indent=1))
