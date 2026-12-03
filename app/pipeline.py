"""Neuro MRXCT 업로드 처리: MR 4종(BraTS 형식) → 종양 분할·불확실 영역·AI 예측 CT·해부 구조·계측 → 뷰어 데이터.

입력 조건: T1, T1 Gd, T2, FLAIR NIfTI. 두개골 제거·서로 정합된 같은 격자(BraTS 형식, 1 mm 권장).
노트북 04·08·09·12·13과 같은 규칙을 쓴다.
"""
import gzip
import io
import json
import os
import shutil
import subprocess
import tarfile
import time
import uuid
import zipfile
from pathlib import Path

import nibabel as nib
import numpy as np
import pandas as pd
import torch
import trimesh
from monai.inferers import sliding_window_inference
from monai.networks.nets import SegResNet
from nibabel.processing import resample_from_to
from scipy import ndimage
from skimage import measure

ROOT = Path.home() / "p2-brats"
OUT = ROOT / "outputs"
WEB = OUT / "web_viewer"
TOOLS = ROOT / "tools"
FS_DIR, FS_PY = TOOLS / "FastSurfer", TOOLS / "venv-fs" / "bin" / "python"
SEQ = ["t1n", "t1c", "t2w", "t2f"]          # 04 전처리 순서
CLIP = 5.0
DEV = "cuda"

OBJECTS = {
    1: ("뇌간", "Brainstem"), 2: ("소뇌 좌", "Cerebellum Left"), 3: ("소뇌 우", "Cerebellum Right"), 4: ("뇌실", "Ventricles"),
    5: ("전두엽 좌", "Frontal Lobe Left"), 6: ("전두엽 우", "Frontal Lobe Right"), 7: ("두정엽 좌", "Parietal Lobe Left"),
    8: ("두정엽 우", "Parietal Lobe Right"), 9: ("측두엽 좌", "Temporal Lobe Left"), 10: ("측두엽 우", "Temporal Lobe Right"),
    11: ("후두엽 좌", "Occipital Lobe Left"), 12: ("후두엽 우", "Occipital Lobe Right"), 13: ("섬엽 좌", "Insula Left"),
    14: ("섬엽 우", "Insula Right"), 15: ("심부 회백질 좌", "Deep Gray Matter Left"), 16: ("심부 회백질 우", "Deep Gray Matter Right"),
    17: ("시삭 좌", "Optic Tract Left"), 18: ("시삭 우", "Optic Tract Right"),
}
COLOR = {1: [34, 197, 94], 2: [180, 140, 100], 3: [150, 115, 80], 4: [99, 102, 241], 5: [147, 197, 253], 6: [96, 165, 250],
         7: [196, 181, 253], 8: [167, 139, 250], 9: [253, 186, 116], 10: [251, 146, 60], 11: [134, 239, 172], 12: [74, 222, 128],
         13: [244, 114, 182], 14: [236, 72, 153], 15: [56, 189, 248], 16: [14, 165, 233], 17: [249, 115, 22], 18: [234, 88, 12]}
DEFAULT_2D, DEFAULT_3D = {1, 4, 15, 16, 17, 18}, {1, 4, 17, 18}
LOBES = {"전두엽": [2, 3, 12, 14, 17, 18, 19, 20, 24, 26, 27, 28], "두정엽": [8, 10, 22, 23, 25, 29, 31],
         "측두엽": [6, 7, 9, 15, 16, 30, 34], "후두엽": [5, 11, 13, 21], "섬엽": [35]}
LOBE_ID = {("전두엽", "L"): 5, ("전두엽", "R"): 6, ("두정엽", "L"): 7, ("두정엽", "R"): 8, ("측두엽", "L"): 9, ("측두엽", "R"): 10,
           ("후두엽", "L"): 11, ("후두엽", "R"): 12, ("섬엽", "L"): 13, ("섬엽", "R"): 14}
DEEP = {"L": [10, 11, 12, 13, 17, 18, 26, 28], "R": [49, 50, 51, 52, 53, 54, 58, 60]}
OAR = [("뇌간", [1]), ("뇌실", [4]), ("시삭", [17, 18]), ("심부 회백질", [15, 16])]
REG_KO = {"WT": "전체 종양 경계", "TC": "종양 중심", "ET": "조영증강"}

_MODELS = {}

# 종양 분할·불확실 영역·AI CT를 어디서 돌릴지. "endpoint"(기본): S3 + SageMaker 비동기 엔드포인트, "local": 이 서버 GPU
MODE = os.environ.get("NMX_MODE", "endpoint")
ENDPOINT = os.environ.get("NMX_ENDPOINT", "neuro-mrxct-async")
BUCKET = os.environ.get("NMX_BUCKET", "sagemaker-neuro-mrxct-755905325544")
PREFIX = "neuro-mrxct"
REGION = "ap-northeast-2"


def run_endpoint(case_id, d, progress, timeout=1200):
    """MR 4종을 S3에 올리고 비동기 엔드포인트를 불러 결과 zip을 받는다. 결과 NIfTI는 d에 저장."""
    import boto3
    s3, rt = boto3.client("s3", region_name=REGION), boto3.client("sagemaker-runtime", region_name=REGION)
    job = f"{case_id}-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tf:
        for k in SEQ:
            tf.add(d / f"{k}.nii.gz", arcname=f"{k}.nii.gz")
    key = f"{PREFIX}/input/{job}.tar"; s3.put_object(Bucket=BUCKET, Key=key, Body=buf.getvalue())
    r = rt.invoke_endpoint_async(EndpointName=ENDPOINT, InputLocation=f"s3://{BUCKET}/{key}", ContentType="application/x-tar",
                                 Accept="application/zip", InvocationTimeoutSeconds=1200)
    out, fail = r["OutputLocation"], r.get("FailureLocation")
    def head(uri):
        b, k = uri.replace("s3://", "").split("/", 1)
        try: s3.head_object(Bucket=b, Key=k); return b, k
        except s3.exceptions.ClientError: return None
    t0 = time.time()
    while time.time() - t0 < timeout:
        if head(out):
            b, k = head(out); z = zipfile.ZipFile(io.BytesIO(s3.get_object(Bucket=b, Key=k)["Body"].read()))
            for n in ["tumor_ai", "uncertain", "sct"]:
                (d / f"{n}.nii.gz").write_bytes(z.read(f"{n}.nii.gz"))
            res = json.loads(z.read("result.json")); res["s3_input"] = f"s3://{BUCKET}/{key}"; res["s3_output"] = out
            return res
        if fail and head(fail):
            b, k = head(fail); raise RuntimeError("엔드포인트 오류: " + s3.get_object(Bucket=b, Key=k)["Body"].read().decode()[:500])
        waited = int(time.time() - t0)
        progress(2, f"SageMaker 엔드포인트 분석 중 ({waited}초" + (", 서버 켜는 중일 수 있음)" if waited > 30 else ")"))
        time.sleep(3)
    raise TimeoutError("엔드포인트 응답 시간 초과")


def _segresnet(cin, cout):
    return SegResNet(spatial_dims=3, in_channels=cin, out_channels=cout, init_filters=16, blocks_down=(1, 2, 2, 4), blocks_up=(1, 1, 1), dropout_prob=0.0)


def models():
    if not _MODELS:
        def load(path, cin, cout):
            m = _segresnet(cin, cout).to(DEV)
            m.load_state_dict(torch.load(path, map_location=DEV, weights_only=False)["model"]); m.eval(); return m
        _MODELS["seg"] = load(OUT / "models" / "segresnet_e500_seed43" / "best.pt", 4, 3)
        _MODELS["ens"] = [load(OUT / "models" / n / "best.pt", 4, 3) for n in ["segresnet_dicebce", "segresnet_dicebce_seed43", "segresnet_dicebce_seed44"]]
        _MODELS["sct"] = load(OUT / "synthct" / "segresnet_sct" / "best.pt", 1, 1)
    return _MODELS


# ---------------------------------------------------------------- 분할
def nested(p):
    et = p[2] >= .5; tc = (p[1] >= .5) | et; wt = (p[0] >= .5) | tc; return np.stack([wt, tc, et])


def labelmap(reg):
    out = np.zeros(reg.shape[1:], np.uint8); out[reg[0]] = 2; out[reg[1]] = 1; out[reg[2]] = 3; return out


def dice3(a, b):
    inter = (a & b).sum((1, 2, 3)); den = a.sum((1, 2, 3)) + b.sum((1, 2, 3)); return np.where(den == 0, 1, 2 * inter / np.maximum(den, 1))


def preprocess(vols):
    keep = np.any([v != 0 for v in vols], axis=0); idx = np.nonzero(keep)
    lo = [int(i.min()) for i in idx]; hi = [int(i.max()) + 1 for i in idx]; sl = tuple(slice(a, b) for a, b in zip(lo, hi))
    img = np.zeros((4,) + tuple(b - a for a, b in zip(lo, hi)), np.float16)
    for k, v in enumerate(vols):
        c = v[sl]; nz = c != 0; mu, sd = float(c[nz].mean()), float(c[nz].std()) + 1e-8
        img[k] = np.where(nz, np.clip((c - mu) / sd, -CLIP, CLIP), 0.0).astype(np.float16)
    return img, sl


def infer(model, x):
    with torch.no_grad(), torch.autocast("cuda"):
        return torch.sigmoid(sliding_window_inference(x, (96, 96, 96), 1, model, overlap=.25, mode="gaussian"))[0].float().cpu().numpy()


def make_sct(mods):
    bm = ndimage.binary_fill_holes(np.any([a > 0 for a in mods], 0))
    lo = np.maximum(np.argwhere(bm).min(0) - 4, 0); hi = np.minimum(np.argwhere(bm).max(0) + 5, bm.shape); sl = tuple(slice(a, b) for a, b in zip(lo, hi))
    x = mods[1][sl]; m = bm[sl]; v = x[m]; z = np.clip((x - v.mean()) / (v.std() + 1e-6), -5, 5); z[~m] = 0
    z = z.astype(np.float16).astype(np.float32)
    with torch.no_grad(), torch.autocast("cuda"):
        p = sliding_window_inference(torch.from_numpy(z)[None, None].to(DEV), (96, 96, 96), 2, models()["sct"], overlap=0.5, mode="gaussian")
    hu = np.clip(p[0, 0].float().cpu().numpy() * 1000.0, -1024, 3071); hu[~m] = -1024
    full = np.full(bm.shape, -1024, np.int16); full[sl] = np.round(hu).astype(np.int16)
    return full


# ---------------------------------------------------------------- 해부 구조
def run_anatomy(t1n_path, work, ref):
    sid = "subj"; fs = work / "fs"
    base = f"cd {FS_DIR} && PYTHONPATH={FS_DIR} {FS_PY}"
    opts = f"--device {DEV} --viewagg_device {DEV} --threads 4 --batch_size 1"
    for cmd in [f"{base} FastSurferCNN/run_prediction.py --t1 {t1n_path} --sd {fs} --sid {sid} {opts}",
                f"{base} HypVINN/run_prediction.py --sd {fs} --sid {sid} --t1 {fs / sid / 'mri' / 'orig.mgz'} {opts}"]:
        r = subprocess.run(["bash", "-lc", cmd], capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError("FastSurfer 실패: " + r.stderr[-500:])
    seg = np.asarray(resample_from_to(nib.load(fs / sid / "mri" / "aparc.DKTatlas+aseg.deep.mgz"), ref, order=0).dataobj).astype(np.int32)
    hyp = np.asarray(resample_from_to(nib.load(fs / sid / "mri" / "hypothalamus.HypVINN.nii.gz"), ref, order=0).dataobj).astype(np.int32)
    return seg, hyp


def build_objects_full(fs, hyp):
    obj = np.zeros(fs.shape, np.uint8)
    obj[fs == 16] = 1; obj[np.isin(fs, [7, 8])] = 2; obj[np.isin(fs, [46, 47])] = 3; obj[np.isin(fs, [4, 5, 43, 44, 14, 15])] = 4
    obj[np.isin(fs, DEEP["L"])] = 15; obj[np.isin(fs, DEEP["R"])] = 16
    for hemi, base, wm in [("L", 1000, 2), ("R", 2000, 41)]:
        lobe = np.zeros(fs.shape, np.uint8)
        for name, parcels in LOBES.items():
            lobe[np.isin(fs, [base + p for p in parcels])] = LOBE_ID[(name, hemi)]
        obj[lobe > 0] = lobe[lobe > 0]; wm_mask = fs == wm
        if (lobe > 0).any() and wm_mask.any():
            _, ind = ndimage.distance_transform_edt(lobe == 0, return_indices=True); obj[wm_mask] = lobe[tuple(ind)][wm_mask]
    obj[hyp == 965] = 17; obj[hyp == 964] = 18
    return obj


# ---------------------------------------------------------------- 계측 (09·13과 같은 규칙)
def min_distance_mm(target, mask):
    if not target.any() or not mask.any(): return None
    if (target & mask).any(): return 0.0
    return round(float(ndimage.distance_transform_edt(~target)[mask].min()), 1)


def tumor_ml(seg):
    tc, et = (seg == 1) | (seg == 3), seg == 3
    return {"NCR": round(float((seg == 1).sum()) / 1000, 2), "ED": round(float((seg == 2).sum()) / 1000, 2),
            "ET": round(float(et.sum()) / 1000, 2), "TC": round(float(tc.sum()) / 1000, 2), "WT": round(float((seg > 0).sum()) / 1000, 2)}


def lesions(seg, nearest, affine):
    wt = seg > 0; lab, n = ndimage.label(ndimage.binary_dilation(wt, np.ones((3, 3, 3)), iterations=5), np.ones((3, 3, 3))); out = []
    for k in range(1, n + 1):
        m = (lab == k) & wt
        if m.sum() < 1000: continue
        loc = pd.Series(nearest[m]).value_counts()
        out.append({"volume_ml": round(float(m.sum()) / 1000, 2), "ET_ml": round(float((m & (seg == 3)).sum()) / 1000, 2),
                    "center_mm": [round(float(x), 1) for x in nib.affines.apply_affine(affine, ndimage.center_of_mass(m))],
                    "main_location": OBJECTS[int(loc.index[0])][0] if len(loc) and loc.index[0] > 0 else "–"})
    return sorted(out, key=lambda x: -x["volume_ml"])


def to_mesh(mask, affine, step=1):
    if mask.sum() < 50: return None
    m = np.pad(ndimage.binary_closing(mask, iterations=1), 1)
    v, f, _, _ = measure.marching_cubes(m.astype(np.float32), 0.5, step_size=step)
    tm = trimesh.Trimesh(nib.affines.apply_affine(affine, v - 1), f, process=True); trimesh.smoothing.filter_taubin(tm, iterations=10)
    return tm


def clean(x):
    if isinstance(x, dict): return {k: clean(v) for k, v in x.items()}
    if isinstance(x, list): return [clean(v) for v in x]
    if isinstance(x, (float, np.floating)): return None if not np.isfinite(x) else float(x)
    if isinstance(x, np.integer): return int(x)
    return x


# ---------------------------------------------------------------- 전체 처리
STEPS = ["파일 확인", "전처리", "종양 분할", "AI 불확실 영역", "AI 예측 CT", "해부 구조 분할", "3D 모델", "계측·저장"]


def process(case_id, paths, progress):
    """paths: {"t1n","t1c","t2w","t2f"} → NIfTI 경로. progress(step_index, message)."""
    t_all = time.time(); d = WEB / "data" / case_id; (d / "mesh").mkdir(parents=True, exist_ok=True); work = d / "_work"; work.mkdir(exist_ok=True)
    progress(0, "NIfTI 읽기")
    imgs = {k: nib.load(str(p)) for k, p in paths.items()}
    ref = imgs["t1c"]; shape = ref.shape[:3]
    for k, im in imgs.items():
        if im.shape[:3] != shape or not np.allclose(im.affine, ref.affine, atol=1e-2):
            raise ValueError(f"{k}의 격자가 T1 Gd와 다릅니다. 4개 시리즈가 서로 정합되어 있어야 합니다.")
    zooms = ref.header.get_zooms()[:3]
    vols = [np.asanyarray(imgs[k].dataobj).astype(np.float32) for k in SEQ]
    for k in SEQ:                                   # 받은 파일을 그대로 쓴다 (.nii면 압축해서 저장)
        src = Path(paths[k])
        if src.name.endswith(".gz"): shutil.copy(src, d / f"{k}.nii.gz")
        else: nib.save(imgs[k], d / f"{k}.nii.gz")
    aff = ref.affine

    deploy = None
    if MODE == "endpoint":
        progress(1, "S3에 올리고 SageMaker 엔드포인트 호출")
        deploy = run_endpoint(case_id, d, progress)
        progress(4, "엔드포인트 결과 받음")
        ai = np.asanyarray(nib.load(d / "tumor_ai.nii.gz").dataobj).astype(np.uint8)
        agree, unc, disagree_ml = deploy["agree"], float(deploy["uncertainty"]), deploy["disagree_ml"]
    else:
        progress(1, "z-score 정규화")
        img, sl = preprocess(vols); x = torch.from_numpy(img.astype(np.float32))[None].to(DEV)
        def uncrop(a, fill=0):
            full = np.full(shape, fill, a.dtype); full[sl] = a; return full

        progress(2, "SegResNet 500 epoch")
        pred = nested(infer(models()["seg"], x)); ai = uncrop(labelmap(pred)); nib.save(nib.Nifti1Image(ai, aff), d / "tumor_ai.nii.gz")

        progress(3, "모델 3개 비교")
        P = np.stack([nested(infer(m, x)) for m in models()["ens"]])
        ds = [dice3(P[i], P[j]) for i in range(3) for j in range(i + 1, 3)]; agree_v = np.mean(ds, 0)
        dis = P.any(0) & ~P.all(0); ulab = np.zeros(dis.shape[1:], np.uint8)
        for k in range(3): ulab[dis[k]] = k + 1
        nib.save(nib.Nifti1Image(uncrop(ulab), aff), d / "uncertain.nii.gz")
        agree = {k: float(agree_v[i]) for i, k in enumerate(["WT", "TC", "ET"])}; unc = 1 - float(agree_v.mean())
        disagree_ml = {k: round(float(dis[i].sum()) / 1000, 1) for i, k in enumerate(["WT", "TC", "ET"])}
        del x; torch.cuda.empty_cache()

        progress(4, "조영 T1 → CT")
        nib.save(nib.Nifti1Image(make_sct(vols), aff), d / "sct.nii.gz")

    progress(5, "FastSurfer + HypVINN (1~2분)")
    anat_ok = True
    try:
        fs, hyp = run_anatomy(d / "t1n.nii.gz", work, ref); obj = build_objects_full(fs, hyp)
    except Exception as e:
        anat_ok = False; obj = np.zeros(shape, np.uint8); print("anatomy failed:", e)
    nib.save(nib.Nifti1Image(obj, aff), d / "anatomy.nii.gz")
    empty = np.zeros(shape, np.uint8)
    nib.save(nib.Nifti1Image(empty, aff), d / "tumor_gt.nii.gz"); nib.save(nib.Nifti1Image(empty, aff), d / "diff.nii.gz")

    progress(6, "표면 메시")
    tumor_meshes = {"gt": {}, "ai": {}}
    for k, kn in {1: "NCR", 2: "ED", 3: "ET"}.items():
        tm = to_mesh(ai == k, aff); fn = f"mesh/ai_{kn}.obj"
        if tm is not None: tm.export(d / fn)
        tumor_meshes["ai"][kn] = fn if tm is not None else None; tumor_meshes["gt"][kn] = None
    ai_carved = obj.copy(); ai_carved[ai > 0] = 0; structures = []
    for k, (ko, en) in OBJECTS.items():
        tm = to_mesh(obj == k, aff, step=1 if k <= 4 or k >= 17 else 2) if anat_ok else None; fn = f"mesh/{en.replace(' ', '_')}.obj"
        if tm is not None: tm.export(d / fn)
        structures.append({"id": k, "name_ko": ko, "name_en": en, "color": COLOR[k], "volume_ml": round(float((ai_carved == k).sum()) / 1000, 2),
                           "mesh": fn if tm is not None else None, "group": "lobe" if 5 <= k <= 14 else "oar",
                           "default2d": k in DEFAULT_2D, "default3d": k in DEFAULT_3D})

    progress(7, "위치·거리·마진")
    brain = vols[1] > 0; wt, tc, et = ai > 0, (ai == 1) | (ai == 3), ai == 3
    _, ind = ndimage.distance_transform_edt(obj == 0, return_indices=True) if anat_ok else (None, None)
    nearest = obj[tuple(ind)] if anat_ok else obj
    names = {k: v[0] for k, v in OBJECTS.items()}
    loc = pd.Series(nearest[wt]).map(names).value_counts(normalize=True) if (wt.any() and anat_ok) else pd.Series(dtype=float)
    left = loc[[k for k in loc.index if str(k).endswith("좌")]].sum(); right = loc[[k for k in loc.index if str(k).endswith("우")]].sum()
    hemi = "–" if not len(loc) else ("양측" if min(left, right) > 0.2 else ("좌측" if left > right else "우측"))
    objc = obj.copy(); objc[wt] = 0; dt_tc = ndimage.distance_transform_edt(~tc) if tc.any() else None
    nearby = []
    for name, ids in OAR:
        m = np.isin(objc, ids)
        nearby.append({"name": name, "tc_mm": None if dt_tc is None or not m.any() else round(float(dt_tc[m].min()), 1),
                       "wt_mm": min_distance_mm(m, wt), "overlap_ml": round(float((np.isin(obj, ids) & wt).sum()) / 1000, 2)})
    margin = np.zeros(shape, np.uint8); margins = []
    if tc.any():
        prev = 0
        for k, r in enumerate([5, 10, 20], 1):
            margin[(dt_tc > prev) & (dt_tc <= r) & brain] = k; prev = r
        for r in [5, 10, 20]:
            zone = ((dt_tc <= r) & brain) | tc
            margins.append({"mm": r, "volume_ml": round(float(zone.sum()) / 1000, 1),
                            "structures_ml": {n: round(float((np.isin(objc, ids) & zone).sum()) / 1000, 2) for n, ids in OAR}})
    nib.save(nib.Nifti1Image(margin, aff), d / "margin.nii.gz")
    et_axial = None
    if et.any():
        z = int(np.argmax(et.sum((0, 1)))); p = max(measure.regionprops(measure.label(et[:, :, z])), key=lambda q: q.area)
        et_axial = {"slice": z, "long_mm": round(float(p.axis_major_length) * float(zooms[0]), 1), "short_mm": round(float(p.axis_minor_length) * float(zooms[0]), 1)}

    idx = json.loads((WEB / "cases.json").read_text()); thr = float(idx.get("review_threshold", 0.1044))
    reasons = []
    if unc >= thr: reasons.append(f"AI 모델 간 불일치가 기준 이상 ({unc:.3f} ≥ {thr:.3f})")
    if not anat_ok: reasons.append("해부 구조 분할 실패")
    tml = tumor_ml(ai); low = min(agree, key=agree.get)
    sct_test = json.loads((OUT / "synthct" / "test_summary.json").read_text()) if (OUT / "synthct" / "test_summary.json").exists() else None
    case = {
        "case_id": case_id, "reason": "업로드", "split": "upload", "site": "–", "patient": case_id, "uploaded": True,
        "images": {"t1c": "t1c.nii.gz", "flair": "t2f.nii.gz", "t2": "t2w.nii.gz", "t1n": "t1n.nii.gz"},
        "volumes": {"anatomy": "anatomy.nii.gz", "gt": "tumor_gt.nii.gz", "ai": "tumor_ai.nii.gz", "diff": "diff.nii.gz"},
        "has_gt": False, "structures": structures, "tumor_meshes": tumor_meshes,
        "tumor_ml": {"gt": None, "ai": tml}, "distances_mm": {"ai": {}, "gt": {}},
        "lesions": {"gt": [], "ai": lesions(ai, nearest, aff)},
        "metrics": {"WT_agree": agree["WT"], "TC_agree": agree["TC"], "ET_agree": agree["ET"]},
        "review": {"status": "검토 필요" if reasons else "자동 결과 · 미검토", "uncertainty": unc, "threshold": thr, "reasons": reasons,
                   "threshold_note": "기준 = 검증셋 127건 불일치 상위 20% 경계"},
        "ct": {"sct": "sct.nii.gz", "test": sct_test, "source": "SynthRAD2023 학습 모델", "note": "뼈 없음 · 참고용"},
        "clinical": {"hemisphere": hemi, "location": [[k, round(float(v), 3)] for k, v in loc.head(4).items()],
                     "n_lesions": None, "volumes_ml": tml, "necrosis_ratio": round(tml["NCR"] / tml["TC"], 3) if tml["TC"] > 0 else None,
                     "et_axial": et_axial, "nearby": nearby if anat_ok else [], "margins": margins, "margin_file": "margin.nii.gz",
                     "uncertainty": {"file": "uncertain.nii.gz", "agree": agree, "lowest": low, "lowest_ko": REG_KO[low],
                                     "disagree_ml": disagree_ml,
                                     "flag": unc >= thr, "basis": "seed 42·43·44 (30 epoch) 모델 3개"},
                     "basis": "AI 분할(SegResNet 500 epoch) + FastSurfer·HypVINN 구조물 지도"},
        "spacing_mm": [float(z) for z in zooms], "processing_seconds": round(time.time() - t_all, 1),
        "inference": ({"where": "SageMaker 비동기 엔드포인트", "endpoint": ENDPOINT, "seconds": deploy["seconds"],
                       "s3_input": deploy["s3_input"], "s3_output": deploy["s3_output"]} if deploy else {"where": "Studio GPU (local)"}),
    }
    case["clinical"]["n_lesions"] = len(case["lesions"]["ai"])
    (d / "case.json").write_text(json.dumps(clean(case), ensure_ascii=False, indent=1))
    idx["cases"] = [c for c in idx["cases"] if c["case_id"] != case_id] + [
        {"case_id": case_id, "reason": "업로드", "split": "upload", "status": case["review"]["status"], "uncertainty": unc, "uploaded": True}]
    (WEB / "cases.json").write_text(json.dumps(idx, ensure_ascii=False, indent=1))
    shutil.rmtree(work, ignore_errors=True)
    return case
