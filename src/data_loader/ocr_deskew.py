"""结构 OCR 路径的倾斜估计与旋转校正。

纯几何实现：numpy + Pillow（两者都已在 requirements.txt 钉死），不引入新依赖。
三条纪律：
1. 只在结构 OCR 路径生效（RapidOCR 兜底路径不走这里）；
2. 估角失败或任何异常都原样返回，不猜角度、不让 OCR 挂掉；
3. 旋转 expand=True 且白色填充，不裁剪（裁剪会切掉表格边框，直接制造无线表格崩溃）。

算法：投影方差法。对每个候选角把文本像素投影到行轴，取行剖面方差最大者。
本机实测（合同首页 200dpi，10 个合成退化变体）残差 0.000°，正常页峰值锐度 0.62~0.72，
阴影页锐度掉到 0.048 因此可作为异常页回退门。
"""
from __future__ import annotations
import math
from typing import Any

MAX_ANGLE_DEG=5.0
ANGLE_STEP_DEG=0.1
MIN_SHARPNESS=0.25
MIN_TEXT_RATIO=0.002
MAX_TEXT_RATIO=0.60
ESTIMATE_WIDTH=700
MAX_SAMPLE_POINTS=200000
APPLY_TOLERANCE_DEG=0.2
RUNNER_MIN_SEPARATION_DEG=1.0
FILL_COLOR=(255,255,255)


def _otsu_threshold(gray: Any) -> int:
    import numpy as np
    hist=np.bincount(gray.ravel(),minlength=256).astype(np.float64)
    total=float(hist.sum())
    omega=np.cumsum(hist)
    mu=np.cumsum(hist*np.arange(256,dtype=np.float64))
    mu_total=float(mu[-1]) if total else 0.0
    denominator=omega*(total-omega)
    with np.errstate(divide='ignore',invalid='ignore'):
        sigma_b=np.where(denominator>0,(mu_total*omega-mu*total)**2/(denominator*total),0.0)
    return int(np.argmax(sigma_b))


def _text_points(gray_image: Any) -> tuple[Any,Any,float]:
    """返回 (xs, ys, 文本像素占比)。已按 ESTIMATE_WIDTH 缩放。"""
    import numpy as np
    from PIL import Image
    gray=np.asarray(gray_image.convert('L'),dtype=np.uint8)
    scale=ESTIMATE_WIDTH/float(gray.shape[1]) if gray.shape[1] else 1.0
    if scale<1.0:
        gray=np.asarray(Image.fromarray(gray).resize((max(1,int(gray.shape[1]*scale)),max(1,int(gray.shape[0]*scale))),Image.BILINEAR))
    threshold=_otsu_threshold(gray)
    ys,xs=np.nonzero(gray<=threshold)
    ratio=float(len(xs))/float(gray.size) if gray.size else 0.0
    if len(xs)>MAX_SAMPLE_POINTS:
        step=len(xs)//MAX_SAMPLE_POINTS+1
        xs=xs[::step];ys=ys[::step]
    return xs.astype(np.float64),ys.astype(np.float64),ratio


def _projection_peak(xs: Any, ys: Any) -> tuple[float,float,float]:
    """扫描角度找行投影方差峰。返回 (最佳角, 峰值, 次峰值)。"""
    import numpy as np
    if len(xs)==0:
        return 0.0,0.0,0.0
    bins=max(64,int(ys.max()-ys.min())+1)
    low=float(min(xs.min(),ys.min()))-1.0
    high=float(max(xs.max(),ys.max()))+1.0
    angles=np.arange(-MAX_ANGLE_DEG,MAX_ANGLE_DEG+1e-9,ANGLE_STEP_DEG)
    variances=np.empty(angles.shape,dtype=np.float64)
    for index,angle in enumerate(angles):
        radians=math.radians(float(angle))
        projected=-xs*math.sin(radians)+ys*math.cos(radians)
        histogram,_=np.histogram(projected,bins=bins,range=(low,high))
        variances[index]=float(histogram.var())
    best=int(np.argmax(variances))
    peak=float(variances[best])
    runner=0.0
    for index in np.argsort(variances)[::-1]:
        if abs(float(angles[index])-float(angles[best]))>RUNNER_MIN_SEPARATION_DEG:
            runner=float(variances[index])
            break
    return float(angles[best]),peak,runner


def estimate_skew(rgb_bgr: Any) -> dict[str, Any]:
    """估计图像的文本倾斜角。

    返回 {'angle': 度|None, 'sharpness': float, 'text_ratio': float, 'reason': str}。
    angle 的语义是「施加到图像上的 PIL 旋转角（逆时针为正）」，估不出来时为 None。
    """
    result: dict[str, Any]={'angle':None,'sharpness':0.0,'text_ratio':0.0,'reason':'unknown'}
    try:
        import numpy as np
        from PIL import Image
        pil=Image.fromarray(np.ascontiguousarray(rgb_bgr[:,:,::-1]))
        xs,ys,ratio=_text_points(pil)
        result['text_ratio']=round(ratio,6)
        if ratio<MIN_TEXT_RATIO:
            result['reason']='too_little_text';return result
        if ratio>MAX_TEXT_RATIO:
            result['reason']='too_much_text';return result
        angle,peak,runner=_projection_peak(xs,ys)
        if peak<=0:
            result['reason']='no_profile_peak';return result
        sharpness=(peak-runner)/peak
        result['sharpness']=round(sharpness,4)
        if sharpness<MIN_SHARPNESS:
            result['reason']='weak_peak';return result
        if abs(angle)>MAX_ANGLE_DEG:
            result['reason']='angle_out_of_range';return result
        if abs(angle)<APPLY_TOLERANCE_DEG:
            result['reason']='within_tolerance';return result
        result['angle']=round(angle,3)
        result['reason']='estimated'
        return result
    except Exception as error:  # 估角永远不能把 OCR 路径带崩
        result['reason']='failed:'+type(error).__name__
        return result


def rotate_bgr(rgb_bgr: Any, angle_deg: float) -> Any:
    """按 PIL 语义逆时针旋转，白色填充，expand=True 不裁剪。"""
    import numpy as np
    from PIL import Image
    source=Image.fromarray(np.ascontiguousarray(rgb_bgr[:,:,::-1]))
    rotated=source.rotate(angle_deg,expand=True,fillcolor=FILL_COLOR)
    return np.asarray(rotated)[:,:,::-1].copy()


def preprocess_for_structure_ocr(rgb_bgr: Any) -> tuple[Any,dict[str,Any]]:
    """结构 OCR 图像入口的预处理：估角 → 旋转；任何不确定都原样返回。"""
    audit=estimate_skew(rgb_bgr)
    if audit.get('angle') is None:
        return rgb_bgr,{'applied':False,'angle':None,'reason':audit.get('reason','unknown'),
                        'sharpness':audit.get('sharpness'),'text_ratio':audit.get('text_ratio')}
    try:
        rotated=rotate_bgr(rgb_bgr,float(audit['angle']))
    except Exception as error:
        return rgb_bgr,{'applied':False,'angle':None,'reason':'rotate_failed:'+type(error).__name__,
                        'sharpness':audit.get('sharpness'),'text_ratio':audit.get('text_ratio')}
    return rotated,{'applied':True,'angle':audit['angle'],'reason':'estimated',
                    'sharpness':audit.get('sharpness'),'text_ratio':audit.get('text_ratio')}
