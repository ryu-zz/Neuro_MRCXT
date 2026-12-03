"""Neuro MRXCT SageMaker 비동기 엔드포인트 추론 코드.

입력: MR 4종(BraTS 형식, 두개골 제거·서로 정합된 같은 격자)을 담은 tar.
      파일 이름은 t1n / t1c / t2w / t2f (.nii 또는 .nii.gz).
출력: zip. tumor_ai.nii.gz · uncertain.nii.gz · sct.nii.gz · margin.nii.gz · result.json
규칙은 app/pipeline.py (노트북 04·08·11·13)와 같다. 해부 구조(FastSurfer)는 여기서 하지 않는다.
"""
import io
import json
import tarfile
import tempfile
import time
import zipfile
from pathlib import Path

import nibabel as nib
import numpy as np
import torch
from monai.inferers import sliding_window_inference
from monai.networks.nets import SegResNet
from scipy import ndimage
from skimage import measure

SEQ = ["t1n", "t1c", "t2w", "t2f"]
CLIP = 5.0
DEV = "cuda" if torch.cuda.is_available() else "cpu"
REVIEW_THRESHOLD = 0.1044          # 검증셋 127건 불일치 상위 20% 경계 (13번과 같음)
REG = ["WT", "TC", "ET"]


def _segresnet(cin, cout):
    return SegResNet(spatial_dims=3, in_channels=cin, out_channels=cout, init_filters=16,
                     blocks_down=(1, 2, 2, 4), blocks_up=(1, 1, 1), dropout_prob=0.0)


def _load(path, cin, cout):
    m = _segresnet(cin, cout).to(DEV)
    m.load_state_dict(torch.load(path, map_location=DEV, weights_only=False)["model"])
    return m.eval()


def model_fn(model_dir):
    d = Path(model_dir)
    return {"seg": _load(d / "seg_e500_seed43.pt", 4, 3),
            "ens": [_load(d / f"seg_seed{s}.pt", 4, 3) for s in (42, 43, 44)],
            "sct": _load(d / "sct.pt", 1, 1)}


def input_fn(body, content_type):
    if content_type not in ("application/x-tar", "application/octet-stream"):
        raise ValueError(f"tar 파일만 받습니다 (받은 형식: {content_type})")
    tmp = Path(tempfile.mkdtemp())
    with tarfile.open(fileobj=io.BytesIO(body)) as tf:
        for m in tf.getmembers():
            name = Path(m.name).name
            key = name.split(".")[0]
            if m.isfile() and key in SEQ and (name.endswith(".nii") or name.endswith(".nii.gz")):
                (tmp / name).write_bytes(tf.extractfile(m).read())
    imgs = {}
    for k in SEQ:
        found = list(tmp.glob(f"{k}.nii*"))
        if not found:
            raise ValueError(f"{k} 파일이 없습니다. t1n·t1c·t2w·t2f 4개가 필요합니다.")
        imgs[k] = nib.load(str(found[0]))
    ref = imgs["t1c"]
    for k, im in imgs.items():
        if im.shape[:3] != ref.shape[:3] or not np.allclose(im.affine, ref.affine, atol=1e-2):
            raise ValueError(f"{k}의 격자가 t1c와 다릅니다. 4개 시리즈가 서로 정합되어 있어야 합니다.")
    return {"vols": [np.asanyarray(imgs[k].dataobj).astype(np.float32) for k in SEQ],
            "affine": ref.affine, "zooms": [float(z) for z in ref.header.get_zooms()[:3]]}


# ---------------------------------------------------------------- pipeline.py와 같은 규칙
def nested(p):
    et = p[2] >= .5; tc = (p[1] >= .5) | et; wt = (p[0] >= .5) | tc
    return np.stack([wt, tc, et])


def labelmap(reg):
    out = np.zeros(reg.shape[1:], np.uint8); out[reg[0]] = 2; out[reg[1]] = 1; out[reg[2]] = 3
    return out


def dice3(a, b):
    inter = (a & b).sum((1, 2, 3)); den = a.sum((1, 2, 3)) + b.sum((1, 2, 3))
    return np.where(den == 0, 1, 2 * inter / np.maximum(den, 1))


def preprocess(vols):
    keep = np.any([v != 0 for v in vols], axis=0); idx = np.nonzero(keep)
    lo = [int(i.min()) for i in idx]; hi = [int(i.max()) + 1 for i in idx]
    sl = tuple(slice(a, b) for a, b in zip(lo, hi))
    img = np.zeros((4,) + tuple(b - a for a, b in zip(lo, hi)), np.float16)
    for k, v in enumerate(vols):
        c = v[sl]; nz = c != 0; mu, sd = float(c[nz].mean()), float(c[nz].std()) + 1e-8
        img[k] = np.where(nz, np.clip((c - mu) / sd, -CLIP, CLIP), 0.0).astype(np.float16)
    return img, sl


def infer(model, x):
    with torch.no_grad(), torch.autocast(DEV, enabled=DEV == "cuda"):
        return torch.sigmoid(sliding_window_inference(x, (96, 96, 96), 1, model, overlap=.25, mode="gaussian"))[0].float().cpu().numpy()


def make_sct(model, mods):
    bm = ndimage.binary_fill_holes(np.any([a > 0 for a in mods], 0))
    lo = np.maximum(np.argwhere(bm).min(0) - 4, 0); hi = np.minimum(np.argwhere(bm).max(0) + 5, bm.shape)
    sl = tuple(slice(a, b) for a, b in zip(lo, hi))
    x = mods[1][sl]; m = bm[sl]; v = x[m]; z = np.clip((x - v.mean()) / (v.std() + 1e-6), -5, 5); z[~m] = 0
    z = z.astype(np.float16).astype(np.float32)
    with torch.no_grad(), torch.autocast(DEV, enabled=DEV == "cuda"):
        p = sliding_window_inference(torch.from_numpy(z)[None, None].to(DEV), (96, 96, 96), 2, model, overlap=0.5, mode="gaussian")
    hu = np.clip(p[0, 0].float().cpu().numpy() * 1000.0, -1024, 3071); hu[~m] = -1024
    full = np.full(bm.shape, -1024, np.int16); full[sl] = np.round(hu).astype(np.int16)
    return full


def tumor_ml(seg):
    tc, et = (seg == 1) | (seg == 3), seg == 3
    return {"NCR": round(float((seg == 1).sum()) / 1000, 2), "ED": round(float((seg == 2).sum()) / 1000, 2),
            "ET": round(float(et.sum()) / 1000, 2), "TC": round(float(tc.sum()) / 1000, 2), "WT": round(float((seg > 0).sum()) / 1000, 2)}


def predict_fn(data, mdl):
    t0 = time.time(); timings = {}
    vols, shape = data["vols"], data["vols"][0].shape
    img, sl = preprocess(vols); x = torch.from_numpy(img.astype(np.float32))[None].to(DEV)

    def uncrop(a, fill=0):
        full = np.full(shape, fill, a.dtype); full[sl] = a; return full

    t = time.time(); ai = uncrop(labelmap(nested(infer(mdl["seg"], x)))); timings["segmentation"] = round(time.time() - t, 2)

    t = time.time()
    P = np.stack([nested(infer(m, x)) for m in mdl["ens"]])
    agree_v = np.mean([dice3(P[i], P[j]) for i in range(3) for j in range(i + 1, 3)], 0)
    dis = P.any(0) & ~P.all(0); ulab = np.zeros(dis.shape[1:], np.uint8)
    for k in range(3): ulab[dis[k]] = k + 1
    unc = 1 - float(agree_v.mean()); timings["uncertainty"] = round(time.time() - t, 2)
    del x
    if DEV == "cuda": torch.cuda.empty_cache()

    t = time.time(); sct = make_sct(mdl["sct"], vols); timings["synthetic_ct"] = round(time.time() - t, 2)

    brain = vols[1] > 0; tc, et = (ai == 1) | (ai == 3), ai == 3
    margin = np.zeros(shape, np.uint8); margins = []
    if tc.any():
        dt_tc = ndimage.distance_transform_edt(~tc); prev = 0
        for k, r in enumerate([5, 10, 20], 1):
            margin[(dt_tc > prev) & (dt_tc <= r) & brain] = k; prev = r
        margins = [{"mm": r, "volume_ml": round(float((((dt_tc <= r) & brain) | tc).sum()) / 1000, 1)} for r in [5, 10, 20]]
    et_axial = None
    if et.any():
        z = int(np.argmax(et.sum((0, 1)))); p = max(measure.regionprops(measure.label(et[:, :, z])), key=lambda q: q.area)
        et_axial = {"slice": z, "long_mm": round(float(p.axis_major_length) * data["zooms"][0], 1),
                    "short_mm": round(float(p.axis_minor_length) * data["zooms"][0], 1)}
    agree = {k: float(agree_v[i]) for i, k in enumerate(REG)}
    result = {
        "tumor_ml": tumor_ml(ai), "agree": agree, "uncertainty": unc, "threshold": REVIEW_THRESHOLD,
        "flag": unc >= REVIEW_THRESHOLD, "lowest": min(agree, key=agree.get),
        "disagree_ml": {k: round(float(dis[i].sum()) / 1000, 1) for i, k in enumerate(REG)},
        "margins": margins, "et_axial": et_axial, "spacing_mm": data["zooms"],
        "models": {"segmentation": "SegResNet seed 43, 500 epoch", "uncertainty": "SegResNet seed 42·43·44, 30 epoch",
                   "synthetic_ct": "SegResNet SynthRAD2023 (뼈 없음, 참고용)"},
        "device": DEV, "timings_s": timings, "seconds": round(time.time() - t0, 1),
    }
    aff = data["affine"]
    return {"result": result, "volumes": {"tumor_ai": (ai, aff), "uncertain": (uncrop(ulab), aff),
                                           "sct": (sct, aff), "margin": (margin, aff)}}


def output_fn(pred, accept):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        for name, (arr, aff) in pred["volumes"].items():
            b = io.BytesIO(); img = nib.Nifti1Image(arr, aff)
            fh = nib.FileHolder(fileobj=b); img.to_file_map({"image": fh, "header": fh})
            import gzip
            z.writestr(f"{name}.nii.gz", gzip.compress(b.getvalue(), compresslevel=6))
        z.writestr("result.json", json.dumps(pred["result"], ensure_ascii=False, indent=1))
    return buf.getvalue()
